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

# GM percussion notes used when borrowing a single piece from another kit.
DRUM_SOURCE_NOTES = {
    "kick": 36, "snare": 38, "rim": 37, "hat": 42, "openhat": 46,
    "clap": 39, "crash": 49, "tom1": 45, "tom2": 47, "tom3": 50,
}

# Sound categories shown in the per-piece picker
DRUM_SOURCE_CATEGORIES = (
    ("kick", "KICK"), ("snare", "SNARE"), ("rim", "RIM"),
    ("hat", "HAT"), ("openhat", "OPEN HAT"), ("crash", "CRASH"),
    ("clap", "CLAP"), ("tom1", "TOM 1"), ("tom2", "TOM 2"),
    ("tom3", "TOM 3"),
)

# key, label, GM percussion program, short description
BASE_KITS = [
    ("standard", "Standard Kit", 0,
     "Pop, rock, country, worship"),
    ("standard1", "Standard 1", 0,
     "Pop, worship, country, function bands"),
    ("standard2", "Standard 2", 0,
     "Pop, light rock, worship"),
    ("room", "Room Kit", 8,
     "Indie, folk, lo-fi, singer-songwriter"),
    ("room1", "Room 1", 8,
     "Indie rock, indie pop, bedroom worship"),
    ("room2", "Room 2", 8,
     "Indie, alternative, softer worship"),
    ("guroom", "Room Kit (GU)", 8,
     "GeneralUser GS room kit — indie, acoustic"),
    ("power", "Power Kit", 16,
     "Arena rock, punk, metal"),
    ("power1", "Power 1", 16,
     "Hair metal, grunge, pop-punk, emo"),
    ("power2", "Power 2", 16,
     "Hard rock, punk, modern worship"),
    ("electronic", "Electronic Kit", 24,
     "Synth, techno, retro electronic"),
    ("guelectronic", "Electronic Kit (GU)", 24,
     "GeneralUser GS electronic kit — synth, EDM"),
    ("dance", "Dance Kit", 24,
     "EDM, dance-pop, Eurodance, K-pop"),
    ("analog", "Analog 808", 25,
     "Hip-hop, trap, R&B, reggaeton"),
    ("analog909", "909 Kit", 25,
     "Trap, hip-hop, house, crunk"),
    ("jazz", "Jazz Kit", 32,
     "Jazz, swing, quiet storm, neo-soul"),
    ("jazz1", "Jazz 1", 32,
     "Quiet storm, neo-soul, urban gospel"),
    ("brush", "Brush Kit", 40,
     "Acoustic, ballads, intimate worship"),
    ("brush1", "Brush 1", 40,
     "Folk, acoustic praise, lo-fi prayer"),
    ("orchestra", "Orchestra Kit", 48,
     "Choral, cinematic, liturgical"),
    ("sfx", "SFX Kit", 56,
     "Ambient, experimental, cinematic"),
    ("cm64", "CM-64 Kit", 0,
     "Retro, hyperpop, digicore, chiptune"),
    ("sc88std", "SC-88 Standard", 0,
     "ChaosBank workstation kit — pop, rock, worship"),
    ("sc88room", "SC-88 Room", 8,
     "ChaosBank room kit — indie, acoustic"),
    ("sc88power", "SC-88 Power", 16,
     "ChaosBank power kit — rock, metal"),
    ("sc88jazz", "SC-88 Jazz", 32,
     "ChaosBank jazz kit — swing, R&B, gospel"),
    ("sc88brush", "SC-88 Brush", 40,
     "ChaosBank brush kit — folk, ballads, lo-fi"),
]

BASE_KIT_INFO = {key: {"label": label, "program": program, "desc": desc}
                 for key, label, program, desc in BASE_KITS}
BASE_KIT_PROGRAMS = {key: program for key, _, program, _ in BASE_KITS}
BASE_KIT_LABELS = {key: label for key, label, _, _ in BASE_KITS}

DEFAULT_DRUM_SET = "standard"

# Compact SF2 kits extracted from FluidR3 GM, GeneralUser GS and ChaosBank
# (see DRUMKIT_LICENSE.md for the licenses).
SF2_FILES = {
    "standard": "standard.sf2",
    "standard1": "standard1.sf2",
    "standard2": "standard2f.sf2",
    "room": "room.sf2",
    "room1": "room1.sf2",
    "room2": "room2.sf2",
    "guroom": "guroom.sf2",
    "power": "power.sf2",
    "power1": "power1.sf2",
    "power2": "power2.sf2",
    "electronic": "electronic.sf2",
    "guelectronic": "guelectronic.sf2",
    "dance": "dance.sf2",
    "analog": "analog808.sf2",
    "analog909": "analog909.sf2",
    "jazz": "jazz.sf2",
    "jazz1": "jazz1.sf2",
    "brush": "brush.sf2",
    "brush1": "brush1.sf2",
    "orchestra": "orchestra.sf2",
    "sfx": "sfx.sf2",
    "cm64": "cm64.sf2",
    "sc88std": "sc88std.sf2",
    "sc88room": "sc88room.sf2",
    "sc88power": "sc88power.sf2",
    "sc88jazz": "sc88jazz.sf2",
    "sc88brush": "sc88brush.sf2",
}

