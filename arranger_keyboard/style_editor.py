"""Style editor: a full-screen, DAW-style editor for arranger styles.

Everything about editing lives here so that ``pgui.py`` only has to forward
events and call ``draw``.  The editor works on the "editor data" dictionary
produced by ``App._style_to_editor_data`` and exports it again with
``App._editor_data_to_style``.

Sections:  INTRO, MAIN A, MAIN B, FILL and ENDING.  Every section has the same
tracks: six drum lanes, a chord-comp rhythm lane and a bass piano roll.  Bass
notes are written in C (C2 = the chord root); the engine transposes them to the
chord that is being played.
"""

import copy
import math
import os
import time

import pygame

from core import KEYMAP, STYLES, load_user_styles, save_user_styles
from drumsets import (BASE_KITS, BASE_KIT_LABELS, DEFAULT_DRUM_SET,
                      DRUM_SOURCE_CATEGORIES, DRUM_SOURCE_NOTES,
                      STYLE_DRUM_SETS, is_valid, label_for)
from engine import (NOTE_TRACKS, NOTE_VOL_MAX, NOTE_VOL_TRACKS,
                    TRACK_EQ_RANGE, TRACK_FX_DEFAULTS, TRACK_FX_RANGE,
                    normalize_track_eq, normalize_track_fx)
from knobwidget import Knob
from filedialog import open_audio_file
from voices import category_label

# ---- palette -------------------------------------------------------------
BG = "#12141a"
PANEL = "#1b1e26"
PANEL_HI = "#242834"
LINE = "#2c313d"
TEXT = "#e9edf5"
MUTED = "#8c96a9"
DIM = "#5a647a"
CELL = "#232733"
CELL_BEAT = "#2a2f3d"
CELL_HOVER = "#363d50"
CELL_OFF_REGION = "#171a21"
DANGER = "#ff6b6b"
WHITE = "#ffffff"

SECTIONS = [
    ("intro", "INTRO", "#36c5a0",
     "Plays once when you press INTRO, then continues into the Main section."),
    ("main_a", "MAIN A", "#3fb6ff",
     "Loops while playing. Press MAIN A to come back to it."),
    ("main_b", "MAIN B", "#a58bff",
     "Loops while playing. Switching between A and B plays the FILL first."),
    ("fill", "FILL", "#ffb02e",
     "Plays at the end of the bar when you press FILL or switch Main A / B."),
    ("ending", "ENDING", "#ff7a7a",
     "Plays once when you press ENDING, then the accompaniment stops."),
]
SECTION_KEYS = [s[0] for s in SECTIONS]
SECTION_INFO = {s[0]: s for s in SECTIONS}

# (label, data key, colour, engine drum name, open flag)
DRUMS = [
    ("KICK", "kick", "#ff7a59", "kick", False),
    ("SNARE", "snare", "#ffc247", "snare", False),
    ("RIM", "rim", "#f78fb3", "rim", False),
    ("HAT", "hat", "#5ee0b0", "hat", False),
    ("OPEN HAT", "open", "#4cc3ff", "openhat", True),
    ("CRASH", "crash", "#b58cff", "crash", False),
]
COMP_COLOR = "#7fd8ff"

BASS_BASE = 36            # C2: the chord root
ROLL_VISIBLE = 32         # default rows shown at once
ROLL_BASE_MIN = 36        # lowest selectable note (C2)
ROLL_TOP = 92             # one past the highest selectable note
ROW_H_MIN = 5
ROW_H_MAX = 18
TIMELINE_H = 20
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
BLACK = (1, 3, 6, 8, 10)

NOTE_TRACK_UI = [
    ("bass", "BASS", "bass_voice", "#3fb6ff"),
    ("melody", "MELODY", "melody_voice", "#7fd8ff"),
    ("melody2", "MELODY 2", "melody2_voice", "#a58bff"),
    ("phrase", "PHRASE", "phrase_voice", "#ffb02e"),
]
TRACK_VOICES = {key: setting for key, _, setting, _ in NOTE_TRACK_UI}

GX = 204                  # left edge of the step grid
RIGHT = 1216              # right edge of the content
# Per-tab Hi/Mid/Low EQ sliders in the left margin of the piano roll.
EQ_TOP = 476
EQ_BOTTOM = 652
EQ_COLS = (("high", "HI", 38), ("mid", "MID", 70), ("low", "LOW", 102))
DRUM_H = 19
COMP_H = 21
BASS_H = 9
UNDO_LIMIT = 60

AUDITION_SETTINGS = ("bpm", "comp_voice", "comp_len", "bass_voice",
                     "intro_bars", "ending_bars", "fill_len")


