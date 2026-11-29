"""Import Yamaha SFF1/SFF2 arranger styles (.sty/.prs/.sst/.bcs).

A Yamaha style is a type-0 MIDI file whose marker events name the style
sections (Main A, Fill In AA, Intro A ...), optionally followed by a CASM
chunk that maps MIDI source channels to the eight arranger parts.  This
module turns those patterns into the native style dictionary used by the
app's engine, so imported styles can be played, edited and saved like any
built-in style.
"""

import math
import os
import re
import struct
from collections import defaultdict

try:
    import mido
except Exception:                                # optional dependency
    mido = None

# Sections understood by this app (Yamaha name -> app section key)
SECTION_ALIASES = {
    "main_a": ("Main A", "Main D"),
    "main_b": ("Main B", "Main C"),
    "fill": ("Fill In AA", "Fill In BB", "Fill In CC", "Fill In DD",
             "Fill In BA"),
    "intro": ("Intro A", "Intro B", "Intro C", "SInt"),
    "ending": ("Ending A", "Ending B", "Ending C"),
}
KNOWN_MARKERS = set(x for names in SECTION_ALIASES.values() for x in names)

NOTE_TRACKS = ("melody", "melody2", "phrase")
NOTE_DESTS = {"melody": 14, "melody2": 15, "phrase": 13}

# GM drum notes used by Yamaha styles -> app drum lanes
DRUM_NOTES = {
    27: "kick", 28: "kick", 35: "kick", 36: "kick",
    37: "snare", 38: "snare", 40: "snare",
    42: "hat", 44: "hat", 54: "hat", 74: "hat",
    46: "open",
    49: "crash", 51: "crash", 57: "crash",
    39: "snare", 41: "snare",
}

GM_VOICES = (
    (0, 8, "piano"), (8, 16, "ep"), (16, 24, "organ"),
    (24, 32, "classgtr"), (32, 40, "bass"), (40, 48, "strings"),
    (48, 56, "strings"), (56, 64, "organ"), (64, 72, "strings"),
    (72, 80, "lead"), (80, 88, "lead"), (88, 96, "lead"),
)

MAX_STEPS = 32


def _gm_voice(program):
    if program is None:
        return "piano"
    for low, high, voice in GM_VOICES:
        if low <= program < high:
            return voice
    return "piano"


def _clean_name(path, track_name=""):
    base = track_name.split("\x00")[0].strip() or os.path.basename(path)
    base = re.sub(r"\.(sty|prs|sst|bcs)$", "", base, flags=re.I)
    base = re.sub(r"\.T\d+.*$", "", base, flags=re.I)
    base = re.sub(r"[_\-]+", " ", base).strip()
    if not base:
        base = os.path.basename(path)
    return base[:40]


def _parse_casm(raw):
    """Return {section_name: {source_channel: destination_channel}}."""
    result = {}
    idx = raw.find(b"CASM")
    if idx < 0:
        return result
    length = struct.unpack(">I", raw[idx + 4:idx + 8])[0]
    data = raw[idx + 8:idx + 8 + length]
    pos = 0
    while pos + 8 <= len(data) and data[pos:pos + 4] == b"CSEG":
        size = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        seg = data[pos + 8:pos + 8 + size]
        pos += 8 + size
        if len(seg) < 8 or seg[:4] != b"Sdec":
            continue
        sdec_len = struct.unpack(">I", seg[4:8])[0]
        names = seg[8:8 + sdec_len].decode("ascii", "replace")
        q = 8 + sdec_len
        mapping = {}
        while q + 8 <= len(seg):
            kind = seg[q:q + 4]
            body_len = struct.unpack(">I", seg[q + 4:q + 8])[0]
            body = seg[q + 8:q + 8 + body_len]
            q += 8 + body_len
            if kind in (b"Ctab", b"Ctb2") and len(body) >= 10:
                mapping[body[0]] = body[9]
        for name in (p.strip() for p in names.split(",")):
            if name:
                result[name] = mapping
    return result


def _split_sections(midi):
    track = midi.tracks[0]
    starts = []
    abs_tick = 0
    for index, msg in enumerate(track):
        abs_tick += msg.time
        if msg.is_meta and msg.type == "marker" and msg.text in KNOWN_MARKERS:
            starts.append((abs_tick, msg.text, index))

    ranges = {}
    for i, (tick, name, index) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else None
        ranges.setdefault(name, []).append((tick, end, index))
    return track, ranges


