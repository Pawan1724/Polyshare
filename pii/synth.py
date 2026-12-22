"""Synthetic client entity list + labelled synthetic documents.

Nothing here is real data. Documents imitate the shape of Slack, Gmail, Drive,
Calendar, Basecamp and Zoho CRM exports, with Hinglish lines mixed in. Every
PII span inserted is recorded as a gold label with its type and its *form*
(full name, nickname, typo, transliteration...) so recall can be broken down
by form during error analysis.
"""
import json
import random
import re
import string

from . import names as N
from .indian_ids import make_aadhaar, make_invalid_12digit, make_pan, make_in_mobile


# ---------------------------------------------------------------- entity list
def make_entity_list(n_people: int, seed: int = 7):
    rng = random.Random(seed)
    orgs = [{"id": f"O{i:02d}", "type": "ORGANIZATION", "name": n, "abbr": a, "domains": [d]}
            for i, (n, a, d) in enumerate(N.ORGS, 1)]
    combos = [(f, l) for f in N.IN_FIRST for l in N.IN_LAST] + \
             [(f, l) for f in N.W_FIRST for l in N.W_LAST]
    rng.shuffle(combos)
    people = []
    for i, (first, last) in enumerate(combos[:n_people], 1):
        org = rng.choice(orgs)
        dom = org["domains"][0]
        fl, ll = first.lower(), last.lower()
        local = rng.choice([f"{fl}.{ll}", f"{fl[0]}{ll}", f"{fl}{ll[0]}"])
        former = rng.choice([x for x in N.IN_LAST + N.W_LAST if x != last]) if rng.random() < 0.15 else None
        people.append({
            "id": f"P{i:04d}", "type": "PERSON", "first": first, "last": last,
            "former_last": former, "nicknames": N.NICKNAMES.get(first, []),
            "emails": [f"{local}@{dom}"], "handles": [f"@{rng.choice([local, fl + '.' + ll, fl[0] + ll])}"],
            "org": org["id"],
        })
    return people, orgs


# ------------------------------------------------------- variant generators
def translit_variant(word: str, rng: random.Random):
    low = word.lower()
    opts = [(a, b) for a, b in N.TRANSLIT if a in low]
    if not opts:
        return None
    a, b = rng.choice(opts)
    out = low.replace(a, b, 1)
    return out.capitalize() if out != low else None


KB = {c: n for c, n in zip("qwertyuiopasdfghjklzxcvbnm", "wqeryutoipsadgfhjklkxzvcnbn")}


def typo(word: str, rng: random.Random) -> str:
    """Typos as people make them. The expander covers delete / transpose /
    double; keyboard-neighbour and vowel swaps are deliberately NOT covered,
    so the evaluation shows an honest miss rate on them."""
    w = list(word)
    i = rng.randint(1, len(w) - 2)
    op = rng.choice(["delete", "transpose", "double", "keyboard", "vowel"])
    if op == "delete":
        del w[i]
    elif op == "transpose":
        w[i], w[i + 1] = w[i + 1], w[i]
    elif op == "double":
        w.insert(i, w[i])
    elif op == "keyboard":
        w[i] = KB.get(w[i].lower(), w[i])
    else:
        vow = [j for j, c in enumerate(w) if c in "aeiou" and j > 0]
        if vow:
            j = rng.choice(vow)
            w[j] = rng.choice([v for v in "aeiou" if v != w[j]])
    return "".join(w)


# ----------------------------------------------------------------- templates
TEMPLATES = [
    ("slack", "hey {P1.handle} can you ping {P2.first} about the {O1.name} invoice? {P2.nick} said it's still pending"),
    ("slack", "{P1.nick} bhai, kal ka standup {O1.abbr} ke saath shift ho gaya hai. {P2.first} ko bata dena pls"),
    ("slack", "Will someone review the deck before May? {P1.first} is out today, {P2.last} is covering."),
    ("slack", "{P1.init} pushed the fix to staging. thx {P2.handle}! Mark this as done once {P3.first} signs off."),
    ("slack", "Kya {P1.translit} ne {O2.name} wala contract bheja? Uska number {PHONE} hai, call karo"),
    ("slack", "Mark the thread resolved. {P1.full} confirmed with {X1.full} from {O2.name}."),
    ("gmail", "From: {P1.full} <{P1.email}>\nTo: {P2.email}\nSubject: {O1.name} renewal\n\nHi {P2.first},\n"
              "As discussed with {P3.lastfirst}, please share the KYC copy. PAN: {PAN}, Aadhaar {AADHAAR}.\n"
              "You can reach me on {PHONE}.\nRegards,\n{P1.first}"),
    ("gmail", "Hi team,\n{P1.last}'s proposal for {O1.abbr} is attached. {X1.full} ({XEMAIL}) will join the call.\n"
              "Invoice no. {DECOY12}, ref {DECOYREF}."),
    ("gmail", "Dear {P1.typo},\nThanks for the update on {O1.name}. I've copied {P2.init} here.\nRegards, {P2.full}"),
    ("gmail", "Fwd: note from {P1.former} (now {P1.full}) regarding the {O2.abbr} audit. Please loop in {X1.first}."),
    ("drive", "Owner: {P1.email}\nPath: /drive/users/{P1.local}/Q3_{O1.abbr}_forecast.xlsx\nShared with: {P2.full}, {P3.handle}"),
    ("drive", "Meeting notes - {O1.name}\nAttendees: {P1.full}, {P2.init}, {X1.full}\nAction: {P2.nick} to call {PHONE} by Friday."),
    ("calendar", "Event: 1:1 {P1.first} / {P2.first}\nOrganizer: {P1.email}\nLocation: {O2.name} office, 4th floor"),
    ("basecamp", "{P1.full} commented: looping in {P2.translit} on the {O1.name} vendor onboarding. PAN {PAN} is on file."),
    ("basecamp", "To-do assigned to {P1.typo}: reconcile the {O2.abbr} ledger with {P2.lastfirst}. Ticket {DECOYREF}."),
    ("zoho", "Contact: {P1.full}\nCompany: {O1.name}\nMobile: {PHONE}\nAadhaar: {AADHAAR}\nOwner: {P2.full}\n"
             "Notes: {X1.first} from procurement asked for a callback. Customer ID {DECOY12}."),
    ("zoho", "Lead source: referral by {P1.nick} ({P1.email}). Domain {O1.domain} verified. Mobile {PHONE}."),
]

