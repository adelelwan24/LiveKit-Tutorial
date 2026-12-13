"""Small text helpers for English and Arabic speech transcripts."""

from __future__ import annotations

import re
import unicodedata

_WORD_DIGITS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "صفر": "0", "واحد": "1", "اثنان": "2", "اثنين": "2", "اتنين": "2", "ثنان": "2",
    "ثلاثة": "3", "ثلاثه": "3", "تلاتة": "3", "تلاته": "3", "اربعة": "4", "اربعه": "4",
    "خمسة": "5", "خمسه": "5", "ستة": "6", "سته": "6", "سبعة": "7", "سبعه": "7",
    "ثمانية": "8", "ثمانيه": "8", "تمانية": "8", "تمانيه": "8", "تسعة": "9", "تسعه": "9",
}

_BACKCHANNELS = {
    "en": {"mm", "mmm", "mhm", "mmhm", "mmhmm", "mm hmm", "uh huh", "uhhuh", "hmm", "ok", "okay",
           "yeah", "yes", "right", "i see", "sure", "got it"},
    "ar": {"تمام", "حسنا", "طيب", "اه", "ايوه", "ايوا", "نعم", "امم", "مم", "هم", "صح", "اوكي", "ماشي", "فاهم"},
}


def normalize_arabic(text: str) -> str:
    """Drop diacritics and unify the alef forms, which transcripts write inconsistently."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return text.replace("ـ", "").replace("ٱ", "ا")


def normalize_digits(text: str) -> str:
    """'five five, one' / 'خمسة خمسة واحد' / '٥٥١' / '55-1' -> '551'.

    Handles digits spoken one at a time, not compound numbers ("twenty three").
    """
    digits = []
    for token in re.findall(r"[^\W\d_]+|\d", normalize_arabic(text).lower()):
        if token.isdecimal():
            digits.append(str(unicodedata.decimal(token)))
        else:
            word = token[1:] if token.startswith("و") and token[1:] in _WORD_DIGITS else token
            digits.append(_WORD_DIGITS.get(word, ""))
    return "".join(digits)


def is_backchannel(text: str, lang: str) -> bool:
    """True if the whole utterance is only an acknowledgement ("mm-hmm", "تمام")."""
    cleaned = re.sub(r"[^\w\s]", " ", normalize_arabic(text).lower())
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return False
    # Speech-to-text spells hums many ways: MMHUN, MMHoon, mmhm.
    if lang == "en" and re.fullmatch(r"(m+ ?h*[ou]*[mn]*|h+m+|uh ?huh)", cleaned):
        return True
    words = _BACKCHANNELS[lang]
    return cleaned in words or all(w in words for w in cleaned.split())
