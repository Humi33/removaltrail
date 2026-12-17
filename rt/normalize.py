"""Turn messy identifiers into comparable forms."""
import re
from rapidfuzz import fuzz

ASCII = str.maketrans("əƏüÜöÖğĞıİşŞçÇ", "aAuUoOgGiIsScC")
NICK = {"bob": "robert", "rob": "robert", "bill": "william", "will": "william", "liz": "elizabeth",
        "beth": "elizabeth", "kate": "katherine", "kathy": "katherine", "jim": "james", "jimmy": "james",
        "maggie": "margaret", "meg": "margaret", "tom": "thomas", "dan": "daniel", "sam": "samuel"}


def fold(s: str) -> str:
    """Lower-case, strip accents and smooth over common Azerbaijani/Russian/English transliterations."""
    s = (s or "").translate(ASCII).lower()
    s = re.sub(r"[^a-z. ]", " ", s)
    for a, b in (("kh", "x"), ("sh", "s"), ("ch", "c"), ("q", "g"), ("iy", "i"), ("ye", "e")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)          # Mammadov -> Mamadov
    return " ".join(s.split())


def name_key(full: str):
    parts = fold(full).replace(".", " ").split()
    if not parts:
        return "", ""
    first = NICK.get(parts[0], parts[0])
    return first, parts[-1] if len(parts) > 1 else ""


def name_similarity(a: str, b: str) -> float:
    """0-100. Handles nicknames, initials ("R. Smith") and transliteration."""
    fa, la = name_key(a)
    fb, lb = name_key(b)
    if not fa or not fb:
        return 0.0
    last = fuzz.ratio(la, lb) if la and lb else 0
    if len(fa) == 1 or len(fb) == 1:           # an initial only
        first = 100 if fa[0] == fb[0] else 0
        return min(last, first) * 0.95
    first = fuzz.ratio(NICK.get(fa, fa), NICK.get(fb, fb))
    if not lb or not la:                      # record holds a first name only
        return first * 0.6
    return 0.4 * first + 0.6 * last


def email(e: str) -> str:
    e = (e or "").strip().lower()
    if "@" not in e:
        return ""
    user, dom = e.split("@", 1)
    return f"{user.split('+')[0]}@{dom}"       # drop +tags


def phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    return d[-10:] if len(d) >= 10 else ""


def postcode(p: str) -> str:
    return re.sub(r"\s", "", (p or "").upper())
