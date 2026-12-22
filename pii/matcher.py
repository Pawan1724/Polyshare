"""Deterministic entity-list matcher on an Aho-Corasick automaton (pyahocorasick, C).

One pass over the text finds every list term at once, so the cost depends on
text length and number of hits, not on list size: 10k and 1M terms run at the
same speed (see bench.py). That is why it replaces a huge regex deny list.

Rules applied on top of the raw automaton hits:
  * case-insensitive by default; text is lower-cased once with offsets kept
  * word boundaries on both sides ("Ram" is not found in "program";
    "Sharma's" still matches, since the apostrophe is a boundary)
  * ambiguous terms (Sid, Venky, BWL...) only match in their exact case;
    names that are also English words (Will, Pat, Mark) additionally never
    match as the first word of a sentence ("Will you review...")
  * overlapping hits resolve leftmost-longest ("Rahul Sharma" beats "Rahul")
  * a surface shared by two entities (two people called "Rahul") is kept as
    a detection but marked ambiguous (entity_id None), so it is never
    pseudonymised as the wrong person
"""
from dataclasses import dataclass

import re

import ahocorasick

from .names import ENGLISH_WORDS


@dataclass(slots=True)
class Hit:
    start: int
    end: int
    etype: str
    form: str
    entity_id: str | None
    surface: str


def _is_word(ch: str) -> bool:
    # "_" is a boundary on purpose: exports are full of file and folder names
    # like Q3_BWL_forecast.xlsx or Rahul_Sharma_offer.pdf
    return ch.isalnum()


def _sentence_initial(text: str, i: int) -> bool:
    j = i - 1
    while j >= 0 and text[j] in " \t\"'(":
        j -= 1
    return j < 0 or text[j] in ".!?\n:"


class EntityMatcher:
    def __init__(self):
        self._a = ahocorasick.Automaton()
        self._tmp: dict[str, list] = {}
        self.n_terms = 0

    def add(self, surface: str, entity_id: str, etype: str, form: str, case_sensitive=False):
        key = surface.lower()
        if len(key) != len(surface):          # rare Unicode where lower() changes length
            return
        items = self._tmp.setdefault(key, [])
        if not any(it[0] == entity_id and it[2] == form for it in items):
            items.append((entity_id, etype, form, surface if case_sensitive else None))

    def finalize(self):
        for key, items in self._tmp.items():
            self._a.add_word(key, (len(key), tuple(items)))
        self.n_terms = len(self._tmp)
        self._tmp = {}
        self._a.make_automaton()

    def find(self, text: str) -> list[Hit]:
        low = text.lower()
        if len(low) != len(text):
            low = "".join(c.lower() if len(c.lower()) == 1 else c for c in text)
        n = len(text)
        cands = []
        for end, (length, items) in self._a.iter(low):
            start = end - length + 1
            if start > 0 and _is_word(text[start - 1]) and _is_word(low[start]):
                continue
            if end + 1 < n and _is_word(text[end + 1]) and _is_word(low[end]):
                continue
            ok = [it for it in items
                  if it[3] is None or (text[start:end + 1] == it[3] and not (
                      it[3].lower() in ENGLISH_WORDS and _sentence_initial(text, start)))]
            if not ok:
                continue
            ids = {it[0] for it in ok}
            eid = ok[0][0] if len(ids) == 1 else None
            cands.append(Hit(start, end + 1, ok[0][1], ok[0][2], eid, text[start:end + 1]))
        cands.sort(key=lambda h: (h.start, -(h.end - h.start)))
        out, last_end = [], -1
        for h in cands:
            if h.start >= last_end:
                out.append(h)
                last_end = h.end
        return out


# ------------------------------------------------------------ fuzzy names
def _deletes(w: str):
    return {w[:i] + w[i + 1:] for i in range(len(w))}


def _osa_le1(a: str, b: str) -> bool:
    """Optimal string alignment distance <= 1 (edit or adjacent swap)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


class FuzzyNameIndex:
    """Catches misspelt surnames the expansion did not list (keyboard slips,
    wrong vowels): "Venkatesh Iyre", "William Okafar". It fires only when the
    first name is a known first name on the list and the next Capitalised
    word is within one edit of a known surname, so it stays precise.
    Symmetric-delete lookup (as in SymSpell): no scan over the whole list."""

    # lookahead so pairs overlap: in "Dear Robert Sullivon" both
    # "Dear Robert" and "Robert Sullivon" are tried
    PAIR = re.compile(r"\b(?=([A-Z][a-z]+) ([A-Z][a-z]{3,})\b)")

    def __init__(self, people):
        self.by_first, self.by_last, self.dels = {}, {}, {}
        for p in people:
            f, l = p["first"].lower(), p["last"].lower()
            self.by_first.setdefault(f, set()).add(p["id"])
            self.by_last.setdefault(l, set()).add(p["id"])
            if len(l) >= 4:
                for d in _deletes(l) | {l}:
                    self.dels.setdefault(d, set()).add(l)

    def find(self, text: str, taken):
        out = []
        for m in self.PAIR.finditer(text):
            s, e = m.start(1), m.end(2)
            if any(s < b and e > a for a, b in taken):
                continue
            f, l = m.group(1).lower(), m.group(2).lower()
            if f not in self.by_first or l in self.by_last:
                continue
            cands = set()
            for d in _deletes(l) | {l}:
                cands |= self.dels.get(d, set())
            ids = set()
            for c in cands:
                if _osa_le1(l, c):
                    ids |= self.by_first[f] & self.by_last[c]
            if ids:
                out.append(Hit(s, e, "PERSON", "FULL", next(iter(ids)) if len(ids) == 1 else None, m.group(0)))
        return out
