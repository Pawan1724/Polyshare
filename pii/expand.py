"""Normalise the client entity list and expand every entity into its variants.

Every variant keeps the canonical entity id, so "Venky", "V. Iyer",
"venkatesh.iyer@..." and "@viyer" all resolve to the same person and get the
same pseudonym in Gmail, Slack, Drive and the CRM.

Each variant carries a *form* (FULL, FIRST, NICK, INIT_LAST, EMAIL, ...) that
the pseudonymiser uses to write a replacement of the same shape.
"""
import unicodedata

from .names import AMBIGUOUS, TRANSLIT


def normalise(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return " ".join(s.replace("’", "'").split())


def edits1(word: str):
    """Typo variants: one deletion, adjacent transposition or doubled letter.
    The first letter is kept: people rarely mistype it, and keeping it holds
    the false-positive rate down."""
    out = set()
    for i in range(1, len(word)):
        out.add(word[:i] + word[i + 1:])
        if i < len(word) - 1:
            out.add(word[:i] + word[i + 1] + word[i] + word[i + 2:])
        out.add(word[:i] + word[i] + word[i:])
    out.discard(word)
    return out


def translits(word: str):
    low, out = word.lower(), set()
    for a, b in TRANSLIT:
        if a in low:
            out.add(low.replace(a, b, 1).capitalize())
    out.discard(word)
    return out


def _single(word, form, min_len=3):
    """A one-word variant: matched case-insensitively unless it is ambiguous
    (also an English word, or very short), then Capitalised only."""
    if len(word) < min_len and word.lower() not in AMBIGUOUS:
        return []
    if len(word) < 2:
        return []
    return [(word, form, word.lower() in AMBIGUOUS or len(word) < 4)]


def expand_person(p, typos=True):
    f, l = normalise(p["first"]), normalise(p["last"])
    out = []  # (surface, form, case_sensitive)
    firsts = {f} | (translits(f) if True else set())
    lasts = {l} | translits(l)
    for ff in firsts:
        for ll in lasts:
            out += [(f"{ff} {ll}", "FULL", False), (f"{ll}, {ff}", "LAST_FIRST", False),
                    (f"{ff[0]}. {ll}", "INIT_LAST", False), (f"{ff[0]} {ll}", "INIT_LAST", False)]
    for ff in firsts:
        out += _single(ff, "FIRST")
    for ll in lasts:
        out += _single(ll, "LAST", min_len=4)
    for nick in p.get("nicknames", []):
        out += [(f"{nick} {l}", "FULL", False)] + _single(nick, "NICK")
    if p.get("former_last"):
        fl = normalise(p["former_last"])
        out += [(f"{f} {fl}", "FULL", False), (f"{fl}, {f}", "LAST_FIRST", False)]
    if typos:
        for ll in edits1(l):
            out.append((f"{f} {ll}", "FULL", False))
        for ff in edits1(f):
            out.append((f"{ff} {l}", "FULL", False))
    for e in p.get("emails", []):
        e = e.lower()
        out += [(e, "EMAIL", False), (e.split("@")[0], "LOCAL", False)]
    for h in p.get("handles", []):
        out.append((h.lower(), "HANDLE", False))
    return out


def expand_org(o):
    name = normalise(o["name"])
    out = [(name, "ORG", False)]
    head = name.split()[0]
    if len(head) >= 6:
        out.append((head, "ORG", True))
    for suf in (" Pvt Ltd", " Pvt. Ltd.", " Ltd", " Inc", " LLP", " Private Limited"):
        out.append((name + suf, "ORG", False))
    if o.get("abbr") and len(o["abbr"]) >= 3:
        out.append((o["abbr"], "ORG_ABBR", True))
    for d in o.get("domains", []):
        out.append((d.lower(), "DOMAIN", False))
    return out


def build_matcher(people, orgs, typos=True):
    from .matcher import EntityMatcher
    m = EntityMatcher()
    for p in people:
        for surface, form, cs in expand_person(p, typos):
            etype = {"EMAIL": "EMAIL_ADDRESS", "LOCAL": "USERNAME", "HANDLE": "USERNAME"}.get(form, "PERSON")
            m.add(surface, p["id"], etype, form, cs)
    for o in orgs:
        for surface, form, cs in expand_org(o):
            m.add(surface, o["id"], "ORGANIZATION", form, cs)
    m.finalize()
    return m