def _section_events(track, start, end, index):
    events = []
    abs_tick = 0
    for i, msg in enumerate(track):
        abs_tick += msg.time
        if i <= index:
            continue
        if end is not None and abs_tick >= end:
            break
        if abs_tick >= start:
            events.append((abs_tick - start, msg))
    return events


def _collect(events, step_ticks, max_steps, mapping):
    """Return (drums, bass, comp, programs, note_tracks, background)."""
    drums = defaultdict(set)
    bass = []
    comp = set()
    notes = defaultdict(list)
    background = []
    programs = {}
    active = {}
    durations = {}

    for tick, msg in events:
        if msg.type == "program_change":
            programs[msg.channel] = msg.program
            continue
        if msg.type not in ("note_on", "note_off"):
            continue
        step = int(tick // step_ticks)
        key = (msg.channel, msg.note)
        if msg.type == "note_on" and msg.velocity > 0:
            active[key] = step
            if step < 0 or step >= max_steps:
                continue
            dest = mapping.get(msg.channel)
            if dest in (8, 9):
                lane = DRUM_NOTES.get(msg.note)
                if lane:
                    drums[lane].add(step)
            elif dest == 10:
                bass.append((msg.channel, step, msg.note))
            elif dest in (11, 12):
                # Chord 1/2 parts also carry the style's background melody
                # (arpeggios and counter-lines).  Keep their pitches instead
                # of reducing them to plain comp on/off steps.
                comp.add(step)
                background.append((msg.channel, step, msg.note))
            elif dest in (13, 14, 15):
                notes[dest].append((msg.channel, step, msg.note))
        else:
            if key in active:
                durations[key] = max(1, step - active[key] + 1)
                active.pop(key, None)

    bass_entries = []
    for channel, step, note in bass:
        dur = max(1, min(8, durations.get((channel, note), 2)))
        while note < 36:
            note += 12
        while note > 71:
            note -= 12
        bass_entries.append([step, note, dur, 0, 0])

    def notes_to_entries(entries):
        converted = []
        for channel, step, note in entries:
            dur = max(1, min(32, durations.get((channel, note), 2)))
            while note < 48:
                note += 12
            while note > 84:
                note -= 12
            converted.append([step, note, dur, 0, 0])
        converted.sort(key=lambda entry: entry[0])
        return converted

    note_tracks = {}
    for dest, entries in notes.items():
        track = {13: "phrase", 14: "melody", 15: "melody2"}[dest]
        note_tracks[track] = notes_to_entries(entries)

    return (drums, bass_entries, comp, programs, note_tracks,
            notes_to_entries(background))


def _pattern(steps, length):
    chars = ["."] * length
    for step in steps:
        if 0 <= step < length:
            chars[step] = "x"
    return "".join(chars)


def _section_patterns(track, ranges, name, step_ticks, length, mapping,
                      preference=None):
    choices = preference or SECTION_ALIASES.get(name, ())
    pick = None
    for candidate in choices:
        if candidate in ranges:
            pick = candidate
            break
    if pick is None:
        return None

    start, end, index = ranges[pick][0]
    section_map = mapping.get(pick, {})
    events = _section_events(track, start, end, index)
    drums, bass, comp, programs, note_tracks, background = _collect(
        events, step_ticks, length, section_map)

    result = {key: _pattern(steps, length) for key, steps in drums.items()}
    for lane in ("kick", "snare", "hat", "open", "crash"):
        result.setdefault(lane, "." * length)
    result["bass"] = bass
    result["comp"] = _pattern(comp, length)
    result["programs"] = programs
    result.update(note_tracks)
    result["background"] = background
    return result


def convert_sty(path):
    """Convert a Yamaha style file into an app style dictionary.

    Returns ``(style_dict, info)``.  ``info`` contains details that are useful
    for diagnostics (detected sections and channel map).
    """
    if mido is None:
        raise RuntimeError("mido is required to import Yamaha styles")
    midi = mido.MidiFile(path)
    raw = open(path, "rb").read()
    mapping = _parse_casm(raw)
    track, ranges = _split_sections(midi)
    step_ticks = max(1, midi.ticks_per_beat // 4)

    tempo = 120
    name = ""
    for msg in track:
        if msg.type == "set_tempo":
            tempo = int(round(mido.tempo2bpm(msg.tempo)))
            break
    for msg in track:
        if msg.type == "track_name":
            name = _clean_name(path, msg.name)
            break
    if not name:
        name = _clean_name(path)

    main = _section_patterns(track, ranges, "main_a", step_ticks,
                             MAX_STEPS, mapping) or {}
    main_b = _section_patterns(track, ranges, "main_b", step_ticks,
                               MAX_STEPS, mapping) or {}
    fill = _section_patterns(track, ranges, "fill", step_ticks,
                             MAX_STEPS, mapping) or {}
    intro = _section_patterns(track, ranges, "intro", step_ticks,
                              MAX_STEPS, mapping) or {}
    ending = _section_patterns(track, ranges, "ending", step_ticks,
                               MAX_STEPS, mapping) or {}

    def channels_used(*sections):
        out = []
        for sec in sections:
            out.extend(sec.get("programs", {}).keys())
        return out

    comp_voice = "piano"
    for ch in channels_used(main, main_b):
        if mapping.get("Main A", {}).get(ch) in (11, 12, 13):
            comp_voice = _gm_voice((main.get("programs") or {}).get(ch))
            break

    note_voices = {"melody": "lead", "melody2": "ep", "phrase": "strings"}
    a_map = mapping.get("Main A", {})
    for track, dest in NOTE_DESTS.items():
        for ch, mapped in a_map.items():
            if mapped == dest:
                note_voices[track] = _gm_voice(
                    (main.get("programs") or {}).get(ch))
                break

    style = {
        "name": name,
        "bpm": max(50, min(200, tempo)),
        "len": MAX_STEPS,
        "comp_voice": comp_voice,
        "comp_len": 2,
        "bass_voice": "bass",
        "melody_voice": note_voices["melody"],
        "melody2_voice": note_voices["melody2"],
        "phrase_voice": note_voices["phrase"],
        "intro_bars": 1,
        "ending_bars": 1,
        "fill_len": 16,
        "kick": main.get("kick", "." * MAX_STEPS),
        "snare": main.get("snare", "." * MAX_STEPS),
        "hat": main.get("hat", "." * MAX_STEPS),
        "open": main.get("open", "." * MAX_STEPS),
        "crash": main.get("crash", "." * MAX_STEPS),
        "comp": main.get("comp", "." * MAX_STEPS),
        "bass": main.get("bass", []),
        "imported_from": os.path.basename(path),
    }
    for track in NOTE_TRACKS:
        style[track] = main.get(track, [])

    def merge_background(target, data):
        """Fold Chord 1/2 lines into a playable note track."""
        bg = data.get("background") or []
        if not bg:
            return False
        track = "phrase"
        if target.get("phrase"):
            track = "melody2" if not target.get("melody2") else "phrase"
        merged = list(target.get(track) or []) + list(bg)
        merged.sort(key=lambda entry: entry[0])
        target[track] = merged
        return True

    merge_background(style, main)

    bsec = {}
    changed = False
    for lane in ("kick", "snare", "hat", "open", "crash", "comp"):
        val = main_b.get(lane, "." * MAX_STEPS)
        if val != style[lane] and "x" in val:
            bsec[lane] = val
            changed = True
    if main_b.get("bass") and main_b["bass"] != style["bass"]:
        bsec["bass"] = main_b["bass"]
        changed = True
    for track in NOTE_TRACKS:
        if main_b.get(track) and main_b[track] != style[track]:
            bsec[track] = main_b[track]
            changed = True
    if merge_background(bsec, main_b):
        changed = True
    if changed:
        style["B"] = bsec

    for key, source in (("intro", intro), ("fill", fill),
                        ("ending", ending)):
        sec = {lane: source.get(lane, "." * MAX_STEPS)
               for lane in ("kick", "snare", "hat", "open", "crash", "comp")}
        sec["bass"] = source.get("bass", [])
        for track in NOTE_TRACKS:
            sec[track] = source.get(track, [])
        merge_background(sec, source)
        if (any("x" in sec[lane] for lane in
                ("kick", "snare", "hat", "open", "crash", "comp"))
                or sec["bass"] or any(sec[track] for track in NOTE_TRACKS)):
            style[key] = sec

    info = {
        "name": name,
        "sections": sorted(ranges.keys()),
        "casm_sections": sorted(mapping.keys()),
    }
    return style, info


def supported_file(path):
    return isinstance(path, str) and path.lower().endswith(
        (".sty", ".prs", ".sst", ".bcs"))