PH = re.compile(r"\{(P\d|O\d|X\d|PHONE|PAN|AADHAAR|XEMAIL|DECOY12|DECOYREF)(?:\.(\w+))?\}")

PERSON_FORM_TYPE = {"email": "EMAIL_ADDRESS", "local": "USERNAME", "handle": "USERNAME"}


def _person_surface(p, form, rng):
    f, l = p["first"], p["last"]
    if form == "full":
        return f"{f} {l}"
    if form == "first":
        return f
    if form == "last":
        return l
    if form == "nick":
        return rng.choice(p["nicknames"]) if p["nicknames"] else f
    if form == "init":
        return f"{f[0]}. {l}"
    if form == "lastfirst":
        return f"{l}, {f}"
    if form == "email":
        return p["emails"][0]
    if form == "local":
        return p["emails"][0].split("@")[0]
    if form == "handle":
        return p["handles"][0]
    if form == "former":
        return f"{f} {p['former_last']}" if p["former_last"] else f"{f} {l}"
    if form == "typo":
        return f"{f} {typo(l, rng)}"
    if form == "translit":
        t = translit_variant(l, rng)
        return f"{f} {t}" if t else f"{translit_variant(f, rng) or f} {l}"
    raise ValueError(form)


def make_docs(people, orgs, n_docs: int, seed: int = 11):
    rng = random.Random(seed)
    docs = []
    for k in range(n_docs):
        source, tmpl = rng.choice(TEMPLATES)
        slots_p = rng.sample(people, 3)
        if "{P1.former}" in tmpl:      # this template needs someone whose name changed
            slots_p[0] = rng.choice([p for p in people if p["former_last"]])
        slots_o = rng.sample(orgs, 2)
        slots_x = [(rng.choice(N.OUTSIDER_FIRST), rng.choice(N.OUTSIDER_LAST))]
        text, spans, pos = [], [], 0
        last = 0
        for m in PH.finditer(tmpl):
            chunk = tmpl[last:m.start()]
            text.append(chunk)
            pos += len(chunk)
            slot, form = m.group(1), m.group(2)
            label, eid, surface = None, None, ""
            if len(slot) == 2 and slot[0] == "P":
                p = slots_p[int(slot[1]) - 1]
                surface = _person_surface(p, form, rng)
                label, eid = PERSON_FORM_TYPE.get(form, "PERSON"), p["id"]
            elif len(slot) == 2 and slot[0] == "O":
                o = slots_o[int(slot[1]) - 1]
                surface = {"name": o["name"], "abbr": o["abbr"], "domain": o["domains"][0]}[form]
                label, eid = "ORGANIZATION", o["id"]
            elif len(slot) == 2 and slot[0] == "X":
                xf, xl = slots_x[0]
                surface = f"{xf} {xl}" if form == "full" else xf
                label = "PERSON"
                form = "outsider_" + form
            elif slot == "PHONE":
                surface, label = make_in_mobile(rng), "PHONE_NUMBER"
            elif slot == "PAN":
                surface, label = make_pan(rng, slots_p[0]["last"]), "IN_PAN"
            elif slot == "AADHAAR":
                surface, label = make_aadhaar(rng), "IN_AADHAAR"
            elif slot == "XEMAIL":
                xf, xl = slots_x[0]
                surface = f"{xf.lower()}.{xl.lower()}@{rng.choice(['gmail.com', 'outlook.com', slots_o[0]['domains'][0]])}"
                label, form = "EMAIL_ADDRESS", "outsider_email"
            elif slot == "DECOY12":
                surface = make_invalid_12digit(rng)          # not PII: must NOT be flagged
            elif slot == "DECOYREF":
                surface = "TCK-" + "".join(rng.choice(string.digits) for _ in range(6))
            if label:
                spans.append({"start": pos, "end": pos + len(surface), "type": label,
                              "form": form or slot.lower(), "entity_id": eid})
            text.append(surface)
            pos += len(surface)
            last = m.end()
        text.append(tmpl[last:])
        docs.append({"id": f"D{k:05d}", "source": source, "text": "".join(text), "spans": spans})
    return docs


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def make_scale_terms(n: int, seed: int = 3):
    """n synthetic multi-word names for list-size benchmarks (10k .. 1M terms)."""
    rng = random.Random(seed)
    syl = ["ka", "ri", "san", "tho", "mel", "dra", "vin", "lo", "pre", "su", "nak", "bel",
           "tor", "ish", "gan", "ve", "ru", "mon", "zel", "pha", "da", "kir", "len", "ost"]
    out, seen = [], set()
    while len(out) < n:
        a = "".join(rng.choice(syl) for _ in range(rng.randint(2, 3))).capitalize()
        b = "".join(rng.choice(syl) for _ in range(rng.randint(2, 4))).capitalize()
        t = f"{a} {b}"
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out
