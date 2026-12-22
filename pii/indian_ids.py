"""Aadhaar (Verhoeff checksum) and PAN helpers, for generating and validating."""
import random
import string

_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
      [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
      [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
      [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
      [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
      [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
      [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_valid(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def verhoeff_check_digit(body: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(body)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


def aadhaar_valid(text: str) -> bool:
    d = "".join(ch for ch in text if ch.isdigit())
    return len(d) == 12 and d[0] not in "01" and verhoeff_valid(d)


def _fmt12(d: str, rng: random.Random) -> str:
    return rng.choice([f"{d[:4]} {d[4:8]} {d[8:]}", f"{d[:4]}-{d[4:8]}-{d[8:]}", d])


def make_aadhaar(rng: random.Random) -> str:
    body = str(rng.randint(2, 9)) + "".join(rng.choice(string.digits) for _ in range(10))
    return _fmt12(body + verhoeff_check_digit(body), rng)


def make_invalid_12digit(rng: random.Random) -> str:
    """Looks like an Aadhaar but fails the checksum (invoice / ticket numbers)."""
    while True:
        d = str(rng.randint(2, 9)) + "".join(rng.choice(string.digits) for _ in range(11))
        if not verhoeff_valid(d):
            return _fmt12(d, rng)


def make_pan(rng: random.Random, surname: str = "") -> str:
    up = string.ascii_uppercase
    fifth = surname[:1].upper() if surname else rng.choice(up)
    return ("".join(rng.choice(up) for _ in range(3)) + "P" + fifth
            + "".join(rng.choice(string.digits) for _ in range(4)) + rng.choice(up))


def make_in_mobile(rng: random.Random) -> str:
    n = str(rng.choice("6789")) + "".join(rng.choice(string.digits) for _ in range(9))
    return rng.choice([f"+91 {n[:5]} {n[5:]}", f"+91-{n}", n, f"0{n}", f"+91 {n}"])
