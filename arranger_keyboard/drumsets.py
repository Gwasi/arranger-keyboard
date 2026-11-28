"""Drum kit catalog for the style editor.

The macOS General MIDI bank only ships nine percussion kits.  Each entry in
``STYLE_DRUM_SETS`` therefore picks a base kit and may borrow individual
pieces (kick, snare, hats, ...) from another kit, which gives every style a
recognisable drum sound while keeping everything inside the built-in bank.
"""

# Parts that can be routed independently.  These names match the names used
# by ``BankSynth.play_drum`` / ``Engine._drum``.
DRUM_PARTS = ("kick", "snare", "rim", "hat", "openhat", "crash",
              "clap", "tom1", "tom2", "tom3")

# key, label, GM percussion program, short description
BASE_KITS = [
    ("standard", "Standard Kit", 0,
     "Pop, rock, country, worship"),
    ("room", "Room Kit", 8,
     "Indie, folk, lo-fi, singer-songwriter"),
    ("power", "Power Kit", 16,
     "Arena rock, punk, metal"),
    ("electronic", "Electronic Kit", 24,
     "Synth-pop, EDM, dance, hyperpop"),
    ("analog", "Analog 808", 25,
     "Hip-hop, trap, R&B, reggaeton"),
    ("jazz", "Jazz Kit", 32,
     "Jazz, swing, quiet storm, neo-soul"),
    ("brush", "Brush Kit", 40,
     "Acoustic, ballads, intimate worship"),
    ("orchestra", "Orchestra Kit", 48,
     "Choral, cinematic, liturgical"),
    ("sfx", "SFX Kit", 56,
     "Ambient, experimental, cinematic"),
    # Extra kits extracted from GeneralUser GS
    ("standard2", "Standard 2", 0,
     "Softer pop, ballads, country"),
    ("standard3", "Standard 3", 0,
     "Bright pop, worship, function bands"),
    ("dance", "Dance Kit", 24,
     "EDM, dance-pop, Eurodance, K-pop"),
    ("analog909", "808/909 Kit", 25,
     "Trap, hip-hop, R&B, house"),
    ("cm64", "CM-64 Kit", 0,
     "Retro, hyperpop, digicore, chiptune"),
]

BASE_KIT_INFO = {key: {"label": label, "program": program, "desc": desc}
                 for key, label, program, desc in BASE_KITS}
BASE_KIT_PROGRAMS = {key: program for key, _, program, _ in BASE_KITS}
BASE_KIT_LABELS = {key: label for key, label, _, _ in BASE_KITS}

DEFAULT_DRUM_SET = "standard"

# Compact SF2 kits extracted from FluidR3 GM (MIT license, see DRUMKIT_LICENSE).
# ``sfx`` is not present in FluidR3 and falls back to the macOS GM kit.
SF2_FILES = {
    "standard": "standard.sf2",
    "standard2": "standard2.sf2",
    "standard3": "standard3.sf2",
    "room": "room.sf2",
    "power": "power.sf2",
    "electronic": "electronic.sf2",
    "dance": "dance.sf2",
    "analog": "analog808.sf2",
    "analog909": "808909.sf2",
    "jazz": "jazz.sf2",
    "brush": "brush.sf2",
    "orchestra": "orchestra.sf2",
    "sfx": "sfx.sf2",
    "cm64": "cm64.sf2",
}

