"""Consistent pseudonyms that keep records joinable across sources.

* Entities on the client list get a vault entry: entity_id -> fake person or
  org, assigned once before the run and collision-free. Every variant of
  that entity in every source (Gmail, Slack, Drive, CRM) then gets the same
  fake identity, written in the same shape as the original:
      "Venkatesh Iyer" -> "Kabir Talwar"    "Venky" -> "Kabir"
      "V. Iyer"        -> "K. Talwar"       "@viyer" -> "@ktalwar"
      "Iyer's"         -> "Talwar's"        (the possessive survives)
* Residual PII found by Presidio (not on the list) is keyed by HMAC-SHA256
  of its normalised value with a secret key. The mapping is the same on every
  worker with no shared state, and cannot be reversed without the key.
  IDs become typed tokens such as <IN_PAN_3f9a1c>.
* Workers only ever get the vault and the key, never a reverse map.
"""
import hashlib
import hmac

from . import names as N


class Pseudonymizer:
    def __init__(self, key: bytes, people, orgs):
        self.key = key
        self.person_vault, self.org_vault = {}, {}
        self.domain_map = {}
        used = set()
        for p in sorted(people, key=lambda p: p["id"]):           # deterministic order
            i = self._int("person", p["id"])
            span = len(N.FAKE_FIRST) * len(N.FAKE_LAST)
            for probe in range(span):                              # linear probe: no collisions
                k = (i + probe) % span
                cand = (N.FAKE_FIRST[k % len(N.FAKE_FIRST)], N.FAKE_LAST[k // len(N.FAKE_FIRST)])
                if cand not in used:
                    used.add(cand)
                    self.person_vault[p["id"]] = cand
                    break
        used_o = set()
        for o in sorted(orgs, key=lambda o: o["id"]):
            i = self._int("org", o["id"])
            span = len(N.FAKE_ORG_A) * len(N.FAKE_ORG_B)
            for probe in range(span):
                k = (i + probe) % span
                a, b = N.FAKE_ORG_A[k % len(N.FAKE_ORG_A)], N.FAKE_ORG_B[k // len(N.FAKE_ORG_A)]
                if a not in used_o:
                    used_o.add(a)
                    self.org_vault[o["id"]] = (a, b)
                    break
            for d in o["domains"]:
                self.domain_map[d.lower()] = f"{self.org_vault[o['id']][0].lower()}-example.com"

    # ------------------------------------------------------------ helpers
    def _digest(self, ns: str, value: str) -> str:
        return hmac.new(self.key, f"{ns}\x1f{value}".encode(), hashlib.sha256).hexdigest()

    def _int(self, ns, value) -> int:
        return int(self._digest(ns, value)[:12], 16)

    def _fake_person(self, ns, value):
        i = self._int(ns, value)
        return N.FAKE_FIRST[i % len(N.FAKE_FIRST)], N.FAKE_LAST[(i // 97) % len(N.FAKE_LAST)]

    def _domain(self, d: str) -> str:
        d = d.lower()
        return self.domain_map.get(d) or (d if d in {"gmail.com", "outlook.com", "yahoo.com"}
                                          else f"org{self._digest('dom', d)[:6]}.example.com")

    # ------------------------------------------------------------ public
    def replace(self, surface: str, etype: str, form: str | None, entity_id: str | None) -> str:
        if etype == "PERSON":
            if entity_id in self.person_vault:
                f, l = self.person_vault[entity_id]
            else:   # ambiguous list hit or Presidio residual: key on the value itself
                f, l = self._fake_person("pname", " ".join(surface.lower().split()))
            if form in ("FIRST", "NICK") or (form is None and " " not in surface.strip()):
                return f
            if form == "LAST":
                return l
            if form == "INIT_LAST":
                return f"{f[0]}. {l}"
            if form == "LAST_FIRST":
                return f"{l}, {f}"
            return f"{f} {l}"
        if etype == "ORGANIZATION":
            a, b = self.org_vault.get(entity_id) or (
                N.FAKE_ORG_A[self._int("org", surface.lower()) % len(N.FAKE_ORG_A)], "Group")
            if form == "ORG_ABBR":
                return (a[0] + b[0] + "X").upper()
            if form == "DOMAIN":
                return self._domain(surface)
            return f"{a} {b}"
        if etype == "EMAIL_ADDRESS":
            local, _, dom = surface.partition("@")
            if entity_id in self.person_vault:
                f, l = self.person_vault[entity_id]
                new_local = f"{f}.{l}".lower()
            else:
                new_local = "user." + self._digest("email", local.lower())[:8]
            return f"{new_local}@{self._domain(dom)}"
        if etype == "USERNAME":
            at = "@" if surface.startswith("@") else ""
            if entity_id in self.person_vault:
                f, l = self.person_vault[entity_id]
                return f"{at}{f}.{l}".lower()
            return f"{at}user{self._digest('user', surface.lower().lstrip('@'))[:8]}"
        norm = "".join(ch for ch in surface if ch.isalnum()).upper()
        return f"<{etype}_{self._digest(etype, norm)[:6]}>"
