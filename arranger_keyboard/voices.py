"""Yamaha-style voice categories used by the plugin manager and voice lists."""

# category key, display label
CATEGORIES = [
    ("piano", "PIANO"),
    ("epiano", "ELECTRIC PIANO"),
    ("organ", "ORGAN"),
    ("guitar", "GUITAR"),
    ("bass", "BASS"),
    ("strings", "STRINGS"),
    ("brass", "BRASS"),
    ("wind", "WIND"),
    ("synth", "SYNTH / LEAD"),
    ("other", "OTHER"),
]

CATEGORY_LABELS = dict(CATEGORIES)
DEFAULT_CATEGORY = "other"

# Built-in GM voices from core.VOICES
BUILTIN_CATEGORIES = {
    "piano": "piano",
    "ep": "epiano",
    "organ": "organ",
    "strings": "strings",
    "lead": "synth",
    "leadgtr": "guitar",
    "classgtr": "guitar",
    "sopranosax": "wind",
    "altosax": "wind",
    "tenorsax": "wind",
    "barisax": "wind",
}


def category_label(key):
    return CATEGORY_LABELS.get(key, CATEGORY_LABELS[DEFAULT_CATEGORY])


def valid_category(key):
    return key in CATEGORY_LABELS