def note_name(midi):
    return "%s%d" % (NOTE_NAMES[midi % 12], midi // 12 - 1)


class StripKnob(Knob):
    """Compact rotary knob for the style editor's per-tab control strip."""

    def __init__(self, app, label, lo, hi, value, command, fmt=None):
        Knob.__init__(self, app, (0, 0), label, lo, hi, value, command, fmt)

    def place(self, cx, cy):
        self.cx, self.cy = cx, cy
        self.rect = pygame.Rect(cx - 22, cy - 22, 44, 44)

    def drag_to(self, pos):
        if self.hi - self.lo == 1:
            # Binary knob (REV): any drag movement toggles it instead of
            # needing a full 170px sweep of a 1-unit range.
            self.set_value(1 if pos[1] < self.start_y else 0, notify=True)
            return
        Knob.drag_to(self, pos)

    def draw(self, sc):
        t = (self.value - self.lo) / float(self.hi - self.lo)
        active = self.hover or self.dragging
        cx, cy = self.cx, self.cy
        ticks = 11
        for i in range(ticks):
            f = i / float(ticks - 1)
            ang = math.radians(135.0 + 270.0 * f)
            inner = 10.0
            outer = 12.0 if f <= t + 0.001 else 11.0
            x1 = cx + math.cos(ang) * inner
            y1 = cy + math.sin(ang) * inner
            x2 = cx + math.cos(ang) * outer
            y2 = cy + math.sin(ang) * outer
            color = ("#7fe4ff" if f <= t + 0.001 else "#2b3a48")
            if active and f > t:
                color = "#3b4d5f"
            pygame.draw.line(sc, color, (x1, y1), (x2, y2), 2)
        pygame.draw.circle(sc, "#0a0e14", (cx, cy + 1), 9)
        pygame.draw.circle(sc, "#6a778c" if active else "#434d5d",
                           (cx, cy), 8, 1)
        pygame.draw.circle(sc, "#343d4b", (cx, cy), 7)
        pygame.draw.circle(sc, "#242b36", (cx, cy), 5)
        ang = math.radians(135.0 + 270.0 * t)
        x2 = cx + math.cos(ang) * 6
        y2 = cy + math.sin(ang) * 6
        pygame.draw.line(sc, "#8be9ff", (cx, cy), (x2, y2), 2)
        pygame.draw.circle(sc, "#dff9ff", (int(x2), int(y2)), 1)
        label_color = "#8fb8ca" if active else "#5f8fa5"
        value_color = "#8be9ff" if active else "#6fc9e6"
        self.app.text(self.label, 7, label_color, True, (cx, cy - 20),
                      center=True)
        self.app.text(self.fmt(self.value), 8, value_color, True,
                      (cx, cy + 12), center=True)


class StyleEditor:
    def __init__(self, app):
        self.app = app
        self.data = None
        self.origin = None            # None or ("user", index)
        self.section = "main_a"
        self.hits = []
        self.drag = None
        self.popup = None
        self.confirm = None
        self.undo = []
        self.redo = []
        self.dirty = False
        self.toast = ("", 0.0)
        self.auditioning = False
        self.prev_state = None
        self.saved_style = None
        self.drum_rects = []
        self.drum_vol_rects = []
        self.drum_file_rects = []
        self.strip_knobs = []
        self.clear_fx_rect = None
        self.active_knob = None
        self.eq_sliders = []
        self._knob_cache = {}
        self._last_note_vol = {}
        self._last_drum_vol = {}
        self.comp_rect = None
        self.bass_rect = None
        self.track = "bass"
        self.roll_base = BASS_BASE
        self.roll_row_h = BASS_H
        self.roll_scroll = None
        self.zoom_in_rect = None
        self.zoom_out_rect = None
        self.timeline_rect = None
        self._drum_anchor = None
        self._drum_source_target = None
        self._drum_source_anchor = None
        self.popup_search = ""
        self.popup_search_focus = False
        self.popup_search_rect = None
        self.paste_step = 0
        self.tool = "pencil"
        self.selected = []
        self.clipboard = []
        self.step_w = 60

    @property
    def roll_rows(self):
        return max(6, min(48, int(round(ROLL_VISIBLE * BASS_H / self.roll_row_h))))

    @property
    def roll_max_base(self):
        return max(ROLL_BASE_MIN, ROLL_TOP - self.roll_rows)

    def _clamp_roll_base(self):
        self.roll_base = max(ROLL_BASE_MIN,
                             min(self.roll_max_base, self.roll_base))

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def open(self, style, origin=None):
        app = self.app
        self.data = app._style_to_editor_data(style)
        self.origin = origin
        self.section = "main_a"
        self.track = "bass"
        self.roll_base = BASS_BASE
        self.roll_row_h = BASS_H
        self.roll_scroll = None
        self.paste_step = 0
        self.selected = []
        self.clipboard = []
        self.drag = None
        self.popup = None
        self.popup_search = ""
        self.popup_search_focus = False
        self.confirm = None
        self.undo = []
        self.redo = []
        self.dirty = False
        self.toast = ("", 0.0)
        self.auditioning = False
        self.saved_style = None
        self._last_drum_vol = {}
        self.drum_file_rects = []
        self.strip_knobs = []
        self.clear_fx_rect = None
        self.active_knob = None
        self.eq_sliders = []
        self._last_note_vol = {}
        eng = app.engine
        with eng.lock:
            self.prev_state = {
                "custom": eng._custom_style,
                "index": eng.style_index,
                "tempo": eng.tempo,
                "acmp": eng.acmp,
            }
        self._normalize()
        app.style_editor_data = self.data
        app.style_editor_open = True
        app._update_ui()

    def _close_now(self):
        app = self.app
        self._restore_engine()
        self.data = None
        self.drag = None
        self.popup = None
        self.confirm = None
        app.style_editor_data = None
        app.style_editor_open = False
        app._update_ui()

    def _restore_engine(self):
        eng = self.app.engine
        if not self.auditioning:
            eng._apply_drum_set()
            eng._apply_note_vols()
            return
        eng.stop()
        if self.saved_style is not None:
            eng.select_style_dict(self.saved_style)
        elif self.prev_state:
            if self.prev_state["custom"] is not None:
                eng.select_style_dict(self.prev_state["custom"])
            else:
                eng.select_style(self.prev_state["index"])
            eng.set_tempo(self.prev_state["tempo"])
            with eng.lock:
                eng.acmp = self.prev_state.get("acmp", True)
        self.auditioning = False

    # ------------------------------------------------------------------
    # data helpers
    # ------------------------------------------------------------------
    @property
    def steps(self):
        try:
            return max(4, min(32, int(self.data.get("len", 16))))
        except (TypeError, ValueError):
            return 16

    def _sec(self, key=None):
        return self.data["sections"][key or self.section]

    def _normalize(self):
        d = self.data
        steps = self.steps
        d.setdefault("bass_voice", "bass")
        d.setdefault("intro_bars", 1)
        d.setdefault("ending_bars", 1)
        d.setdefault("fill_len", 4)
        if not is_valid(d.get("drum_kit")):
            d["drum_kit"] = DEFAULT_DRUM_SET
        samples = d.setdefault("drum_samples", {})
        if not isinstance(samples, dict):
            d["drum_samples"] = {}
        sources = d.setdefault("drum_sources", {})
        if not isinstance(sources, dict):
            d["drum_sources"] = {}
        nvols = d.setdefault("note_vols", {})
        for track in NOTE_VOL_TRACKS:
            cap = NOTE_VOL_MAX.get(track, 1.0)
            try:
                nv = max(0.0, min(cap, float(nvols.get(track, 1.0))))
            except (TypeError, ValueError):
                nv = 1.0
            nvols[track] = round(nv, 2)
        d["track_fx"] = normalize_track_fx(d.get("track_fx"))
        d["track_eq"] = normalize_track_eq(d.get("track_eq"))
        vols = d.setdefault("drum_vols", {})
        for _, dk, _, _, _ in DRUMS:
            try:
                v = max(0.0, min(1.0, float(vols.get(dk, 1.0))))
            except (TypeError, ValueError):
                v = 1.0
            vols[dk] = round(v, 2)
        d.setdefault("sections", {})
        for key in SECTION_KEYS:
            sec = d["sections"].setdefault(key, {})
            drums = sec.setdefault("drums", {})
            for _, dk, _, _, _ in DRUMS:
                drums[dk] = (drums.get(dk) or "")[:steps].ljust(steps, ".")
            sec["comp"] = (sec.get("comp") or "")[:steps].ljust(steps, ".")
            bass = []
            for e in sec.get("bass") or []:
                if not isinstance(e, (list, tuple)) or len(e) < 2:
                    continue
                entry = [e[0], e[1],
                         e[2] if len(e) > 2 else 1,
                         e[3] if len(e) > 3 else 0,
                         e[4] if len(e) > 4 else 0]
                try:
                    vel = max(0.0, min(2.0, float(e[5]))) if len(e) > 5 else 1.0
                except (TypeError, ValueError):
                    vel = 1.0
                entry.append(round(vel, 2))
                bass.append(entry)
            sec["bass"] = bass
            for track in NOTE_TRACKS:
                notes = []
                for e in sec.get(track) or []:
                    if not isinstance(e, (list, tuple)) or len(e) < 2:
                        continue
                    note = e[1]
                    if not isinstance(note, int):
                        continue
                    try:
                        vel = max(0.0, min(2.0, float(e[5]))) if len(e) > 5 else 1.0
                    except (TypeError, ValueError):
                        vel = 1.0
                    notes.append(list(e[:2]) + [
                        e[2] if len(e) > 2 else 1,
                        e[3] if len(e) > 3 else 0,
                        e[4] if len(e) > 4 else 0,
                        round(vel, 2),
                    ])
                sec[track] = notes

    def _track_notes(self):
        return self._sec().setdefault(self.track, [])

    def _track_voice(self):
        setting = TRACK_VOICES.get(self.track, "bass_voice")
        return self.data.get(setting, "bass" if self.track == "bass" else "piano")

    def _fill_len(self):
        try:
            return max(1, min(self.steps, int(self.data.get("fill_len", 4))))
        except (TypeError, ValueError):
            return 4

    def _first_step(self):
        """First step of the current section that can be edited."""
        if self.section == "fill":
            return self.steps - self._fill_len()
        return 0

    def _editable(self, step):
        return 0 <= step < self.steps and step >= self._first_step()

    def _get_cell(self, group, key, step):
        sec = self._sec()
        pat = sec["drums"][key] if group == "drum" else sec["comp"]
        return step < len(pat) and pat[step] == "x"

    def _set_cell(self, group, key, step, value):
        sec = self._sec()
        pat = sec["drums"][key] if group == "drum" else sec["comp"]
        pat = pat.ljust(self.steps, ".")
        new = pat[:step] + ("x" if value else ".") + pat[step + 1:]
        if new == pat:
            return False
        if group == "drum":
            sec["drums"][key] = new
        else:
            sec["comp"] = new
        return True

    def _row_of(self, entry):
        note = entry[1]
        if note == "T" and self.track == "bass":
            return 4
        try:
            return int(note) - self.roll_base
        except (TypeError, ValueError):
            return -1

    def _section_empty(self, key=None):
        sec = self._sec(key)
        if sec.get("bass") or "x" in sec["comp"]:
            return False
        if any(sec.get(track) for track in NOTE_TRACKS):
            return False
        return not any("x" in p for p in sec["drums"].values())

    # undo / redo ------------------------------------------------------
    def _snapshot(self):
        self.undo.append(copy.deepcopy(self._state()))
        del self.undo[:-UNDO_LIMIT]
        self.redo = []

    def _state(self):
        return {k: v for k, v in self.data.items()}

    def _restore(self, state):
        keep = self.data
        keep.clear()
        keep.update(copy.deepcopy(state))
        self._normalize()
        self._apply_drum_set()
        self._apply_note_vols()
        self._changed(mark=True)

    def _a_undo(self, _=None):
        if not self.undo:
            return
        self.redo.append(copy.deepcopy(self._state()))
        self._restore(self.undo.pop())

    def _a_redo(self, _=None):
        if not self.redo:
            return
        self.undo.append(copy.deepcopy(self._state()))
        self._restore(self.redo.pop())

    def _changed(self, mark=True):
        if mark:
            self.dirty = True
        if self.auditioning:
            eng = self.app.engine
            eng.update_style_dict(self.app._editor_data_to_style(self.data))
            try:
                eng.set_tempo(self.data.get("bpm", 120))
            except Exception:
                pass

    def _say(self, text, seconds=2.5):
        self.toast = (text, time.time() + seconds)

    # ------------------------------------------------------------------
    # audition (engine hookup)
    # ------------------------------------------------------------------
    def _ensure_audition(self):
        eng = self.app.engine
        with eng.lock:
            eng.acmp = True
        if not self.auditioning:
            style = self.app._editor_data_to_style(self.data)
            eng.select_style_dict(style)
            eng.set_tempo(self.data.get("bpm", 120))
            self.auditioning = True
        eng.audition_chord()

    def _a_play(self, _=None):
        eng = self.app.engine
        if eng.running and self.auditioning:
            eng.stop()
            return
        self._ensure_audition()
        if self.section == "main_b":
            eng.main_button("B")
        elif self.section == "main_a":
            eng.main_button("A")
        eng.play_now(self.section == "intro")
        if self.section == "ending":
            eng.ending_button()
        elif self.section == "fill":
            eng.fill_button()

    def _a_trigger(self, which):
        eng = self.app.engine
        self._ensure_audition()
        if not eng.running:
            eng.main_button("B" if which == "B" else "A")
            eng.play_now(which == "I")
            if which in ("I", "A", "B"):
                return
        if which == "I":
            eng.intro_button()
        elif which == "A":
            eng.main_button("A")
        elif which == "B":
            eng.main_button("B")
        elif which == "F":
            eng.fill_button()
        elif which == "E":
            eng.ending_button()

    def _playhead(self):
        """Step to highlight in the current tab, or None."""
        eng = self.app.engine
        if not (self.auditioning and eng.running):
            return None
        steps = self.steps
        sec, pend = eng.sec, eng.pend
        step = (eng.step - 1) % steps
        in_fill = bool(pend and pend != "I" and sec in ("A", "B")
                       and step >= steps - self._fill_len()
                       and not self._section_empty("fill"))
        if self.section == "fill":
            return step if in_fill else None
        if in_fill:
            return None
        want = {"intro": "I", "main_a": "A", "main_b": "B",
                "ending": "E"}.get(self.section)
        return step if sec == want else None

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------
    def _a_section(self, key):
        self.section = key
        self.drag = None
        self.selected = []

    def _a_track(self, key):
        if key in TRACK_VOICES:
            self.track = key
            self.drag = None
            self.selected = []

    def _a_clear_fx(self, _=None):
        """Reset the selected tab's FX strip to defaults (undoable)."""
        track = self.track
        fx = (self.data.get("track_fx") or {}).get(track) or {}
        if all(int(fx.get(f, TRACK_FX_DEFAULTS[f])) == TRACK_FX_DEFAULTS[f]
               for f in TRACK_FX_RANGE):
            return
        self._snapshot()
        self.data.setdefault("track_fx", {})[track] = {
            f: TRACK_FX_DEFAULTS[f] for f in TRACK_FX_RANGE}
        self._changed()
        self._say("FX cleared for %s" % track.upper())

    def _a_tool(self, tool):
        if tool in ("pencil", "select"):
            self.tool = tool
            self.drag = None
            if tool != "select":
                self.selected = []

    def _a_copy(self, _=None):
        if self.selected:
            self.clipboard = [copy.deepcopy(e) for e in self.selected]
            self._say("Copied %d notes." % len(self.clipboard))

    def _a_paste(self, _=None):
        if not self.clipboard:
            self._say("Nothing to paste.", 1.5)
            return
        self._snapshot()
        notes = self._track_notes()
        base = min(int(e[0]) for e in self.clipboard)
        delta = max(self._first_step(), int(self.paste_step)) - base
        added = []
        for src in self.clipboard:
            entry = copy.deepcopy(src)
            entry[0] = max(0, min(self.steps - 1, int(entry[0]) + delta))
            notes.append(entry)
            added.append(entry)
        self.selected = list(added)
        self._changed()
        self._say("Pasted %d notes at step %d." % (len(added), self.paste_step + 1))

    def _a_delete_selection(self, _=None):
        if not self.selected:
            return
        self._snapshot()
        notes = self._track_notes()
        notes[:] = [e for e in notes if e not in self.selected]
        count = len(self.selected)
        self.selected = []
        self._changed()
        self._say("Deleted %d notes." % count)

    def _a_zoom_in(self, _=None):
        self.roll_row_h = min(ROW_H_MAX, self.roll_row_h + 2)
        self._clamp_roll_base()

    def _a_zoom_out(self, _=None):
        self.roll_row_h = max(ROW_H_MIN, self.roll_row_h - 2)
        self._clamp_roll_base()

    def rename(self, name):
        self._snapshot()
        self.data["name"] = name
        self._changed()

    def _a_rename(self, _=None):
        self.app.dialog = {"kind": "style_rename",
                           "text": self.data.get("name", "Untitled"),
                           "select_all": True, "error": ""}

    def _a_bpm(self, delta):
        self._snapshot()
        bpm = int(self.data.get("bpm", 120)) + int(delta)
        self.data["bpm"] = max(50, min(200, bpm))
        self._changed()

    def _a_step_setting(self, arg):
        key, delta, lo, hi = arg
        self._snapshot()
        value = int(self.data.get(key, 1)) + delta
        self.data[key] = max(lo, min(hi, value))
        self._changed()

    def _a_fill_len(self, direction):
        steps = self.steps
        opts = sorted({o for o in (2, 4, 8, steps // 2, steps) if 1 <= o <= steps})
        cur = self._fill_len()
        idx = min(range(len(opts)), key=lambda i: abs(opts[i] - cur))
        idx = max(0, min(len(opts) - 1, idx + direction))
        if opts[idx] == cur:
            return
        self._snapshot()
        self.data["fill_len"] = opts[idx]
        self._changed()

    def _a_clear(self, _=None):
        self._snapshot()
        steps = self.steps
        sec = self._sec()
        sec["drums"] = {dk: "." * steps for _, dk, _, _, _ in DRUMS}
        sec["comp"] = "." * steps
        sec["bass"] = []
        self._changed()
        self._say("%s cleared. Ctrl+Z to undo." % SECTION_INFO[self.section][1])

    def _filter_popup_items(self):
        popup = self.popup
        if popup is None or not popup.get("searchable"):
            return
        query = self.popup_search.strip().lower()
        items = list(popup.get("all_items") or [])
        if query and not popup.get("category"):
            if popup["kind"].endswith("_voice"):
                # Search across every instrument, not just category names.
                for label, voices in self.app.engine.voice_groups():
                    items.extend((name, voice) for voice, name in voices)
            elif popup["kind"] == "drum_source":
                # Search every kit piece, e.g. "909 snare" or "crash".
                for key, label, _program, _desc in BASE_KITS:
                    for piece, pname in DRUM_SOURCE_CATEGORIES:
                        items.append(("%s \u00b7 %s" % (pname, label),
                                      ("source_kit", key, piece)))
        if query:
            words = query.split()
            items = [(label, value) for label, value in items
                     if all(word in (str(label).lower() + " "
                                     + str(value).lower()) for word in words)]
        popup["items"] = items
        popup["scroll"] = 0

    def _set_popup_items(self, items, searchable=False, keep_search=False):
        if not keep_search:
            self.popup_search = ""
        self.popup_search_focus = bool(searchable)
        self.popup["all_items"] = list(items)
        self.popup["searchable"] = bool(searchable)
        self._filter_popup_items()

    def _append_popup_text(self, text):
        cleaned = "".join(ch for ch in str(text) if ch.isprintable())
        if not cleaned:
            return
        self.popup_search += cleaned[:40]
        self._filter_popup_items()

    def _voice_popup_items(self, kind, category):
        eng = self.app.engine
        if category is not None:
            items = [("< ALL CATEGORIES", ("voice_back",))]
            wanted = category_label(category) if category.isupper() is False else category
            for label, voices in eng.voice_groups():
                if label == wanted:
                    items.extend((name, voice) for voice, name in voices)
            return items
        items = [(label, ("voice_cat", key))
                 for key, label in eng.voice_category_items()]
        if kind == "bass_voice":
            items.insert(0, ("Bass", "bass"))
        return items

    def _a_popup(self, kind):
        app = self.app
        eng = app.engine
        if self.popup and self.popup["kind"] == kind:
            self.popup = None
            return
        if kind == "copy_from":
            items = [(SECTION_INFO[k][1], k) for k in SECTION_KEYS
                     if k != self.section]
            anchor = self._copy_anchor
            layout = {}
        elif kind == "drum_kit":
            items = []
            for key, label, _program, desc in BASE_KITS:
                items.append((label + "  \u00b7  " + desc, key))
            for key, label, base, _overrides in STYLE_DRUM_SETS:
                items.append((label + "  \u00b7  "
                              + BASE_KIT_LABELS.get(base, "Kit"), key))
            anchor = self._drum_anchor or pygame.Rect(280, 24, 130, 28)
            layout = {"cols": 3, "rows": 14, "row_h": 24, "width": 780}
        else:
            items = self._voice_popup_items(kind, None)
            anchor = self._voice_anchor.get(kind, pygame.Rect(GX, 300, 200, 22))
            layout = {}
        self.popup = {"kind": kind, "items": items, "scroll": 0,
                      "anchor": anchor, "rects": []}
        self.popup.update(layout)
        if kind == "copy_from" or kind == "drum_kit":
            self.popup_search_focus = False
            self.popup["all_items"] = list(items)
            self.popup["searchable"] = False
        else:
            self._set_popup_items(items, searchable=True)

    def _a_pick(self, value):
        popup = self.popup
        if popup is None:
            return
        if popup["kind"] == "drum_source":
            if isinstance(value, tuple) and value:
                if value[0] == "source_cat":
                    popup["category"] = value[1]
                    self._set_popup_items(
                        self._drum_source_items(value[1]), searchable=True)
                    return
                if value[0] == "source_back":
                    popup["category"] = None
                    self._set_popup_items(
                        self._drum_source_items(), searchable=True)
                    return
            self.popup = None
            if isinstance(value, tuple) and value:
                if value[0] == "source_reset":
                    self._reset_drum_source()
                elif value[0] == "source_file":
                    self._a_pick_drum_file(self._drum_source_target)
                elif value[0] == "source_kit":
                    self._set_drum_source(value[1], value[2])
            return
        if isinstance(value, tuple) and value:
            if value[0] == "voice_cat":
                popup["category"] = value[1]
                self._set_popup_items(self._voice_popup_items(
                    popup["kind"], value[1]), searchable=True)
                return
            if value[0] == "voice_back":
                popup["category"] = None
                self._set_popup_items(
                    self._voice_popup_items(popup["kind"], None),
                    searchable=True)
                return
        self.popup = None
        kind = popup["kind"]
        if kind == "copy_from":
            self._snapshot()
            self._sec()["drums"] = copy.deepcopy(self._sec(value)["drums"])
            self._sec()["comp"] = self._sec(value)["comp"]
            self._sec()["bass"] = copy.deepcopy(self._sec(value)["bass"])
            self._changed()
            self._say("Copied from %s." % SECTION_INFO[value][1])
            return
        if kind == "drum_kit":
            self._snapshot()
            self.data["drum_kit"] = value
            self._apply_drum_set()
            self._preview_drum_set()
            self._changed()
            self._say("Drum set: %s." % label_for(value), 2.0)
            return
        self._snapshot()
        self.data[kind] = value
        try:
            self.app.synth.ensure_instrument(value)
        except Exception:
            pass
        self._changed()

    def _apply_drum_set(self):
        setter = getattr(self.app.synth, "set_drum_set", None)
        if setter is not None:
            try:
                setter(self.data.get("drum_kit", DEFAULT_DRUM_SET))
            except Exception:
                pass
        samples = getattr(self.app.synth, "set_drum_samples", None)
        if samples is not None:
            try:
                samples(self.data.get("drum_samples") or {})
            except Exception:
                pass
        sources = getattr(self.app.synth, "set_drum_sources", None)
        if sources is not None:
            try:
                sources(self.data.get("drum_sources") or {})
            except Exception:
                pass

    def _drum_source_items(self, category=None):
        if category is None:
            items = [("USE KIT DEFAULT", ("source_reset",)),
                     ("LOAD AUDIO FILE...", ("source_file",))]
            items.extend((label, ("source_cat", piece))
                         for piece, label in DRUM_SOURCE_CATEGORIES)
            return items
        items = [("< ALL SOUND CATEGORIES", ("source_back",))]
        piece = category
        for key, label, _program, _desc in BASE_KITS:
            items.append(("%s  \u00b7  %s" % (label, piece.upper()),
                          ("source_kit", key, piece)))
        return items

    def _a_drum_source(self, name):
        self._drum_source_target = name
        items = self._drum_source_items()
        anchor = self._drum_source_anchor or pygame.Rect(8, 162, 14, 12)
        self.popup = {"kind": "drum_source", "items": items, "scroll": 0,
                      "anchor": anchor, "rects": [],
                      "cols": 1, "rows": 12, "row_h": 24, "width": 420,
                      "category": None}
        self._set_popup_items(items, searchable=True)

    def _set_drum_source(self, kit_key, piece=None):
        name = self._drum_source_target
        if name is None:
            return
        note = DRUM_SOURCE_NOTES.get(piece or name, 36)
        self._snapshot()
        self.data.setdefault("drum_sources", {})[name] = [kit_key, note]
        self.app.synth.set_user_drum_source(name, kit_key, note)
        self._changed()
        self._say("%s from %s." % (piece or name, label_for(kit_key)), 2.0)

    def _reset_drum_source(self):
        name = self._drum_source_target
        if name is None:
            return
        self._snapshot()
        self.data.get("drum_samples", {}).pop(name, None)
        self.data.get("drum_sources", {}).pop(name, None)
        self.app.synth.clear_user_drum(name)
        self._changed()
        self._say("%s: kit sound restored." % name, 2.0)

    def _a_pick_drum_file(self, name):
        path = open_audio_file("Choose %s sample" % str(name).upper())
        if not path:
            return
        self._snapshot()
        self.data.setdefault("drum_samples", {})[name] = path
        if not self.app.synth.load_user_drum(name, path):
            self.data["drum_samples"].pop(name, None)
            self._say("Could not load that audio file.", 3.0)
            return
        self._changed()
        self._say("%s: %s" % (name, os.path.basename(path)), 2.5)

    def _a_clear_drum_file(self, name):
        samples = self.data.get("drum_samples") or {}
        sources = self.data.get("drum_sources") or {}
        if name not in samples and name not in sources:
            return
        self._snapshot()
        samples.pop(name, None)
        sources.pop(name, None)
        self.app.synth.clear_user_drum(name)
        self._changed()
        self._say("%s: back to kit sound." % name, 2.0)

    def _apply_note_vols(self):
        eng = self.app.engine
        for track in NOTE_VOL_TRACKS:
            eng.set_note_track_volume(track, self._note_vol(track))

    @staticmethod
    def _note_velocity(entry):
        if len(entry) < 6:
            return 1.0
        try:
            return max(0.0, min(2.0, float(entry[5])))
        except (TypeError, ValueError):
            return 1.0

    def _adjust_note_velocity(self, entry, delta):
        self._snapshot()
        # Freshly painted notes are 5-element lists; pad with the
        # default velocity before writing slot 5.
        while len(entry) < 6:
            entry.append(1.0 if len(entry) == 5 else 0)
        entry[5] = round(max(0.0, min(2.0,
                                      self._note_velocity(entry) + delta)), 2)
        self._changed()

    def _preview_drum_set(self):
        synth = self.app.synth
        for name, vel in (("kick", 0.55), ("hat", 0.35), ("snare", 0.45)):
            try:
                synth.play_drum(name, vel)
            except Exception:
                pass

    def _a_open_ui(self, voice):
        label = self.app.engine.voice_label(voice)
        self.app._open_plugin_editor(voice, label)
        err_fn = getattr(self.app.synth, "plugin_error", None)
        if err_fn is not None:
            err = err_fn(voice)
            if err:
                self._say(err, 4.0)

    def _a_close(self, _=None):
        if self.dirty:
            self.confirm = {"kind": "discard",
                            "text": "Discard your unsaved changes?",
                            "yes": "DISCARD", "no": "KEEP EDITING"}
        else:
            self._close_now()

    def _a_delete(self, _=None):
        if not (self.origin and self.origin[0] == "user"):
            return
        self.confirm = {"kind": "delete",
                        "text": "Delete \u201c%s\u201d permanently?" %
                                self.data.get("name", ""),
                        "yes": "DELETE", "no": "CANCEL"}

    def _a_save(self, _=None):
        self._save(copy_=False)

    def _a_save_copy(self, _=None):
        self._save(copy_=True)

    def _save(self, copy_):
        styles = load_user_styles()
        style = self.app._editor_data_to_style(self.data)
        idx = None
        if (not copy_ and self.origin and self.origin[0] == "user"
                and 0 <= self.origin[1] < len(styles)):
            idx = self.origin[1]
        taken = {s.get("name") for i, s in enumerate(styles) if i != idx}
        taken |= {s["name"] for s in STYLES}
        base = (style.get("name") or "Untitled").strip() or "Untitled"
        name = base
        if name in taken:
            name = base + " copy"
            n = 2
            while name in taken:
                name = "%s copy %d" % (base, n)
                n += 1
        style["name"] = name
        self.data["name"] = name
        if idx is None:
            styles.append(style)
            idx = len(styles) - 1
        else:
            styles[idx] = style
        if not save_user_styles(styles):
            self._say("Could not write the styles file.", 4)
            return
        self.origin = ("user", idx)
        self.dirty = False
        self.saved_style = style
        eng = self.app.engine
        was_running = eng.running
        if self.auditioning:
            eng.update_style_dict(style)
        else:
            eng.select_style_dict(style)
        if not was_running:
            eng.set_tempo(style.get("bpm", 120))
        self.app._update_ui()
        self._say("Saved \u201c%s\u201d." % name)

    def _confirm_yes(self):
        kind = self.confirm["kind"]
        self.confirm = None
        if kind == "discard":
            self._close_now()
        elif kind == "delete" and self.origin:
            styles = load_user_styles()
            idx = self.origin[1]
            if 0 <= idx < len(styles):
                del styles[idx]
                save_user_styles(styles)
            self.saved_style = None
            self.dirty = False
            self._close_now()

    # ------------------------------------------------------------------
    # events
    # ------------------------------------------------------------------
    def handle_event(self, e):
        t = e.type
        if t == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
            self._down(e.pos, e.button)
        elif t == pygame.MOUSEMOTION:
            self._move(e.pos)
        elif t == pygame.MOUSEBUTTONUP and e.button in (1, 3):
            self._up(e.pos)
        elif t == pygame.MOUSEWHEEL:
            self._wheel(e.y)
        elif t == pygame.KEYDOWN:
            self._key(e)
        elif t == pygame.KEYUP:
            ch = self.app._key_char(e)
            midi = KEYMAP.get(ch)
            if midi is not None and midi in self.app.kb_keys:
                self.app.kb_keys.discard(midi)
                self.app._key_release(midi)

    def _key(self, e):
        mod = getattr(e, "mod", 0)
        command = bool(mod & (pygame.KMOD_META | pygame.KMOD_CTRL))
        if self.confirm:
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._confirm_yes()
            elif e.key == pygame.K_ESCAPE:
                self.confirm = None
            return
        if e.key == pygame.K_ESCAPE:
            if self.popup:
                if self.popup.get("category") is not None:
                    self.popup["category"] = None
                    if self.popup["kind"] == "drum_source":
                        items = self._drum_source_items()
                    else:
                        items = self._voice_popup_items(
                            self.popup["kind"], None)
                    self._set_popup_items(items, searchable=True)
                else:
                    self.popup = None
            else:
                self._a_close()
            return
        if self.popup is not None and self.popup_search_focus:
            if e.key == pygame.K_BACKSPACE:
                self.popup_search = self.popup_search[:-1]
                self._filter_popup_items()
            elif e.key == pygame.K_DELETE:
                self.popup_search = ""
                self._filter_popup_items()
            return
        if command and e.key == pygame.K_z:
            if mod & pygame.KMOD_SHIFT:
                self._a_redo()
            else:
                self._a_undo()
        elif command and e.key == pygame.K_s:
            self._a_save()
        elif command and e.key == pygame.K_c:
            self._a_copy()
        elif command and e.key == pygame.K_x:
            self._a_copy()
            self._a_delete_selection()
        elif command and e.key == pygame.K_v:
            self._a_paste()
        elif e.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
            self._a_delete_selection()
        elif e.key == pygame.K_SPACE:
            self._a_play()
        elif pygame.K_1 <= e.key <= pygame.K_5:
            self._a_section(SECTION_KEYS[e.key - pygame.K_1])
        elif e.key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
            keys = [k for k, _, _, _ in NOTE_TRACK_UI]
            idx = keys.index(self.track) if self.track in keys else 0
            delta = -1 if e.key == pygame.K_LEFTBRACKET else 1
            self._a_track(keys[(idx + delta) % len(keys)])
        elif not command:
            ch = self.app._key_char(e)
            midi = KEYMAP.get(ch)
            if midi is not None and midi not in self.app.kb_keys:
                self.app.kb_keys.add(midi)
                self.app._key_press(midi)

    def _down(self, pos, button):
        if self.confirm:
            for rect, yes in self.confirm.get("rects", []):
                if rect.collidepoint(pos):
                    if yes:
                        self._confirm_yes()
                    else:
                        self.confirm = None
                    return
            return
        if self.popup:
            if (self.popup_search_rect is not None
                    and self.popup_search_rect.collidepoint(pos)):
                self.popup_search_focus = True
                return
            for rect, value in self.popup["rects"]:
                if rect.collidepoint(pos):
                    if value is not None:
                        self._a_pick(value)
                    return
            self.popup = None
            return
        knob = self._knob_at(pos)
        if knob is not None and button == 1:
            self._snapshot()
            knob.begin_drag(pos)
            self.active_knob = knob
            return
        if (button == 1 and self.clear_fx_rect is not None
                and self.clear_fx_rect.collidepoint(pos)):
            self._a_clear_fx()
            return
        for band, trect in self.eq_sliders:
            if trect.collidepoint(pos) and button == 1:
                self._snapshot()
                self.drag = {"kind": "eq", "band": band}
                self._eq_drag_to(pos)
                return
        if button == 1:
            for hit in reversed(self.hits):
                if hit[0].collidepoint(pos):
                    getattr(self, "_a_" + hit[1])(hit[2])
                    return
        self._grid_down(pos, button)

    def _step_at(self, x):
        return int((x - GX) // self.step_w)

    def _drum_vol(self, key):
        vols = self.data.get("drum_vols") or {}
        try:
            return max(0.0, min(1.0, float(vols.get(key, 1.0))))
        except (TypeError, ValueError):
            return 1.0

    def _note_vol(self, track):
        vols = self.data.get("note_vols") or {}
        cap = NOTE_VOL_MAX.get(track, 1.0)
        try:
            return max(0.0, min(cap, float(vols.get(track, 1.0))))
        except (TypeError, ValueError):
            return 1.0

    def _set_note_vol(self, track, value):
        cap = NOTE_VOL_MAX.get(track, 1.0)
        value = round(max(0.0, min(cap, float(value))), 2)
        vols = self.data.setdefault("note_vols", {})
        if vols.get(track) == value:
            return False
        vols[track] = value
        if value > 0.0:
            self._last_note_vol[track] = value
        self.app.engine.set_note_track_volume(track, value)
        return True

    def _set_drum_vol(self, key, value):
        value = round(max(0.0, min(1.0, float(value))), 2)
        vols = self.data.setdefault("drum_vols", {})
        if vols.get(key) == value:
            return False
        vols[key] = value
        if value > 0.0:
            self._last_drum_vol[key] = value
        return True

    def _grid_down(self, pos, button):
        steps = self.steps
        if button == 3:
            for rect, name in self.drum_file_rects:
                if rect.collidepoint(pos):
                    self._a_clear_drum_file(name)
                    return
        if (self.timeline_rect is not None
                and self.timeline_rect.collidepoint(pos)):
            self.paste_step = max(0, min(steps - 1, self._step_at(pos[0])))
            self._say("Paste starts at step %d." % (self.paste_step + 1), 1.5)
            return
        for key, hit_rect, track_rect in self.drum_vol_rects:
            if hit_rect.collidepoint(pos):
                self._drum_vol_down(key, track_rect, pos, button)
                return
        step = self._step_at(pos[0])
        for key, rect in self.drum_rects:
            if rect.collidepoint(pos) and 0 <= step < steps:
                self._paint_down("drum", key, step, button)
                return
        if self.comp_rect and self.comp_rect.collidepoint(pos) and 0 <= step < steps:
            self._paint_down("comp", None, step, button)
            return
        track = getattr(self, "roll_scroll_rect", None)
        if track is not None and track.collidepoint(pos):
            self._snapshot()
            self.roll_scroll = {"track": pygame.Rect(track)}
            self._scroll_to(pos)
            return
        if self.bass_rect and self.bass_rect.collidepoint(pos):
            if self.tool == "select":
                self._select_down(pos, button)
            else:
                self._bass_down(pos, button)

    def _select_down(self, pos, button):
        hit = self._entry_at(pos)
        shift = bool(pygame.key.get_mods() & (pygame.KMOD_SHIFT | pygame.KMOD_CTRL | pygame.KMOD_META))
        if hit:
            entry, _zone = hit
            if button == 3:
                if entry in self.selected:
                    self.selected.remove(entry)
                return
            if shift:
                if entry in self.selected:
                    self.selected.remove(entry)
                else:
                    self.selected.append(entry)
            else:
                if entry not in self.selected:
                    self.selected = [entry]
            step, row = self._bass_cell(pos)
            self.drag = {
                "kind": "move_sel",
                "start_step": step,
                "start_row": row,
                "orig": [(e, int(e[0]),
                          e[1] if isinstance(e[1], int)
                          else self.roll_base + self._row_of(e))
                         for e in self.selected],
                "moved": False,
                "snapped": False,
            }
            return
        if button == 3:
            self.selected = []
            return
        if not shift:
            self.selected = []
        step, row = self._bass_cell(pos)
        self.drag = {"kind": "marquee", "start": (step, row),
                     "cur": (step, row)}

    def _drum_vol_down(self, key, track, pos, button):
        self._snapshot()
        if button == 3:
            cur = self._drum_vol(key)
            if cur > 0.0:
                self._last_drum_vol[key] = cur
                target = 0.0
            else:
                target = self._last_drum_vol.get(key, 1.0)
                if target <= 0.0:
                    target = 1.0
            if self._set_drum_vol(key, target):
                self._changed()
                if target > 0.0 and not (self.auditioning and self.app.engine.running):
                    self._preview_cell("drum", key)
            return
        val = (pos[0] - track.x) / float(max(1, track.w))
        changed = self._set_drum_vol(key, val)
        if changed:
            self._changed()
        self.drag = {"kind": "drum_vol", "key": key, "track": track,
                     "changed": changed}

    # painting ---------------------------------------------------------
    def _paint_down(self, group, key, step, button):
        if not self._editable(step):
            return
        current = self._get_cell(group, key, step)
        value = (not current) if button == 1 else False
        self._snapshot()
        self.drag = {"kind": "paint", "group": group, "key": key,
                     "value": value, "last": step}
        if self._set_cell(group, key, step, value):
            self._changed()
            if value:
                self._preview_cell(group, key)

    def _preview_cell(self, group, key):
        synth = self.app.synth
        try:
            if group == "drum":
                vol = self._drum_vol(key)
                if vol <= 0.0:
                    return
                for _, dk, _, name, open_ in DRUMS:
                    if dk == key:
                        synth.play_drum(name, 0.8 * vol, open_)
        except Exception:
            pass

    # note roll --------------------------------------------------------
    def _scroll_to(self, pos):
        track = self.roll_scroll.get("track") if self.roll_scroll else None
        if track is None:
            return
        total = ROLL_TOP - ROLL_BASE_MIN
        thumb_h = max(18, int(track.h * self.roll_rows / float(total)))
        span = max(1, track.h - thumb_h)
        ratio = max(0.0, min(1.0, (pos[1] - track.y - thumb_h / 2.0) / span))
        base = ROLL_BASE_MIN + int(round(ratio * self.roll_max_base
                                         - ratio * ROLL_BASE_MIN))
        new_base = max(ROLL_BASE_MIN, min(self.roll_max_base, base))
        if new_base != self.roll_base:
            self.roll_base = new_base
            self._changed()

    def _bass_cell(self, pos):
        r = self.bass_rect
        step = self._step_at(pos[0])
        rh = self.roll_row_h
        row = self.roll_rows - 1 - int((pos[1] - r.y) // rh)
        return step, max(0, min(self.roll_rows - 1, row))

    def _entry_rect(self, entry):
        row = self._row_of(entry)
        if not (0 <= row < self.roll_rows):
            return None
        r = self.bass_rect
        sw = self.step_w
        rh = self.roll_row_h
        length = max(1, min(int(entry[2]), self.steps - int(entry[0])))
        y = r.y + (self.roll_rows - 1 - row) * rh
        return pygame.Rect(GX + int(entry[0]) * sw + 1, y + 1,
                           length * sw - 2, rh - 2)

    def _entry_at(self, pos):
        for entry in reversed(self._track_notes()):
            rect = self._entry_rect(entry)
            if rect is not None and rect.collidepoint(pos):
                zone = "edge" if pos[0] >= rect.right - 8 else "body"
                return entry, zone
        return None

    def _preview_bass(self, row):
        voice = self._track_voice()
        vel = 0.5 * self._note_vol("bass")
        if vel <= 0.0:
            return
        try:
            self.app.synth.play(voice, self.roll_base + row, 0.3, vel)
        except Exception:
            pass

    def _preview_note_track(self, track):
        voice = self.data.get(TRACK_VOICES.get(track, "melody_voice"), "piano")
        vel = 0.5 * self._note_vol(track)
        if vel <= 0.0:
            return
        try:
            self.app.synth.play(voice, 64, 0.25, vel)
        except Exception:
            pass

    def _bass_down(self, pos, button):
        step, row = self._bass_cell(pos)
        notes = self._track_notes()
        hit = self._entry_at(pos)
        if button == 3:
            if hit:
                self._snapshot()
                notes.remove(hit[0])
                self._changed()
            return
        if hit:
            entry, zone = hit
            self._snapshot()
            if zone == "edge":
                self.drag = {"kind": "resize", "entry": entry}
            else:
                self.drag = {"kind": "move", "entry": entry,
                             "grab": step - int(entry[0]), "moved": False}
            return
        if not self._editable(step) or not (0 <= step < self.steps):
            return
        self._snapshot()
        entry = [step, self.roll_base + row, 1, 0, 0]
        notes.append(entry)
        self._changed()
        self._preview_bass(row)
        self.drag = {"kind": "resize", "entry": entry}

    # motion / release -------------------------------------------------
    def _move(self, pos):
        if self.active_knob is not None:
            self.active_knob.drag_to(pos)
            return
        knob = self._knob_at(pos)
        for k in self.strip_knobs:
            k.hover = (k is knob)
        if self.roll_scroll is not None:
            self._scroll_to(pos)
            return
        drag = self.drag
        if not drag or not self.data:
            return
        if drag.get("kind") == "eq":
            self._eq_drag_to(pos)
            return
        steps = self.steps
        if drag["kind"] == "drum_vol":
            track = drag["track"]
            val = (pos[0] - track.x) / float(max(1, track.w))
            if self._set_drum_vol(drag["key"], val):
                drag["changed"] = True
                self._changed()
            return
        if drag["kind"] == "paint":
            step = max(0, min(steps - 1, self._step_at(pos[0])))
            if step == drag["last"]:
                return
            lo, hi = sorted((drag["last"], step))
            drag["last"] = step
            changed = False
            for s in range(lo, hi + 1):
                if self._editable(s) and self._set_cell(
                        drag["group"], drag["key"], s, drag["value"]):
                    changed = True
            if changed:
                self._changed()
            return
        if drag["kind"] == "marquee":
            step, row = self._bass_cell(pos)
            drag["cur"] = (step, row)
            s0, s1 = sorted((drag["start"][0], step))
            r0, r1 = sorted((drag["start"][1], row))
            picked = []
            for entry in self._track_notes():
                erow = self._row_of(entry)
                if (s0 <= int(entry[0]) <= s1 and r0 <= erow <= r1):
                    picked.append(entry)
            self.selected = list(picked)
            return
        if drag["kind"] == "move_sel":
            step, row = self._bass_cell(pos)
            ds = step - drag["start_step"]
            dr = row - drag["start_row"]
            if ds == 0 and dr == 0 and not drag["moved"]:
                return
            if not drag["snapped"]:
                self._snapshot()
                drag["snapped"] = True
            for entry, orig_step, orig_note in drag["orig"]:
                entry[0] = max(0, min(steps - 1, orig_step + ds))
                if isinstance(entry[1], int):
                    entry[1] = max(0, min(127, orig_note + dr))
                entry[2] = max(1, min(int(entry[2]), steps - int(entry[0])))
            drag["moved"] = True
            self._changed()
            return
        step, row = self._bass_cell(pos)
        entry = drag["entry"]
        if drag["kind"] == "resize":
            new_len = max(1, min(steps - int(entry[0]), step - int(entry[0]) + 1))
            if new_len != entry[2]:
                entry[2] = new_len
                entry[3] = min(entry[3], new_len)
                entry[4] = min(entry[4], new_len)
                self._changed()
        elif drag["kind"] == "move":
            first = self._first_step()
            new_pos = max(first, min(steps - 1, step - drag["grab"]))
            new_note = self.roll_base + row
            same_row = (entry[1] == new_note or
                        (entry[1] == "T" and self.track == "bass" and row == 4))
            if new_pos != entry[0] or not same_row:
                entry[0] = new_pos
                if not same_row:
                    entry[1] = new_note
                    self._preview_bass(row)
                entry[2] = max(1, min(int(entry[2]), steps - new_pos))
                drag["moved"] = True
                self._changed()

    def _up(self, pos):
        if self.active_knob is not None:
            self.active_knob.dragging = False
            self.active_knob = None
            return
        self.roll_scroll = None
        drag = self.drag
        self.drag = None
        if not drag or not self.data:
            return
        if drag["kind"] == "eq":
            return
        if drag["kind"] == "drum_vol":
            if not (self.auditioning and self.app.engine.running):
                self._preview_cell("drum", drag["key"])
            return
        if drag["kind"] == "move" and not drag["moved"]:
            notes = self._track_notes()
            if drag["entry"] in notes:
                notes.remove(drag["entry"])
                self._changed()
        if drag["kind"] in ("move", "resize"):
            notes = self._track_notes()
            entry = drag["entry"]
            notes[:] = [e for e in notes
                        if e is entry or not (e[0] == entry[0] and e[1] == entry[1])]

    def _wheel(self, direction):
        if self.popup:
            popup = self.popup
            count = len(popup["items"])
            page = max(1, int(popup.get("cols", 1))
                       * int(popup.get("rows", 10)))
            popup["scroll"] = max(0, min(max(0, count - page),
                                         popup["scroll"] - direction))
            return
        if self.data:
            pos = pygame.mouse.get_pos()
            knob = self._knob_at(pos)
            if knob is not None:
                self._snapshot()
                knob.nudge(direction)
                return
            for band, trect in self.eq_sliders:
                if trect.collidepoint(pos):
                    self._snapshot()
                    self._set_eq_val(self.track, band,
                                     self._eq_val(self.track, band)
                                     + (1 if direction > 0 else -1))
                    return
            for key, hit_rect, _ in self.drum_vol_rects:
                if hit_rect.collidepoint(pos):
                    self._snapshot()
                    if self._set_drum_vol(key, self._drum_vol(key) + 0.05 * direction):
                        self._changed()
                    return
            if self.bass_rect and self.bass_rect.collidepoint(pos):
                hit = self._entry_at(pos)
                if hit is not None:
                    entry, _zone = hit
                    self._adjust_note_velocity(entry, 0.05 * direction)
                    return
                step = 12 if not (pygame.key.get_mods() & pygame.KMOD_SHIFT) else 1
                new_base = max(ROLL_BASE_MIN,
                               min(self.roll_max_base,
                                   self.roll_base - direction * step))
                if new_base != self.roll_base:
                    self.roll_base = new_base
                return

    # ------------------------------------------------------------------
    # drawing helpers
    # ------------------------------------------------------------------
    def _rr(self, sc, rect, color, radius=6, border=None, width=1):
        pygame.draw.rect(sc, color, rect, border_radius=radius)
        if border:
            pygame.draw.rect(sc, border, rect, width, border_radius=radius)

    def _button(self, sc, rect, label, action, arg=None, kind="normal",
                enabled=True, active=False, size=12, accent=None):
        mouse = pygame.mouse.get_pos()
        hover = enabled and rect.collidepoint(mouse)
        if kind == "primary":
            top, bot = ("#5cc4ff", "#2c8fd4") if hover else ("#4bb5f7", "#237ec2")
            border, fg = "#144b73", "#06121c"
        elif kind == "danger":
            top, bot = ("#522c32", "#321b1f") if hover else ("#3f2328", "#261619")
            border, fg = "#6b3036", DANGER
        elif active:
            base = accent or "#3fb6ff"
            top, bot = base, base
            border, fg = "#1a2a38", "#06121c"
        else:
            top, bot = ("#464f66", "#2a303f") if hover else ("#353c4d", "#212632")
            border, fg = "#151820", TEXT
        if not enabled:
            top, bot, border, fg = PANEL, PANEL, LINE, DIM
        r = min(9, max(5, rect.h // 2))
        key = ("edbtn3d", rect.w, rect.h, top, bot, border, r, enabled, active)
        cap = self.app.image_cache.get(key)
        if cap is None:
            from pgui import rounded_surface
            sh_pad = 3
            cap = pygame.Surface((rect.w, rect.h + sh_pad), pygame.SRCALPHA)
            if enabled:
                pygame.draw.rect(cap, (0, 0, 0, 120),
                                 (0, sh_pad, rect.w, rect.h),
                                 border_radius=r)
            face = rounded_surface(rect.w, rect.h, r, top, bot, border, 1)
            if enabled:
                pygame.draw.line(face, (255, 255, 255, 95 if not active else 125),
                                 (max(4, r), 1), (rect.w - max(5, r), 1))
                pygame.draw.line(face, (0, 0, 0, 80),
                                 (max(4, r), rect.h - 2), (rect.w - max(5, r), rect.h - 2))
            cap.blit(face, (0, 0))
            self.app.image_cache[key] = cap
        sc.blit(cap, rect.topleft)
        self.app.text(label, size, fg, True, center=rect.center)
        if enabled:
            self.hits.append((rect, action, arg))

    def _label(self, sc, s, size, color, pos, bold=True, right=False,
               center=False):
        return self.app.text(s, size, color, bold, pos, center=center,
                             right=right)

    # ------------------------------------------------------------------
    # drawing
    # ------------------------------------------------------------------
    def draw(self, sc):
        if not self.data:
            return
        self.hits = []
        self._voice_anchor = {}
        self._copy_anchor = pygame.Rect(GX, 118, 120, 28)
        sc.fill(BG)
        self._draw_topbar(sc)
        self._draw_tabs(sc)
        self._draw_options(sc)
        self._draw_grid(sc)
        self._draw_eq_sliders(sc)
        self._draw_footer(sc)
        if self.popup:
            self._draw_popup(sc)
        if self.confirm:
            self._draw_confirm(sc)

    def _draw_topbar(self, sc):
        app = self.app
        self._rr(sc, pygame.Rect(0, 0, 1240, 60), PANEL, 0)
        pygame.draw.line(sc, LINE, (0, 60), (1240, 60))
        self._button(sc, pygame.Rect(24, 14, 84, 32), "< BACK", "close")
        self._label(sc, "STYLE", 9, DIM, (126, 12))
        if self.dirty:
            self._label(sc, "* UNSAVED", 9, "#ffb02e", (170, 12))
        name_rect = pygame.Rect(124, 24, 150, 28)
        mouse = pygame.mouse.get_pos()
        hover = name_rect.collidepoint(mouse)
        name = app._clip_text(self.data.get("name", "Untitled"), 16, 112, True)
        self._label(sc, name, 16, TEXT, (name_rect.x, name_rect.y + 3))
        self._label(sc, "RENAME" if hover else "EDIT", 9,
                    "#3fb6ff" if hover else DIM, (name_rect.right, name_rect.y + 9),
                    right=True)
        self.hits.append((name_rect, "rename", None))

        # Drum kit picker (top bar, beside the style name)
        kit_label = label_for(self.data.get("drum_kit", DEFAULT_DRUM_SET))
        kit_text = app._clip_text("KIT: " + kit_label, 9, 104, True)
        self._drum_anchor = pygame.Rect(280, 24, 130, 28)
        self._button(sc, self._drum_anchor, kit_text + "  v", "popup",
                     "drum_kit", size=9)

        # tempo
        self._label(sc, "TEMPO", 9, DIM, (424, 12))
        self._button(sc, pygame.Rect(424, 26, 26, 26), "-", "bpm", -1)
        self._label(sc, str(self.data.get("bpm", 120)), 16, TEXT, (472, 39),
                    center=True)
        self._button(sc, pygame.Rect(494, 26, 26, 26), "+", "bpm", 1)
        steps = self.steps
        self._label(sc, "GRID", 9, DIM, (548, 12))
        self._label(sc, "%d steps - %d/4" % (steps, steps // 4), 12,
                    MUTED, (548, 30))

        # undo / redo
        self._button(sc, pygame.Rect(680, 14, 62, 32), "UNDO", "undo",
                     enabled=bool(self.undo))
        self._button(sc, pygame.Rect(748, 14, 62, 32), "REDO", "redo",
                     enabled=bool(self.redo))

        playing = self.auditioning and app.engine.running
        self._button(sc, pygame.Rect(836, 14, 88, 32),
                     "STOP" if playing else "> PLAY", "play",
                     kind="primary" if not playing else "normal",
                     active=playing, accent="#ff7a7a")
        self._button(sc, pygame.Rect(932, 14, 72, 32), "SAVE", "save",
                     kind="primary")
        self._button(sc, pygame.Rect(1010, 14, 96, 32), "SAVE COPY",
                     "save_copy")
        can_delete = bool(self.origin and self.origin[0] == "user")
        self._button(sc, pygame.Rect(1112, 14, 104, 32), "DELETE", "delete",
                     kind="danger", enabled=can_delete)

    def _draw_tabs(self, sc):
        x = 24
        y = 72
        w = (RIGHT - 24 - 4 * 8) // 5
        mouse = pygame.mouse.get_pos()
        for key, label, color, _ in SECTIONS:
            rect = pygame.Rect(x, y, w, 40)
            active = key == self.section
            hover = rect.collidepoint(mouse)
            self._rr(sc, rect, PANEL_HI if (active or hover) else PANEL, 8,
                     color if active else LINE, 2 if active else 1)
            pygame.draw.rect(sc, color, pygame.Rect(rect.x + 12, rect.y + 12, 6, 16),
                             border_radius=3)
            self._label(sc, label, 13, TEXT if active else MUTED,
                        (rect.x + 28, rect.centery - 8))
            if self._section_empty(key):
                self._label(sc, "default", 9, DIM,
                            (rect.right - 12, rect.centery - 5), right=True)
            else:
                pygame.draw.circle(sc, color, (rect.right - 18, rect.centery), 4)
            self.hits.append((rect, "section", key))
            x += w + 8

    def _draw_options(self, sc):
        app = self.app
        key = self.section
        accent = SECTION_INFO[key][2]
        y = 120
        self._label(sc, SECTION_INFO[key][1], 11, accent, (24, y + 7))
        x = 112
        copy_rect = pygame.Rect(x, y, 112, 28)
        self._copy_anchor = copy_rect
        self._button(sc, copy_rect, "COPY FROM v", "popup", "copy_from",
                     size=11)
        x = copy_rect.right + 8
        self._button(sc, pygame.Rect(x, y, 74, 28), "CLEAR", "clear", size=11)
        x += 74 + 24
        if key in ("intro", "ending"):
            setting = "intro_bars" if key == "intro" else "ending_bars"
            self._label(sc, "BARS", 9, DIM, (x, y + 9))
            self._button(sc, pygame.Rect(x + 40, y, 26, 28), "-",
                         "step_setting", (setting, -1, 1, 4))
            self._label(sc, str(self.data.get(setting, 1)), 14, TEXT,
                        (x + 84, y + 14), center=True)
            self._button(sc, pygame.Rect(x + 102, y, 26, 28), "+",
                         "step_setting", (setting, 1, 1, 4))
            x += 144
        elif key == "fill":
            self._label(sc, "LENGTH", 9, DIM, (x, y + 9))
            self._button(sc, pygame.Rect(x + 48, y, 26, 28), "-",
                         "fill_len", -1)
            self._label(sc, "%d steps" % self._fill_len(), 13, TEXT,
                        (x + 118, y + 14), center=True)
            self._button(sc, pygame.Rect(x + 162, y, 26, 28), "+",
                         "fill_len", 1)
            x += 204
        self._label(sc, "CHORD: %s" % app.engine.chord_label(), 10, "#7fd8ff",
                    (x + 6, y + 8))

        # audition buttons
        labels = [("INTRO", "I"), ("MAIN A", "A"), ("MAIN B", "B"),
                  ("FILL", "F"), ("ENDING", "E")]
        bw = 72
        total = len(labels) * (bw + 6) - 6
        bx = RIGHT - total
        self._label(sc, "TRIGGER", 9, DIM, (bx - 14, y + 9), right=True)
        eng = app.engine
        for label, which in labels:
            current = False
            if self.auditioning and eng.running:
                current = {"I": eng.sec == "I", "A": eng.sec == "A",
                           "B": eng.sec == "B", "E": eng.sec == "E",
                           "F": False}[which]
            self._button(sc, pygame.Rect(bx, y, bw, 28), label, "trigger",
                         which, size=10, active=current)
            bx += bw + 6

    def _draw_grid(self, sc):
        app = self.app
        steps = self.steps
        sw = max(24, min(62, (RIGHT - GX) // steps))
        self.step_w = sw
        key = self.section
        accent = SECTION_INFO[key][2]
        first = self._first_step()
        head = self._playhead()
        mouse = pygame.mouse.get_pos()

        # step numbers
        top = 142
        for i in range(steps):
            x = GX + i * sw
            beat = i % 4 == 0
            on = head == i
            color = WHITE if on else (MUTED if beat else DIM)
            label = str(i // 4 + 1) if beat else "\u00b7"
            self._label(sc, label, 11 if beat else 12, color,
                        (x + sw // 2, top + 7), center=True)
        y = top + 20

        # drums ---------------------------------------------------------
        self.drum_rects = []
        self.drum_vol_rects = []
        self.drum_file_rects = []
        samples = self.data.get("drum_samples") or {}
        for label, dk, color, name, _open in DRUMS:
            rect = pygame.Rect(GX, y, steps * sw, DRUM_H)
            self.drum_rects.append((dk, rect))
            vol = self._drum_vol(dk)
            icon = pygame.Rect(8, y + (DRUM_H - 12) // 2, 14, 12)
            self._drum_source_anchor = icon
            custom = name in samples
            hover_file = icon.collidepoint(mouse)
            fill = "#3fb6ff" if custom else (
                "#35405a" if hover_file else "#232936")
            edge = "#b7efff" if (custom or hover_file) else LINE
            pygame.draw.rect(sc, fill, icon, border_radius=2)
            pygame.draw.rect(sc, edge, icon, 1, border_radius=2)
            pygame.draw.rect(sc, edge, (icon.x + 1, icon.y + 1,
                                        icon.w - 2, 3), border_radius=1)
            if custom:
                pygame.draw.circle(sc, "#06121c", icon.center, 2)
            self.hits.append((icon, "drum_source", name))
            self.drum_file_rects.append((icon, name))
            pygame.draw.circle(sc, color if vol > 0 else DIM,
                               (28, y + DRUM_H // 2), 4)
            self._label(sc, label, 10, MUTED if vol > 0 else DIM,
                        (38, y + DRUM_H // 2 - 6))
            track = pygame.Rect(98, y + (DRUM_H - 10) // 2, 62, 10)
            hit = pygame.Rect(94, y + 1, 102, DRUM_H - 2)
            self.drum_vol_rects.append((dk, hit, track))
            active_vol = (self.drag and self.drag.get("kind") == "drum_vol"
                          and self.drag.get("key") == dk)
            hover_vol = (not self.drag) and hit.collidepoint(mouse)
            self._rr(sc, track, "#171a22", 5,
                     "#485268" if (hover_vol or active_vol) else LINE)
            fw = int(round(track.w * vol))
            if fw > 0:
                fill_rect = pygame.Rect(track.x, track.y, max(4, fw), track.h)
                self._rr(sc, fill_rect, color, 5)
            kx = track.x + max(3, min(track.w - 3, fw))
            pygame.draw.circle(
                sc, WHITE if (hover_vol or active_vol) else "#d7dfeb",
                (kx, track.centery), 5 if (hover_vol or active_vol) else 4)
            self._label(sc, "%d%%" % int(round(vol * 100)), 9,
                        TEXT if (hover_vol or active_vol) else (MUTED if vol > 0 else DIM),
                        (196, y + DRUM_H // 2 - 5), right=True)
            pat = self._sec()["drums"][dk]
            self._draw_lane(sc, y, DRUM_H, pat, color, sw, first, mouse)
            y += DRUM_H
        y += 8

        # comp ----------------------------------------------------------
        self._draw_strip(sc, y, "CHORD COMP", "comp_voice",
                         self.data.get("comp_voice", "piano"), comp=True)
        y += 24
        self.comp_rect = pygame.Rect(GX, y, steps * sw, COMP_H)
        pygame.draw.circle(sc, COMP_COLOR, (32, y + COMP_H // 2), 4)
        self._label(sc, "RHYTHM", 11, MUTED, (46, y + COMP_H // 2 - 7))
        self._draw_lane(sc, y, COMP_H, self._sec()["comp"], COMP_COLOR, sw,
                        first, mouse)
        y += COMP_H + 8

        # note track selector -------------------------------------------
        tw = 112
        gap = 6
        tx = 24
        for key, label, _, color in NOTE_TRACK_UI:
            rect = pygame.Rect(tx, y, tw, 20)
            active = key == self.track
            hover = rect.collidepoint(mouse)
            self._rr(sc, rect, color if active else (
                CELL_HOVER if hover else PANEL_HI), 5,
                None if active else LINE)
            self._label(sc, label, 9, "#06121c" if active else TEXT,
                        rect.center, center=True)
            self.hits.append((rect, "track", key))
            tx += tw + gap
        for label, action, arg, width in (
                ("SELECT", "tool", "select", 74),
                ("PENCIL", "tool", "pencil", 74),
                ("COPY", "copy", None, 64),
                ("PASTE", "paste", None, 64),
                ("DEL", "delete_selection", None, 52),
        ):
            rect = pygame.Rect(tx, y, width, 20)
            active = action == "tool" and arg == self.tool
            self._button(sc, rect, label, action, arg, size=9, active=active)
            tx += width + 6
        y += 24

        voice_setting = TRACK_VOICES.get(self.track, "bass_voice")
        self._draw_strip(sc, y, "VOICE", voice_setting,
                         self._track_voice(), comp=False)
        y += 24
        self._draw_roll(sc, y, sw, accent, first, mouse)
        y += TIMELINE_H + self.roll_rows * self.roll_row_h

        # playhead ------------------------------------------------------
        if head is not None:
            x = GX + head * sw
            pygame.draw.line(sc, WHITE, (x, top + 18), (x, y), 2)

    def _draw_lane(self, sc, y, h, pat, color, sw, first, mouse):
        for i in range(len(pat[:self.steps])):
            rect = pygame.Rect(GX + i * sw + 1, y + 1, sw - 2, h - 2)
            region = i >= first
            on = pat[i] == "x"
            if on:
                fill = color if region else "#4a5163"
            elif not region:
                fill = CELL_OFF_REGION
            elif rect.collidepoint(mouse) and not self.drag:
                fill = CELL_HOVER
            else:
                fill = CELL_BEAT if (i // 4) % 2 == 0 else CELL
            self._rr(sc, rect, fill, 5)

    def _draw_strip(self, sc, y, title, setting, voice, comp):
        app = self.app
        self._label(sc, title, 10, TEXT, (24, y + 4))
        label = app.engine.voice_label(voice) if voice != "bass" else "Bass"
        label = app._clip_text(label, 11, 210, True)
        rect = pygame.Rect(GX, y, 250, 20)
        self._button(sc, rect, label + "  v", "popup", setting, size=11)
        self._voice_anchor[setting] = rect
        x = rect.right + 8
        if voice.startswith(("vst3:", "au:")):
            self._button(sc, pygame.Rect(x, y, 84, 20), "OPEN UI", "open_ui",
                         voice, size=10)
            x += 92
        if comp:
            self._label(sc, "NOTE LENGTH", 9, DIM, (x + 8, y + 5))
            x += 92
            self._button(sc, pygame.Rect(x, y, 20, 20), "-",
                         "step_setting", ("comp_len", -1, 1, self.steps),
                         size=11)
            self._label(sc, "%d" % int(self.data.get("comp_len", 2)), 12, TEXT,
                        (x + 36, y + 10), center=True)
            self._button(sc, pygame.Rect(x + 52, y, 20, 20), "+",
                         "step_setting", ("comp_len", 1, 1, self.steps),
                         size=11)

    def _draw_roll(self, sc, y, sw, accent, first, mouse):
        steps = self.steps
        rows = self.roll_rows
        rh = self.roll_row_h
        h = rows * rh
        self._clamp_roll_base()

        # Timeline / step ruler directly above the piano roll
        timeline = pygame.Rect(GX, y, steps * sw, TIMELINE_H)
        self.timeline_rect = timeline
        pygame.draw.rect(sc, "#101820", timeline)
        pygame.draw.rect(sc, "#2c313d", timeline, 1)
        for i in range(steps):
            x = GX + i * sw
            beat = i % 4 == 0
            pygame.draw.line(sc, "#3a4152" if beat else "#242a35",
                             (x, y), (x, y + TIMELINE_H))
            if beat:
                self._label(sc, str(i // 4 + 1), 8, MUTED,
                            (x + 3, y + 5))
        px = GX + self.paste_step * sw
        pygame.draw.rect(sc, "#3fb6ff", (px, y + 2, max(2, sw - 2), 4),
                         border_radius=2)
        self._label(sc, "PASTE @ %d" % (self.paste_step + 1), 8, "#8be9ff",
                    (timeline.right + 8, y + 4))

        ry0 = y + TIMELINE_H
        r = pygame.Rect(GX, ry0, steps * sw, h)
        self.bass_rect = r

        for row in range(rows):
            ry = ry0 + (rows - 1 - row) * rh
            midi = self.roll_base + row
            black = midi % 12 in BLACK
            rowrect = pygame.Rect(GX, ry, steps * sw, rh)
            pygame.draw.rect(sc, "#191c24" if black else "#20242e", rowrect)
            if midi % 12 == 0:
                pygame.draw.line(sc, "#3a4152", (GX, ry + rh - 1),
                                 (GX + steps * sw, ry + rh - 1))
            keyrect = pygame.Rect(GX - 70, ry, 62, rh)
            pygame.draw.rect(sc, "#0f1116" if black else "#d9dee8", keyrect)
            if midi % 12 in (0, 4, 7):
                self._label(sc, note_name(midi), 8,
                            "#8c96a9" if black else "#2a2f3a",
                            (keyrect.right - 6, ry + rh // 2 + 1),
                            center=False, right=True)
        for i in range(steps):
            x = GX + i * sw
            beat = i % 4 == 0
            pygame.draw.line(sc, "#3a4152" if beat else "#2a2f3a", (x, ry0),
                             (x, ry0 + h))
            if i < first:
                pygame.draw.rect(sc, CELL_OFF_REGION,
                                 pygame.Rect(x, ry0, sw, h))

        rng = "%s - %s" % (note_name(self.roll_base),
                           note_name(self.roll_base + rows - 1))
        self._label(sc, rng, 9, MUTED, (24, ry0 + 2))
        self._label(sc, "wheel: octave", 8, DIM, (24, ry0 + 14))
        self._label(sc, "shift+wheel: 1", 8, DIM, (24, ry0 + 26))

        # Per-track gain/FX knobs live in the footer strip
        # (_draw_track_strip); this margin stays clear for the keybed.

        # Paste anchor line
        pygame.draw.line(sc, "#3fb6ff", (px, y), (px, ry0 + h), 1)

        # Hover crosshair + note readout
        hover_step = None
        hover_midi = None
        if r.collidepoint(mouse):
            hover_step = max(0, min(steps - 1, self._step_at(mouse[0])))
            row = rows - 1 - int((mouse[1] - ry0) // rh)
            hover_midi = self.roll_base + max(0, min(rows - 1, row))
            col_x = GX + hover_step * sw
            line_y = ry0 + (rows - 1 - (hover_midi - self.roll_base)) * rh
            col = pygame.Surface((sw, h), pygame.SRCALPHA)
            col.fill((127, 216, 255, 26))
            sc.blit(col, (col_x, ry0))
            band = pygame.Surface((steps * sw, rh), pygame.SRCALPHA)
            band.fill((255, 255, 255, 30))
            sc.blit(band, (GX, line_y))
            pygame.draw.line(sc, "#7fd8ff", (col_x, ry0), (col_x, ry0 + h), 1)
            pygame.draw.line(sc, "#dff9ff", (GX, line_y + rh // 2),
                             (GX + steps * sw, line_y + rh // 2), 1)

        for entry in self._track_notes():
            rect = self._entry_rect(entry)
            if rect is None:
                continue
            third = entry[1] == "T"
            fill = "#ffb02e" if third else accent
            self._rr(sc, rect, fill, 3)
            if entry in self.selected:
                pygame.draw.rect(sc, "#ffffff", rect, 2, border_radius=3)
            if third:
                self._label(sc, "3rd", 9, "#2a1a00", rect.center, center=True)
            pygame.draw.rect(sc, "#06121c",
                             pygame.Rect(rect.right - 4, rect.y + 2, 2, rect.h - 4))

        # Marquee rectangle while selecting
        drag = self.drag
        if drag and drag.get("kind") == "marquee":
            s0, s1 = sorted((drag["start"][0], drag["cur"][0]))
            r0, r1 = sorted((drag["start"][1], drag["cur"][1]))
            mx = GX + s0 * sw
            my = ry0 + (rows - 1 - r1) * rh
            mw = (s1 - s0 + 1) * sw
            mh = (r1 - r0 + 1) * rh
            marquee = pygame.Surface((mw, mh), pygame.SRCALPHA)
            marquee.fill((127, 216, 255, 45))
            sc.blit(marquee, (mx, my))
            pygame.draw.rect(sc, "#3fb6ff", (mx, my, mw, mh), 1)

        # Floating zoom magnifier
        zx = GX + steps * sw - 28
        self.zoom_in_rect = pygame.Rect(zx, ry0 + 4, 22, 22)
        self.zoom_out_rect = pygame.Rect(zx, ry0 + 30, 22, 22)
        for rect, sign, action in ((self.zoom_in_rect, "+", "zoom_in"),
                                   (self.zoom_out_rect, "-", "zoom_out")):
            hot = rect.collidepoint(mouse)
            self._rr(sc, rect, "#3fb6ff" if hot else "#1b3a4a", 11,
                     "#0c2405" if hot else LINE)
            self._label(sc, sign, 14, "#ffffff", rect.center, True,
                        center=True)
            self.hits.append((rect, action, None))

        # Visible vertical scroll bar
        total = ROLL_TOP - ROLL_BASE_MIN
        sx = min(RIGHT - 10, GX + steps * sw + 6)
        track = pygame.Rect(sx, ry0, 8, h)
        self.roll_scroll_rect = track
        pygame.draw.rect(sc, "#121b22", track, border_radius=4)
        pygame.draw.rect(sc, "#3a4152", track, 1, border_radius=4)
        thumb_h = max(18, int(track.h * rows / float(total)))
        span = max(1, self.roll_max_base - ROLL_BASE_MIN)
        thumb_y = track.y + int((track.h - thumb_h)
                                * (self.roll_base - ROLL_BASE_MIN) / float(span))
        thumb = pygame.Rect(track.x + 1, thumb_y, track.w - 2, thumb_h)
        pygame.draw.rect(sc, "#3fb6ff" if track.collidepoint(mouse) else "#2a647d",
                         thumb, border_radius=3)

        if hover_step is not None:
            tip = "%s  step %d" % (note_name(hover_midi), hover_step + 1)
            hit = self._entry_at(mouse)
            if hit is not None:
                entry, _zone = hit
                tip += "  \u00b7  vol %d%%" % int(
                    round(self._note_velocity(entry) * 100))
            tw = self.app.text(tip, 9, "#ffffff", True).get_width() + 12
            tx = min(1232 - tw, max(8, mouse[0] + 12))
            ty = max(8, mouse[1] - 22)
            box = pygame.Rect(tx, ty, tw, 18)
            self._rr(sc, box, "#08161e", 4, "#2f657b")
            self._label(sc, tip, 9, "#dff9ff", (box.x + 6, box.y + 4))

    # Fields of the per-tab FX strip under the piano roll.
    # (field, label, step); step None = toggle button.
    # (field, label, lo, hi, formatter) for the per-tab knob strip.
    STRIP_SPECS = (
        ("gain", "GAIN", 0, 200, lambda v: "%d%%" % int(v)),
        ("reverse", "REVERSE", 0, 200, lambda v: "%d%%" % int(v)),
        ("echo", "ECHO", 0, 100, lambda v: "%d" % int(v)),
        ("times", "TIMES", 1, 8, lambda v: "%d" % int(v)),
        ("room", "ROOM", 0, 100, lambda v: "%d" % int(v)),
        ("attack", "ATTACK", 0, 100, lambda v: "%d" % int(v)),
        ("release", "RELEASE", 0, 100, lambda v: "%d" % int(v)),
    )

    def _gain_knob(self, track, label, hi, fmt):
        key = ("gain", track, hi)
        knob = self._knob_cache.get(key)
        if knob is None:
            def cmd(value, _track=track):
                self._set_note_vol(_track, value / 100.0)
                self._changed()
            knob = StripKnob(self.app, label, 0, hi, 100, cmd, fmt)
            self._knob_cache[key] = knob
        return knob

    def _fx_knob(self, track, label, field, fmt):
        key = (field, track)
        knob = self._knob_cache.get(key)
        if knob is None:
            def cmd(value, _track=track, _field=field):
                fx = self.data.setdefault("track_fx", {}).setdefault(
                    _track, {})
                if fx.get(_field) != value:
                    fx[_field] = value
                    self._changed()
            lo, hi = 0, 100
            if field == "times":
                lo, hi = 1, 8
            elif field == "reverse":
                lo, hi = 0, 200
            knob = StripKnob(self.app, label, lo, hi, 0, cmd, fmt)
            self._knob_cache[key] = knob
        return knob

    def _knob_at(self, pos):
        for knob in self.strip_knobs:
            if knob.rect.collidepoint(pos):
                return knob
        return None

    def _eq_val(self, part, band):
        eqs = self.data.get("track_eq") or {}
        try:
            return float(eqs.get(part, {}).get(band, 0.0))
        except (TypeError, ValueError):
            return 0.0

    def _set_eq_val(self, part, band, value):
        lo, hi, _step = TRACK_EQ_RANGE
        value = round(max(lo, min(hi, float(value))), 1)
        eqs = self.data.setdefault("track_eq", {})
        cur = eqs.setdefault(part, {})
        if round(float(cur.get(band, 0.0)), 1) == value:
            return False
        cur[band] = value
        self._changed()
        return True

    def _eq_drag_to(self, pos):
        band = self.drag.get("band")
        lo, hi, _step = TRACK_EQ_RANGE
        span = float(EQ_BOTTOM - EQ_TOP)
        value = hi - (pos[1] - EQ_TOP) / span * (hi - lo)
        self._set_eq_val(self.track, band, int(round(value)))

    def _draw_eq_sliders(self, sc):
        """Hi/Mid/Low vertical sliders for the selected tab, left of the roll."""
        self.eq_sliders = []
        if not self.data:
            return
        track = self.track
        color = next((c for k, _l, _s, c in NOTE_TRACK_UI if k == track),
                     "#3fb6ff")
        self._label(sc, "EQ", 9, MUTED, (70, 446), center=True)
        mid_y = (EQ_TOP + EQ_BOTTOM) / 2.0
        for band, label, cx in EQ_COLS:
            value = self._eq_val(track, band)
            self._label(sc, label, 8, MUTED, (cx, 460), center=True)
            trect = pygame.Rect(cx - 14, EQ_TOP - 6, 28,
                                EQ_BOTTOM - EQ_TOP + 12)
            pygame.draw.rect(sc, "#12181f",
                             pygame.Rect(cx - 4, EQ_TOP, 8,
                                         EQ_BOTTOM - EQ_TOP),
                             border_radius=3)
            pygame.draw.rect(sc, LINE,
                             pygame.Rect(cx - 4, EQ_TOP, 8,
                                         EQ_BOTTOM - EQ_TOP),
                             1, border_radius=3)
            hy = EQ_TOP + (12.0 - value) / 24.0 * (EQ_BOTTOM - EQ_TOP)
            if abs(value) > 0.01:
                top = min(mid_y, hy)
                height = max(2, int(abs(hy - mid_y)))
                pygame.draw.rect(sc, color,
                                 pygame.Rect(cx - 3, top, 6, height),
                                 border_radius=2)
            pygame.draw.line(sc, "#2a303c", (cx - 6, mid_y), (cx + 6, mid_y), 1)
            hrect = pygame.Rect(cx - 11, int(hy) - 5, 22, 10)
            pygame.draw.rect(sc, "#cfd8e6", hrect, border_radius=4)
            pygame.draw.rect(sc, "#2f657b", hrect, 1, border_radius=4)
            self._label(sc, "%+d" % int(round(value)) if value else "0",
                        8, TEXT, (cx, EQ_BOTTOM + 6), center=True)
            self.eq_sliders.append((band, trect))

    def _draw_track_strip(self, sc):
        """Gain + FX knobs for the selected piano-roll tab (footer, left)."""
        self.strip_knobs = []
        self.clear_fx_rect = None
        track = self.track
        color = next((c for k, _l, _s, c in NOTE_TRACK_UI if k == track),
                     "#3fb6ff")
        self._label(sc, track.upper(), 9, color, (430, 744))
        fx = (self.data.get("track_fx") or {}).get(track) or {}
        vol = self._note_vol(track)
        for i, (field, label, _lo, _hi, fmt) in enumerate(self.STRIP_SPECS):
            if field == "gain":
                cap = 200 if track == "bass" else 100
                knob = self._gain_knob(track, label, cap, fmt)
                current = int(round(vol * 100))
            else:
                knob = self._fx_knob(track, label, field, fmt)
                current = int(fx.get(field, TRACK_FX_DEFAULTS[field]))
            knob.place(64 + i * 54, 748)
            knob.set_value(max(knob.lo, min(knob.hi, current)))
            knob.draw(sc)
            self.strip_knobs.append(knob)
        # Clear-FX button: resets this tab's FX strip to defaults in one
        # click (undoable), so saved styles stop carrying old echo/room/
        # reverse ghosts without hunting every knob down.
        active = any(int(fx.get(f, TRACK_FX_DEFAULTS[f]))
                     != TRACK_FX_DEFAULTS[f] for f in TRACK_FX_RANGE)
        btn = pygame.Rect(24, 700, 52, 22)
        self.clear_fx_rect = btn
        hot = btn.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(sc, "#2a1c22" if active else "#1a2029", btn,
                         border_radius=5)
        pygame.draw.rect(sc, "#a05668" if (active or hot) else LINE, btn,
                         1, border_radius=5)
        self._label(sc, "CLR FX", 8, "#e0a8b4" if active else "#8fa0b5",
                    (btn.centerx, btn.y + 7), center=True)

    def _draw_footer(self, sc):
        key = self.section
        accent = SECTION_INFO[key][2]
        y = 706
        pygame.draw.line(sc, LINE, (24, y - 8), (RIGHT, y - 8))
        msg = SECTION_INFO[key][3]
        msg_w = self.app.text(msg, 12, accent).get_width()
        self._label(sc, msg, 12, accent, (RIGHT, y), right=True)
        text, until = self.toast
        if text and time.time() < until:
            self._label(sc, text, 12, "#7fe0a8",
                        (RIGHT - msg_w - 16, y), right=True)
        # Per-tab knob strip on the left; the hints sit on the right.
        self._draw_track_strip(sc)
        hy = 744
        hint2 = ("1-5 sections  -  Space play  -  Cmd/Ctrl+Z undo  "
                 "-  Cmd/Ctrl+S save")
        self._label(sc, hint2, 9, DIM, (RIGHT, hy), bold=False, right=True)
        w2 = self.app.text(hint2, 9, DIM).get_width()
        if self._section_empty():
            hint1 = ("Empty \u2014 the engine plays a generated default "
                     "for this section until you add steps.")
        else:
            hint1 = ("Wheel over note: volume - SELECT: marquee/move/copy - "
                     "PENCIL paints - click timeline for paste step")
        self._label(sc, hint1, 9, MUTED, (RIGHT - w2 - 16, hy),
                    bold=False, right=True)

    # popups -----------------------------------------------------------
    def _draw_popup(self, sc):
        popup = self.popup
        items = popup["items"]
        cols = max(1, int(popup.get("cols", 1)))
        rows = max(1, int(popup.get("rows", 10)))
        row_h = max(18, int(popup.get("row_h", 28)))
        page = cols * rows
        visible = items[popup["scroll"]:popup["scroll"] + page]
        anchor = popup["anchor"]
        w = popup.get("width") or max(220, anchor.w)
        searchable = bool(popup.get("searchable"))
        header = 32 if searchable else 0
        h = header + rows * row_h + 8
        x = max(8, min(1232 - w, anchor.x))
        y = anchor.bottom + 4
        if y + h > 764:
            y = max(8, anchor.y - h - 4)
        box = pygame.Rect(x, y, w, h)
        self._rr(sc, box, "#171a22", 8, "#3a4152")
        popup["rects"] = []
        mouse = pygame.mouse.get_pos()
        if searchable:
            field = pygame.Rect(box.x + 6, box.y + 5, w - 12, 23)
            self.popup_search_rect = field
            pygame.draw.rect(sc, "#0b2430", field, border_radius=5)
            pygame.draw.rect(sc, "#3fb6ff" if self.popup_search_focus
                             else "#2f657b", field, 1, border_radius=5)
            if self.popup_search:
                self._label(sc, self.popup_search, 10, "#dff9ff",
                            (field.x + 8, field.y + 5))
                sx = field.x + 8 + self.app.text(
                    self.popup_search, 10, "#dff9ff").get_width() + 2
            else:
                self._label(sc, "Search...", 10, "#5f8293",
                            (field.x + 8, field.y + 5))
                sx = field.x + 16
            if self.popup_search_focus and (pygame.time.get_ticks() // 450) % 2 == 0:
                pygame.draw.line(sc, "#8be9ff", (sx, field.y + 4),
                                 (sx, field.bottom - 4), 1)
        else:
            self.popup_search_rect = None
        col_w = max(1, (w - 8) // cols)
        for i, (label, value) in enumerate(visible):
            col = i // rows
            row = i % rows
            rect = pygame.Rect(box.x + 4 + col * col_w,
                               box.y + header + 4 + row * row_h,
                               col_w - 4, row_h - 2)
            if rect.collidepoint(mouse):
                self._rr(sc, rect, CELL_HOVER, 5)
            current = value is not None and self.data.get(popup["kind"]) == value
            text = self.app._clip_text(label, 10, rect.w - 16, True)
            nav = isinstance(value, tuple) and value and value[0] in (
                "voice_cat", "voice_back", "source_reset", "source_file",
                "source_cat", "source_back")
            if value is None or nav:
                self._label(sc, text, 9, "#5f8293",
                            (rect.x + 8, rect.y + (row_h - 16) // 2), True)
            else:
                self._label(sc, text, 10, "#3fb6ff" if current else TEXT,
                            (rect.x + 8, rect.y + (row_h - 16) // 2))
            popup["rects"].append((rect, value))
        if len(items) > page:
            self._label(sc, "scroll for more", 9, DIM,
                        (box.right - 8, box.bottom - 12), right=True)

    def _draw_confirm(self, sc):
        sc.blit(self.app.scrim, (0, 0))
        box = pygame.Rect(0, 0, 440, 170)
        box.center = (620, 360)
        self._rr(sc, box, PANEL, 12, "#3a4152", 2)
        self._label(sc, self.confirm["text"], 16, TEXT,
                    (box.centerx, box.y + 52), center=True)
        yes = pygame.Rect(box.x + 28, box.bottom - 62, 180, 38)
        no = pygame.Rect(box.right - 208, box.bottom - 62, 180, 38)
        mouse = pygame.mouse.get_pos()
        for rect, label, danger in ((yes, self.confirm["yes"], True),
                                    (no, self.confirm["no"], False)):
            hover = rect.collidepoint(mouse)
            if danger:
                fill = "#4a2a2f" if hover else "#3a2327"
                border, fg = "#6b3036", DANGER
            else:
                fill = "#4cb8ff" if hover else "#3fa6ee"
                border, fg = None, "#06121c"
            self._rr(sc, rect, fill, 8, border)
            self._label(sc, label, 13, fg, rect.center, center=True)
        self.confirm["rects"] = [(yes, True), (no, False)]