# key, label, base kit, per-part overrides
STYLE_DRUM_SETS = [
    # ---- pop / rock / hip-hop / electronic -------------------------
    ("synth-pop", "Synth-pop", "dance", {}),
    ("new-wave", "New wave", "standard2",
     {"hat": "electronic", "openhat": "electronic"}),
    ("hair-metal", "Hair metal", "power", {}),
    ("arena-rock", "Arena rock", "power", {}),
    ("dance-pop", "Dance-pop", "dance", {"snare": "standard3"}),
    ("golden-age-hip-hop", "Golden age hip-hop", "analog909", {}),
    ("quiet-storm-rnb", "Quiet storm R&B", "jazz",
     {"snare": "brush"}),
    ("grunge", "Grunge", "power", {}),
    ("alternative-rock", "Alternative rock", "power",
     {"snare": "standard2"}),
    ("britpop", "Britpop", "standard2", {}),
    ("pop-punk", "Pop-punk", "power", {}),
    ("contemporary-rnb", "Contemporary R&B", "analog909",
     {"hat": "electronic"}),
    ("neo-soul", "Neo-soul", "jazz", {"snare": "brush"}),
    ("boom-bap", "Boom-bap", "analog909", {}),
    ("g-funk", "G-funk", "analog909", {}),
    ("eurodance", "Eurodance", "dance", {}),
    ("teen-pop", "Teen pop", "dance", {"snare": "standard3"}),
    ("crunk", "Crunk", "analog909", {"clap": "analog909"}),
    ("emo", "Emo", "power", {"snare": "standard2"}),
    ("post-grunge", "Post-grunge", "power", {}),
    ("nu-metal", "Nu-metal", "power", {}),
    ("indie-rock", "Indie rock", "room", {}),
    ("edm", "EDM", "dance", {}),
    ("festival-pop", "Festival pop", "dance", {}),
    ("trap", "Trap", "analog909",
     {"hat": "electronic", "openhat": "electronic"}),
    ("melodic-rap", "Melodic rap", "analog909",
     {"hat": "electronic"}),
    ("indie-pop", "Indie pop", "room", {"hat": "electronic"}),
    ("alt-rnb", "Alt-R&B", "analog909",
     {"snare": "jazz", "hat": "electronic"}),
    ("reggaeton", "Reggaeton", "analog909", {"hat": "electronic"}),
    ("k-pop", "K-pop", "dance", {"snare": "standard3"}),
    ("hyperpop", "Hyperpop", "cm64", {}),
    ("digicore", "Digicore", "cm64",
     {"crash": "sfx", "clap": "cm64"}),
    ("afrobeats", "Afrobeats", "analog909",
     {"snare": "room", "rim": "room"}),
    ("amapiano", "Amapiano", "analog909",
     {"snare": "jazz", "rim": "jazz"}),
    ("country-pop", "Country-pop", "standard2", {}),
    ("folk-pop", "Folk-pop", "brush", {"kick": "room"}),
    ("phonk", "Phonk", "analog909", {}),
    ("rage", "Rage", "cm64", {"snare": "analog909"}),
    ("zoomergaze", "Zoomergaze", "power", {"snare": "standard2"}),

    # ---- worship / gospel / acoustic -------------------------------
    ("acoustic-folk-praise", "Acoustic folk-praise", "brush",
     {"kick": "room"}),
    ("80s-ccm-pop", "80s CCM pop", "standard2",
     {"snare": "electronic"}),
    ("soft-rock", "Soft rock", "standard2", {"snare": "room"}),
    ("choral-arrangements", "Choral arrangements", "orchestra", {}),
    ("intimate-acoustic-worship", "Intimate acoustic worship", "brush", {}),
    ("anthemic-pop-rock", "Anthemic pop-rock", "power",
     {"snare": "standard3"}),
    ("arena-rock-worship", "Arena rock worship", "power", {}),
    ("retuned-hymns", "Retuned hymns", "orchestra", {"snare": "brush"}),
    ("americana-folk-worship", "Americana folk worship", "brush",
     {"kick": "room"}),
    ("ambient-synth-worship", "Ambient synth worship", "dance",
     {"crash": "sfx"}),
    ("arena-pop-worship", "Arena pop worship", "power",
     {"kick": "dance"}),
    ("contemporary-urban-gospel", "Contemporary urban gospel", "jazz",
     {"snare": "analog909"}),
    ("collective-gospel-worship", "Collective gospel-worship", "jazz",
     {"snare": "standard3"}),
    ("indie-bedroom-worship", "Indie bedroom worship", "room",
     {"snare": "brush"}),
    ("lo-fi-prayer-music", "Lo-fi prayer music", "brush",
     {"kick": "room", "crash": "sfx"}),
    ("christian-hip-hop", "Christian hip-hop", "analog909",
     {"hat": "electronic"}),
    ("christian-rnb", "Christian R&B", "analog909",
     {"snare": "jazz", "hat": "electronic"}),
    ("electronic-dance-rave-worship", "Electronic dance/rave worship",
     "dance", {}),
    ("bilingual-worship", "Bilingual worship", "standard3",
     {"snare": "room"}),
    ("modern-liturgical-music", "Modern liturgical music", "orchestra",
     {"snare": "brush"}),
]

# Resolved catalog used by the UI and the synth.
DRUM_SET_INFO = {}
for _key, _label, _program, _desc in BASE_KITS:
    DRUM_SET_INFO[_key] = {
        "label": _label,
        "base": _key,
        "desc": _desc,
        "kind": "base",
        "overrides": {},
    }
for _key, _label, _base, _overrides in STYLE_DRUM_SETS:
    DRUM_SET_INFO[_key] = {
        "label": _label,
        "base": _base,
        "desc": BASE_KIT_INFO.get(_base, {}).get("desc", ""),
        "kind": "style",
        "overrides": dict(_overrides),
    }

# Handy keyword fallback for imported styles whose names do not match a preset.
_NAME_HINTS = [
    ("bossa", "jazz"), ("swing", "jazz"), ("jazz", "jazz"),
    ("waltz", "orchestra"), ("orchestra", "orchestra"),
    ("choir", "orchestra"), ("choral", "orchestra"),
    ("hymn", "orchestra"), ("liturg", "orchestra"),
    ("ballad", "brush"), ("acoustic", "brush"), ("folk", "brush"),
    ("country", "standard"), ("pop", "standard"), ("rock", "power"),
    ("metal", "power"), ("punk", "power"), ("grunge", "power"),
    ("dance", "dance"), ("edm", "dance"), ("synth", "electronic"),
    ("techno", "dance"), ("house", "dance"),
    ("808", "analog909"), ("909", "analog909"),
    ("retro", "cm64"), ("chip", "cm64"), ("hyper", "cm64"),
    ("hip hop", "analog"), ("hip-hop", "analog"), ("rap", "analog"),
    ("trap", "analog"), ("r&b", "analog"), ("rnb", "analog"),
    ("soul", "jazz"), ("funk", "analog"), ("reggae", "analog"),
]


def resolve_set(key):
    """Return ``(label, {part: base_kit_key})`` for a catalog key."""
    info = DRUM_SET_INFO.get(key) or DRUM_SET_INFO[DEFAULT_DRUM_SET]
    parts = {part: info["base"] for part in DRUM_PARTS}
    parts.update({p: k for p, k in info.get("overrides", {}).items()
                  if p in parts and k in BASE_KIT_INFO})
    return info["label"], parts


def label_for(key):
    info = DRUM_SET_INFO.get(key) or DRUM_SET_INFO[DEFAULT_DRUM_SET]
    return info["label"]


def is_valid(key):
    return key in DRUM_SET_INFO


def recommend_set(name):
    """Pick a sensible drum set for an imported style from its name."""
    text = (name or "").lower()
    for key, label, _base, _overrides in STYLE_DRUM_SETS:
        if key.replace("-", " ") in text or label.lower() in text:
            return key
    for needle, key in _NAME_HINTS:
        if needle in text:
            return key
    return DEFAULT_DRUM_SET