# key, label, base kit, per-part overrides
STYLE_DRUM_SETS = [
    # ---- pop / rock / hip-hop / electronic -------------------------
    ("synth-pop", "Synth-pop", "dance", {}),
    ("new-wave", "New wave", "standard2",
     {"hat": "electronic", "openhat": "electronic"}),
    ("hair-metal", "Hair metal", "power1", {}),
    ("arena-rock", "Arena rock", "power", {}),
    ("dance-pop", "Dance-pop", "dance", {"snare": "standard1"}),
    ("golden-age-hip-hop", "Golden age hip-hop", "analog909", {}),
    ("quiet-storm-rnb", "Quiet storm R&B", "jazz1",
     {"snare": "brush1"}),
    ("grunge", "Grunge", "power1", {}),
    ("alternative-rock", "Alternative rock", "power2",
     {"snare": "standard2"}),
    ("britpop", "Britpop", "standard1", {}),
    ("pop-punk", "Pop-punk", "power1", {}),
    ("contemporary-rnb", "Contemporary R&B", "analog909",
     {"hat": "electronic"}),
    ("neo-soul", "Neo-soul", "jazz1", {"snare": "brush1"}),
    ("boom-bap", "Boom-bap", "analog909", {}),
    ("g-funk", "G-funk", "analog909", {}),
    ("eurodance", "Eurodance", "dance", {}),
    ("teen-pop", "Teen pop", "dance", {"snare": "standard1"}),
    ("crunk", "Crunk", "analog909", {"clap": "analog909"}),
    ("emo", "Emo", "power1", {"snare": "standard1"}),
    ("post-grunge", "Post-grunge", "power1", {}),
    ("nu-metal", "Nu-metal", "power1", {}),
    ("indie-rock", "Indie rock", "room1", {}),
    ("edm", "EDM", "dance", {}),
    ("festival-pop", "Festival pop", "dance", {}),
    ("trap", "Trap", "analog909",
     {"hat": "electronic", "openhat": "electronic"}),
    ("melodic-rap", "Melodic rap", "analog909",
     {"hat": "electronic"}),
    ("indie-pop", "Indie pop", "sc88room", {"hat": "electronic"}),
    ("alt-rnb", "Alt-R&B", "analog909",
     {"snare": "jazz", "hat": "electronic"}),
    ("reggaeton", "Reggaeton", "analog909", {"hat": "electronic"}),
    ("k-pop", "K-pop", "dance", {"snare": "standard1"}),
    ("hyperpop", "Hyperpop", "cm64", {}),
    ("digicore", "Digicore", "cm64",
     {"crash": "sfx", "clap": "cm64"}),
    ("afrobeats", "Afrobeats", "analog909",
     {"snare": "room", "rim": "room"}),
    ("amapiano", "Amapiano", "analog909",
     {"snare": "jazz1", "rim": "jazz1"}),
    ("country-pop", "Country-pop", "standard1", {}),
    ("folk-pop", "Folk-pop", "brush1", {"kick": "room1"}),
    ("phonk", "Phonk", "analog909", {}),
    ("rage", "Rage", "cm64", {"snare": "analog909"}),
    ("zoomergaze", "Zoomergaze", "power1", {"snare": "room1"}),

    # ---- worship / gospel / acoustic -------------------------------
    ("acoustic-folk-praise", "Acoustic folk-praise", "sc88brush",
     {"kick": "room1"}),
    ("80s-ccm-pop", "80s CCM pop", "guelectronic",
     {"snare": "electronic"}),
    ("soft-rock", "Soft rock", "standard1", {"snare": "room"}),
    ("choral-arrangements", "Choral arrangements", "orchestra", {}),
    ("intimate-acoustic-worship", "Intimate acoustic worship", "brush1", {}),
    ("anthemic-pop-rock", "Anthemic pop-rock", "power",
     {"snare": "standard1"}),
    ("arena-rock-worship", "Arena rock worship", "power1", {}),
    ("retuned-hymns", "Retuned hymns", "orchestra", {"snare": "brush"}),
    ("americana-folk-worship", "Americana folk worship", "brush1",
     {"kick": "room1"}),
    ("ambient-synth-worship", "Ambient synth worship", "dance",
     {"crash": "sfx"}),
    ("arena-pop-worship", "Arena pop worship", "power",
     {"kick": "dance"}),
    ("contemporary-urban-gospel", "Contemporary urban gospel", "sc88jazz",
     {"snare": "analog909"}),
    ("collective-gospel-worship", "Collective gospel-worship", "jazz1",
     {"snare": "standard1"}),
    ("indie-bedroom-worship", "Indie bedroom worship", "room1",
     {"snare": "brush1"}),
    ("lo-fi-prayer-music", "Lo-fi prayer music", "brush1",
     {"kick": "room1", "crash": "sfx"}),
    ("christian-hip-hop", "Christian hip-hop", "analog909",
     {"hat": "electronic"}),
    ("christian-rnb", "Christian R&B", "analog909",
     {"snare": "jazz", "hat": "electronic"}),
    ("electronic-dance-rave-worship", "Electronic dance/rave worship",
     "dance", {}),
    ("bilingual-worship", "Bilingual worship", "standard1",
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
