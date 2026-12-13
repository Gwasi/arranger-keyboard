"""Pygame interface: LCD, controls, digital readouts and the F1-B5 keybed."""

import json
import math
import os
import sys
import time
import uuid
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from core import (APP_H, APP_W, BLACK_PCS, COL_ACCENT, COL_EDGE, COL_LCD_TX,
                  COL_MUTED, COL_ORANGE, COL_PANEL_BOT, COL_PANEL_TOP,
                  COL_TX, KEY_HIGH, KEY_LOW, KEYMAP, NOTE_NAMES, SPLIT,
                  STYLES, load_user_styles, save_user_styles)
from drumsets import DEFAULT_DRUM_SET, recommend_set
from engine import Engine, NOTE_TRACKS
from filedialog import open_style_file
from keybindings import (BINDABLE, action_for, load_bindings, save_bindings)
from recorder import PerformanceRecorder
from fontkit import UnicodeFonts
from midi_input import MidiInput
from style_editor import StyleEditor
from voices import CATEGORIES, DEFAULT_CATEGORY, category_label
from synth import Synth as SynthFallback
from yamaha_style import convert_sty, supported_file

try:
    from soundbank import BankSynth
except Exception:
    BankSynth = None

SONG_FILE = (Path.home() / "Library" / "Application Support"
             / "Arranger Keyboard" / "songs.json")
SONG_ROWS = 12
SONG_ROW_H = 40
SONG_ROW_GAP = 4
SIDEBAR_X = 1000
SIDEBAR_W = 224
SIDEBAR_Y = 16
SIDEBAR_H = 724
KEY_X = 40
KEY_W = 940
KEY_W_HIDDEN = APP_W - 36 - KEY_X
KEY_Y = 326

def note_label(midi):
    return NOTE_NAMES[midi % 12] + str(midi // 12 - 1)


BTN_COLORS = {
    "normal": ("#4b5363", "#2b303a", "#14181e", "#eef3fa"),
    "hover": ("#586274", "#343a46", "#181d25", "#ffffff"),
    "press": ("#2e333e", "#22262e", "#101318", "#d2dae6"),
    "on": ("#2782ad", "#124c6b", "#0b2433", "#ffffff"),
    "on_hover": ("#2f93c2", "#16597c", "#0c2a3b", "#ffffff"),
    "on_press": ("#175878", "#0e3b53", "#091e2b", "#e6f7ff"),
}


def rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ca, cb = rgb(a), rgb(b)
    return tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def grad_surface(w, h, top, bottom):
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        pygame.draw.line(surf, (*mix(top, bottom, y / max(1, h - 1)), 255),
                         (0, y), (w - 1, y))
    return surf


def rounded_surface(w, h, r, top, bottom, border=None, bw=1, square_top=False):
    surf = grad_surface(w, h, top, bottom)
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=r)
    if square_top:
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, min(r, 8)))
    surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    if border:
        pygame.draw.rect(surf, border, (0, 0, w, h), bw, border_radius=r)
        if square_top:
            pygame.draw.line(surf, border, (1, 0), (w - 2, 0))
    return surf


class Button:
    def __init__(self, app, rect, text, command, on=False, bold=False, size=13,
                 radius=9, led=False):
        self.app = app
        self.rect = pygame.Rect(rect)
        self.text = text
        self.command = command
        self.on = on
        self.bold = bold
        self.size = size
        self.radius = radius
        self.led = led
        self.hover = False
        self.pressed = False

    def state(self):
        if self.on:
            return ("on_press" if self.pressed else
                    "on_hover" if self.hover else "on")
        return ("press" if self.pressed else
                "hover" if self.hover else "normal")

    def _render_3d(self, w, h, state, r, led):
        pad_x, pad_top, pad_bot = 3, 2, 5
        sw, sh = w + pad_x * 2, h + pad_top + pad_bot
        surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        top, bot, border, _ = BTN_COLORS[state]
        pressed = state in ("press", "on_press")
        is_on = state.startswith("on")
        r = min(r, max(4, min(w, h) // 2))

        # Recessed socket shadow on chassis + soft 3D drop shadow
        pygame.draw.rect(surf, (8, 10, 14, 150),
                         (pad_x - 1, pad_top - 1, w + 2, h + 2),
                         border_radius=r + 1)
        if not pressed:
            pygame.draw.rect(surf, (0, 0, 0, 120),
                             (pad_x, pad_top + 3, w, h + 1),
                             border_radius=r)
            pygame.draw.rect(surf, (0, 0, 0, 55),
                             (pad_x - 1, pad_top + 4, w + 2, h + 1),
                             border_radius=r + 1)

        y_off = pad_top + (2 if pressed else 0)
        cap_h = h - (2 if pressed else 0)

        # Lower 3D keycap skirt / thickness lip
        if not pressed:
            skirt = mix(bot, "#000000", 0.45)
            pygame.draw.rect(surf, (*skirt, 255),
                             (pad_x, y_off + 2, w, cap_h),
                             border_radius=r)

        # Main rounded molded keycap body
        face_h = cap_h - (0 if pressed else 2)
        face = rounded_surface(w, face_h, r, top, bot, border, 1)

        # Top inner specular bevel & subtle bottom inner rim
        bevel = pygame.Surface((w, face_h), pygame.SRCALPHA)
        hi_alpha = 42 if pressed else (92 if is_on else 72)
        pygame.draw.rect(bevel, (255, 255, 255, hi_alpha),
                         (2, 1, w - 4, max(4, face_h // 2)),
                         border_radius=max(2, r - 2))
        mask = pygame.Surface((w, face_h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255),
                         (1, 1, w - 2, max(2, face_h // 3)),
                         border_radius=max(2, r - 1))
        # Use a clean 1-2px upper rim arc instead of a half-box tint
        bevel.fill((0, 0, 0, 0))
        pygame.draw.rect(bevel, (255, 255, 255, hi_alpha),
                         (2, 1, w - 4, face_h - 3), 1,
                         border_radius=max(2, r - 1))
        pygame.draw.line(bevel, (255, 255, 255, min(140, hi_alpha + 40)),
                         (max(4, r), 1), (w - max(5, r), 1))
        pygame.draw.line(bevel, (0, 0, 0, 65),
                         (max(4, r), face_h - 2), (w - max(5, r), face_h - 2))
        if is_on:
            pygame.draw.rect(bevel, (125, 230, 255, 55),
                             (1, 1, w - 2, face_h - 2), 1,
                             border_radius=max(2, r - 1))
        face.blit(bevel, (0, 0))
        surf.blit(face, (pad_x, y_off))

        # Hardware LED bar on arranger switches
        if led:
            lw = max(14, min(26, w - 22))
            lh = 4
            lx = pad_x + (w - lw) // 2
            ly = y_off + 6
            if is_on:
                pygame.draw.rect(surf, (70, 235, 255, 85),
                                 (lx - 2, ly - 2, lw + 4, lh + 4),
                                 border_radius=4)
                pygame.draw.rect(surf, (145, 248, 255, 255),
                                 (lx, ly, lw, lh), border_radius=2)
                pygame.draw.line(surf, (235, 255, 255, 230),
                                 (lx + 2, ly + 1), (lx + lw - 3, ly + 1))
            else:
                pygame.draw.rect(surf, (16, 20, 26, 255),
                                 (lx, ly, lw, lh), border_radius=2)
                pygame.draw.rect(surf, (62, 72, 86, 255),
                                 (lx, ly, lw, lh), 1, border_radius=2)
        return surf

    def draw(self, surf):
        state = self.state()
        key = ("button3d", self.rect.w, self.rect.h, state, self.radius, self.led)
        img = self.app.image_cache.get(key)
        if img is None:
            img = self._render_3d(self.rect.w, self.rect.h, state,
                                  self.radius, self.led)
            self.app.image_cache[key] = img
        surf.blit(img, (self.rect.x - 3, self.rect.y - 2))
        color = BTN_COLORS[state][3]
        pressed = state in ("press", "on_press")
        cx, cy = self.rect.center
        if self.led:
            cy += 3
        if pressed:
            cy += 1
        self.app.text(self.text, self.size, color, self.bold, center=(cx, cy))

    def set_on(self, value):
        self.on = bool(value)

    def set_text(self, text):
        self.text = text


class NumericField:
    """Holds one editable numeric setting and its display formatter."""

    def __init__(self, label, lo, hi, value, fmt=None):
        self.label = label
        self.lo, self.hi = lo, hi
        self.value = value
        self.fmt = fmt or (lambda v: str(int(round(v))))

    def set_value(self, value):
        value = int(round(value))
        self.value = max(self.lo, min(self.hi, value))


class Knob:
    """A rotary control driven by vertical dragging or the mouse wheel."""

    def __init__(self, app, center, label, lo, hi, value, command,
                 fmt=None):
        self.app = app
        self.cx, self.cy = center
        self.label = label
        self.lo, self.hi = lo, hi
        self.value = int(round(value))
        self.command = command
        self.fmt = fmt or (lambda v: str(int(v)))
        self.rect = pygame.Rect(self.cx - 30, self.cy - 20, 60, 58)
        self.hover = False
        self.dragging = False
        self.start_y = 0
        self.start_value = self.value

    def set_value(self, value, notify=False):
        value = max(self.lo, min(self.hi, int(round(value))))
        changed = value != self.value
        self.value = value
        if notify and changed:
            self.command(value)
        return changed

    def begin_drag(self, pos):
        self.dragging = True
        self.start_y = pos[1]
        self.start_value = self.value

    def drag_to(self, pos):
        span = self.hi - self.lo
        delta = (self.start_y - pos[1]) / 170.0 * span
        if pygame.key.get_mods() & pygame.KMOD_SHIFT:
            delta *= 0.25
        self.set_value(self.start_value + delta, notify=True)

    def nudge(self, direction):
        step = max(1, int(round((self.hi - self.lo) / 40.0)))
        self.set_value(self.value + direction * step, notify=True)

    def draw(self, sc):
        t = (self.value - self.lo) / float(self.hi - self.lo)
        active = self.hover or self.dragging
        cx, cy = self.cx, self.cy
        ticks = 13
        for i in range(ticks):
            f = i / float(ticks - 1)
            ang = math.radians(135.0 + 270.0 * f)
            inner = 20.0
            outer = 24.0 if f <= t + 0.001 else 22.0
            x1 = cx + math.cos(ang) * inner
            y1 = cy + math.sin(ang) * inner
            x2 = cx + math.cos(ang) * outer
            y2 = cy + math.sin(ang) * outer
            color = ("#7fe4ff" if f <= t + 0.001 else "#2b3a48")
            if active and f > t:
                color = "#3b4d5f"
            pygame.draw.line(sc, color, (x1, y1), (x2, y2), 2)

        # Drop shadow under rotary knob
        pygame.draw.circle(sc, "#080b0f", (cx + 1, cy + 4), 19)
        pygame.draw.circle(sc, "#0a0e14", (cx, cy), 19)
        pygame.draw.circle(sc, "#6a778c" if active else "#434d5d",
                           (cx, cy), 18, 1)
        pygame.draw.circle(sc, "#343d4b", (cx, cy), 17)
        pygame.draw.circle(sc, "#242b36", (cx, cy), 15)
        pygame.draw.circle(sc, "#1b212b", (cx, cy), 12)
        pygame.draw.arc(sc, "#6e7b90" if active else "#4f596b",
                        (cx - 16, cy - 16, 32, 32), math.radians(25),
                        math.radians(155), 1)
        pygame.draw.circle(sc, "#343d4b", (cx, cy), 10, 1)

        ang = math.radians(135.0 + 270.0 * t)
        x1 = cx + math.cos(ang) * 4
        y1 = cy + math.sin(ang) * 4
        x2 = cx + math.cos(ang) * 14
        y2 = cy + math.sin(ang) * 14
        pygame.draw.line(sc, "#8be9ff", (x1, y1), (x2, y2), 3)
        pygame.draw.circle(sc, "#dff9ff", (int(x2), int(y2)), 2)

        label_color = "#8fb8ca" if active else "#5f8fa5"
        value_color = "#8be9ff" if active else "#6fc9e6"
        self.app.text(self.label, 8, label_color, True, (cx, cy + 22),
                      center=True)
        self.app.text(self.fmt(self.value), 10, value_color, True,
                      (cx, cy + 34), center=True)


class App:
    def __init__(self):
        self.synth = None
        if BankSynth is not None:
            try:
                self.synth = BankSynth(0.6)
            except Exception as exc:
                print("Sound bank unavailable (%s); using synthesis." % exc)
        if self.synth is None:
            self.synth = SynthFallback(0.6)
        self.engine = Engine(self.synth)
        pygame.display.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((APP_W, APP_H))
        pygame.display.set_caption("Arranger Keyboard")
        if hasattr(pygame.key, "start_text_input"):
            try:
                pygame.key.start_text_input()
                self.text_input_active = True
            except Exception:
                self.text_input_active = False
        self.clock = pygame.time.Clock()
        self.image_cache = {}
        self.text_cache = {}
        self.font_cache = {}
        self.fontkit = UnicodeFonts()
        self.pressed = set()
        self.kb_keys = set()
        self.mouse_note = None
        self.active_button = None
        self.active_knob = None
        self.param_drag = None
        self.edit_param = None
        self.edit_buffer = ""
        self.edit_select_all = False
        self.list_overlay = None
        self.list_category = None
        self.list_hits = []
        self.list_scroll = 0
        self.list_rows = 0
        self.list_visible_rows = 0
        self.key_bindings = load_bindings()
        self.settings_open = False
        self.key_capture_action = None
        self.settings_hits = []
        self.settings_msg = ""
        self.plugin_manager_open = False
        self.plugin_search = ""
        self.plugin_search_focus = False
        self.plugin_scroll = 0
        self.plugin_hits = []
        self.plugin_category_key = None
        self.plugin_category_hits = []
        self.plugin_editor_open = False
        self.plugin_editor_key = None
        self.plugin_editor_label = ""
        self.plugin_editor_preview = False
        self.plugin_editor_params = []
        self.plugin_editor_rows = []
        self.plugin_editor_scroll = 0
        self.plugin_editor_drag = None
        self.pending_preview_key = None
        self.name_hits = {}
        self.running = True
        self.state = self.engine.state()
        self.view = {}
        self.last_ui = 0.0
        self.sustain = False
        self.sustained = set()
        self.harmony = False
        self.song_path = SONG_FILE
        self.sidebar_open = True
        self.key_w = KEY_W
        self.songs = self._read_songs()
        self.song_scroll = 0
        self.song_active_at = None
        self.song_msg = ""
        self.song_msg_until = 0
        self.dialog = None
        self.style_editor_open = False
        self.style_editor_data = None
        self.style_editor_section = "main_a"
        self.style_editor_load_mode = False
        self.style_editor = StyleEditor(self)
        self.import_style_rect = pygame.Rect(200, 70, 120, 24)
        self.song_sidebar = pygame.Rect(SIDEBAR_X, SIDEBAR_Y,
                                        SIDEBAR_W, SIDEBAR_H)
        self.song_panel_img = rounded_surface(
            SIDEBAR_W, SIDEBAR_H, 10, "#111b24", "#080d13", "#2b4150")
        # Harmony now sits in the LCD chord card, beside the ACMP pill.
        self.harmony_toggle = pygame.Rect(180, 123, 66, 15)
        self.voice_ui_rects = {
            1: pygame.Rect(486, 80, 20, 12),
            2: pygame.Rect(642, 80, 20, 12),
        }
        self.voice_vol_rects = {}
        self.voice_vol_drag = None
        self.notice_msg = ""
        self.notice_until = 0.0
        self.midi_notes = set()
        self.midi = MidiInput(self._midi_note_on, self._midi_note_off,
                              self._midi_sustain, self._midi_all_off,
                              self._midi_cc)
        self.recorder = PerformanceRecorder(self.synth)
        self.record_channels = {}
        self.record_rect = pygame.Rect(520, 266, 20, 20)

        self.bg = grad_surface(APP_W, APP_H, "#1a1e27", "#0c0e12")
        self.scrim = pygame.Surface((APP_W, APP_H), pygame.SRCALPHA)
        self.scrim.fill((0, 0, 0, 175))
        self.panel = rounded_surface(1208, 724, 14,
                                     COL_PANEL_TOP, COL_PANEL_BOT, COL_EDGE)
        pygame.draw.line(self.panel, "#3d434f", (16, 2), (1191, 2))
        self.lcd_img = self._lcd_surface()
        self._build_controls()
        self._build_keys()
        self._update_ui()

    # ------------------------------------------------------------------
    def _lcd_surface(self):
        w, h = 640, 246
        # Black hardware LCD module bezel
        surf = rounded_surface(w, h, 8, "#181c1e", "#090b0c", "#000000", 2)
        pygame.draw.rect(surf, "#2b3134", (1, 1, w - 2, h - 2), 1, border_radius=8)

        # Glowing yellow-green / light-green LED backlit LCD glass
        ix, iy, iw, ih = 7, 7, w - 14, h - 14
        glass = rounded_surface(iw, ih, 5, "#ccf032", "#a5db18", "#071204", 1)
        overlay = pygame.Surface((iw, ih), pygame.SRCALPHA)
        # Subtle LCD dot-matrix scanlines
        for y in range(2, ih - 2, 3):
            pygame.draw.line(overlay, (35, 72, 10, 24), (2, y), (iw - 3, y))
        for x in range(2, iw - 2, 4):
            pygame.draw.line(overlay, (35, 72, 10, 12), (x, 2), (x, ih - 3))
        # Soft inner bezel shadow around the recessed screen edges
        for s, a in ((1, 55), (2, 35), (3, 20), (4, 10)):
            pygame.draw.rect(overlay, (10, 28, 4, a),
                             (s, s, iw - s * 2, ih - s * 2), 1, border_radius=5)
        glass.blit(overlay, (0, 0))
        surf.blit(glass, (ix, iy))
        return surf

    def _build_controls(self):
        x0 = 700
        self.buttons = []
        self.param_fields = []
        self.param_hitboxes = {}
        # Global parameters (row inside LCD: x=320..668, y=118..190)
        global_specs = (
            ("tempo", "TEMPO", "BPM", pygame.Rect(320, 118, 110, 72)),
            ("volume", "VOLUME", "MASTER", pygame.Rect(438, 118, 110, 72)),
            ("transpose", "TRANSPOSE", "SEMITONES", pygame.Rect(556, 118, 112, 72)),
        )
        # Mixer part levels (row inside LCD: x=52..668, y=198..248)
        mixer_specs = (
            ("melody_vol", "MELODY", "", pygame.Rect(52, 198, 148, 50)),
            ("comp_vol", "COMP", "", pygame.Rect(208, 198, 148, 50)),
            ("pad_vol", "PAD", "", pygame.Rect(364, 198, 148, 50)),
            ("bass_vol", "BASS", "", pygame.Rect(520, 198, 148, 50)),
        )
        for key, label, sub, rect in global_specs + mixer_specs:
            self.param_fields.append((key, label, sub, rect))
            self.param_hitboxes[key] = rect

        prefix = "CHORD CONTROL :"
        prefix_x = 54
        prefix_w = self.text(prefix, 8, "#5f8fa5", True).get_width()
        single_x = prefix_x + prefix_w + 8
        mode_text = "MULTI / SINGLE FINGER"
        single_w = self.text(mode_text, 8, "#ffffff", True).get_width()
        self.mode_line = (prefix_x, single_x, mode_text)
        self.mode_hits = {
            "s": pygame.Rect(single_x - 4, 266, single_w + 8, 16),
        }
        self.btn_acmp = Button(self, (x0, 144, 88, 46), "ACMP",
                               self._acmp, on=True, bold=True, size=11,
                               radius=10, led=True)
        self.btn_sync = Button(self, (794, 144, 92, 46), "SYNC START",
                               self._sync, bold=True, size=11,
                               radius=10, led=True)
        self.btn_start = Button(self, (892, 144, 88, 46), "START",
                                self._start, bold=True, size=11,
                                radius=10, led=True)
        self.btn_intro = Button(self, (x0, 216, 52, 50), "INTRO",
                                self._intro, bold=True, size=9,
                                radius=10, led=True)
        self.btn_a = Button(self, (757, 216, 52, 50), "MAIN A",
                            lambda: self._main("A"), on=True,
                            bold=True, size=9, radius=10, led=True)
        self.btn_b = Button(self, (814, 216, 52, 50), "MAIN B",
                            lambda: self._main("B"), bold=True, size=9,
                            radius=10, led=True)
        self.btn_fill = Button(self, (871, 216, 52, 50), "FILL",
                               self._fill, bold=True, size=9,
                               radius=10, led=True)
        self.btn_ending = Button(self, (928, 216, 52, 50), "ENDING",
                                 self._ending, bold=True, size=9,
                                 radius=10, led=True)
        self.btn_panic = Button(self, (876, 276, 104, 24), "ALL NOTES OFF",
                                self._midi_all_off, bold=True, size=8, radius=8)
        self.btn_save_song = Button(self, (1014, 72, 196, 38),
                                    "SAVE CURRENT SONG",
                                    self._open_save_dialog,
                                    bold=True, size=11, radius=10)
        self.btn_settings = Button(self, (264, 22, 132, 26),
                                   "KEY SETTINGS",
                                   self._open_settings, bold=True, size=9,
                                   radius=9)
        self.btn_plugins = Button(self, (408, 22, 132, 26),
                                  "PLUGIN MANAGER",
                                  self._open_plugin_manager, bold=True, size=9,
                                  radius=9)
        self.btn_style_editor = Button(self, (548, 22, 132, 26),
                                       "STYLE EDITOR",
                                       self._open_style_editor, bold=True, size=9,
                                       radius=9)
        self.buttons += [self.btn_acmp, self.btn_sync, self.btn_start,
                         self.btn_intro, self.btn_a, self.btn_b,
                         self.btn_fill, self.btn_ending, self.btn_panic,
                         self.btn_save_song, self.btn_settings,
                         self.btn_plugins, self.btn_style_editor]

        self.knobs = [
            Knob(self, (740, 74), "REVERB", 0, 100, 20,
                 self._reverb, fmt=lambda v: "%d%%" % v),
            Knob(self, (842, 74), "CHORUS", 0, 100, 18,
                 self._chorus, fmt=lambda v: "%d%%" % v),
            Knob(self, (944, 74), "SUSTAIN", 0, 100, 0,
                 self._sustain, fmt=lambda v: "%d%%" % v),
        ]
        self.reverb_knob, self.chorus_knob = self.knobs[0], self.knobs[1]
        self.sustain_knob = self.knobs[2]
        self.synth.set_reverb(self.reverb_knob.value)
        self.synth.set_chorus(self.chorus_knob.value)
        self.synth.set_sustain(self.sustain_knob.value)

        self.tempo_ctl = NumericField("TEMPO", 50, 200, 110)
        self.volume_ctl = NumericField("VOLUME", 0, 200, 60,
                                       fmt=lambda v: "%d%%" % v)
        self.transpose_ctl = NumericField("TRANSPOSE", -12, 12, 0,
                                          fmt=lambda v: "%+d" % v)
        self.melody_vol_ctl = NumericField("MELODY", 0, 100, 100,
                                           fmt=lambda v: "%d%%" % v)
        self.comp_vol_ctl = NumericField("COMP", 0, 100, 100,
                                         fmt=lambda v: "%d%%" % v)
        self.pad_vol_ctl = NumericField("PAD", 0, 100, 100,
                                        fmt=lambda v: "%d%%" % v)
        self.bass_vol_ctl = NumericField("BASS", 0, 100, 100,
                                         fmt=lambda v: "%d%%" % v)

    # ------------------------------------------------------------------
    def key_surface(self, midi, black, on, w, h, label=None, split=False):
        key = (midi, on)
        surf = self.image_cache.get(key)
        if surf is not None:
            return surf
        if black:
            top, bot, border = (("#2d9fd1", "#0d5a84", "#0a4566") if on
                                else ("#3b3b3b", "#050505", "#101010"))
        else:
            top, bot, border = (("#a6e4ff", "#2fa8ee", "#1a7fb5") if on
                                else ("#fcfcfc", "#d8d8d8", "#8a8a8a"))
        surf = rounded_surface(w, h, 5, top, bot, border, 1, square_top=True)
        if black:
            pygame.draw.line(surf, "#707070", (2, 1), (w - 3, 1))
        if split:
            pygame.draw.rect(surf, COL_ORANGE, (2, 2, 3, h - 4))
        if label:
            color = "#ffb347" if split else ("#0b3a52" if on else "#8b93a0")
            self.text(label, 9, color, split, (w // 2, h - 14), center=True,
                      target=surf)
        self.image_cache[key] = surf
        return surf

    def _build_keys(self):
        white_count = sum(
            1 for m in range(KEY_LOW, KEY_HIGH) if m % 12 not in BLACK_PCS)
        self.ww = self.key_w / float(white_count)
        self.bw = 18
        self.bh = int(224 * 0.62)
        self.white_notes = []
        self.black_notes = []
        wi = 0
        for m in range(KEY_LOW, KEY_HIGH):
            if m % 12 in BLACK_PCS:
                self.black_notes.append((m, wi))
            else:
                self.white_notes.append((m, wi))
                wi += 1
        self.key_iw = int(round(self.ww)) - 1
        self.split_slot = sum(
            1 for m in range(KEY_LOW, SPLIT) if m % 12 not in BLACK_PCS)
        self.key_surfs = {}
        for m, slot in self.white_notes:
            label = None
            split = (m == SPLIT)
            if m == KEY_LOW or m % 12 == 0:
                label = note_label(m)
            self.key_surfs[m] = (
                self.key_surface(m, False, False, self.key_iw, 224, label, split),
                self.key_surface(m, False, True, self.key_iw, 224, label, split))
        for m, _ in self.black_notes:
            self.key_surfs[m] = (
                self.key_surface(m, True, False, self.bw, self.bh),
                self.key_surface(m, True, True, self.bw, self.bh))

    def hit_key(self, pos):
        px, py = pos
        x, y = KEY_X, KEY_Y
        if not (x <= px < x + self.key_w and y <= py < y + 224):
            return None
        if py < y + self.bh:
            for m, wi in self.black_notes:
                left = x + wi * self.ww - self.bw / 2.0
                if left <= px <= left + self.bw:
                    return m
        slot = int((px - x) / self.ww)
        if 0 <= slot < len(self.white_notes):
            for m, s in self.white_notes:
                if s == slot:
                    return m
        return None

    # ------------------------------------------------------------------
    def text(self, s, size, color, bold=False, pos=None, center=False,
             right=False, target=None, mono=False):
        key = (s, size, color, bold, mono)
        surf = self.text_cache.get(key)
        if surf is None:
            surf = self.fontkit.render(s, size, color, bold, mono)
            self.text_cache[key] = surf
        if target is None:
            target = self.screen
        if pos is None and center not in (False, None, True):
            pos, center = center, True
        if pos is not None:
            r = surf.get_rect()
            if center:
                r.center = pos
            elif right:
                r.midright = pos
            else:
                r.topleft = pos
            target.blit(surf, r)
        return surf

    # ------------------------------------------------------------------
    def _read_songs(self):
        try:
            raw = json.loads(self.song_path.read_text(encoding="utf-8"))
            songs = raw.get("songs", []) if isinstance(raw, dict) else raw
            if isinstance(songs, list):
                return [s for s in songs if isinstance(s, dict)]
        except FileNotFoundError:
            pass
        except Exception as exc:
            print("Song library unavailable (%s)" % exc)
        return []

    def _write_songs(self, songs):
        self.song_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.song_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "songs": songs},
                                  indent=2, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, self.song_path)

    @staticmethod
    def _song_key(song):
        return song.get("id") or song.get("saved_at") or song.get("name")

    def _song_snapshot(self):
        s = self.engine.state()
        now = time.time()
        return {
            "version": 1,
            "id": uuid.uuid4().hex,
            "name": "",
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S",
                                      time.localtime(now)),
            "style_name": s["style_name"],
            "style_index": s["style"],
            "voice": s["voice"],
            "tempo": s["tempo"],
            "transpose": s["transpose"],
            "mode": s["mode"],
            "chord": list(s["chord"]) if s["chord"] else None,
            "sustain": self.sustain,
            "harmony": s["harmony"],
            "reverb": self.reverb_knob.value,
            "chorus": self.chorus_knob.value,
            "sustain_level": self.sustain_knob.value,
            "volume": self.volume_ctl.value,
            "melody_vol": self.melody_vol_ctl.value,
            "comp_vol": self.comp_vol_ctl.value,
            "pad_vol": self.pad_vol_ctl.value,
            "bass_vol": self.bass_vol_ctl.value,
            "balance": s["balance"],
            "acmp": s["acmp"],
            "sync": s["sync"],
            "main": s["main"],
        }

    def _song_notice(self, text):
        self.song_msg = text
        self.song_msg_until = pygame.time.get_ticks() + 2500

    def _name_used(self, name, ignore=None):
        lower = name.casefold()
        for i, song in enumerate(self.songs):
            if i == ignore:
                continue
            if (song.get("name") or "").strip().casefold() == lower:
                return True
        return False

    def _open_save_dialog(self):
        self._commit_edit()
        self._close_list()
        self.dialog = {"kind": "save", "index": None, "text": "",
                       "select_all": False, "error": ""}

    def _open_rename_dialog(self, index):
        if not 0 <= index < len(self.songs):
            return
        song = self.songs[index]
        name = song.get("name") or song.get("style_name") or "Song"
        self.dialog = {"kind": "rename", "index": index, "text": name,
                       "select_all": True, "error": ""}

    def _open_delete_dialog(self, index):
        if not 0 <= index < len(self.songs):
            return
        self.dialog = {"kind": "delete", "index": index, "text": "",
                       "select_all": False, "error": ""}

    def _close_dialog(self):
        self.dialog = None

    def _confirm_dialog(self):
        d = self.dialog
        if d is None:
            return
        kind = d["kind"]
        index = d.get("index")
        if kind == "style_rename":
            name = d.get("text","").strip()
            if not name:
                d["error"] = "ENTER A NAME"
                return
            if self.style_editor_data is not None:
                self.style_editor.rename(name)
                self._update_ui()
            self._close_dialog()
            return
        if kind == "delete":
            if not 0 <= index < len(self.songs):
                self._close_dialog()
                return
            song = self.songs[index]
            songs = self.songs[:index] + self.songs[index + 1:]
            try:
                self._write_songs(songs)
            except Exception as exc:
                print("Could not delete song (%s)" % exc)
                d["error"] = "COULD NOT SAVE THE LIBRARY"
                return
            self.songs = songs
            self.song_scroll = min(
                self.song_scroll, max(0, len(songs) - SONG_ROWS))
            if self.song_active_at == self._song_key(song):
                self.song_active_at = None
            self._close_dialog()
            self._song_notice("DELETED")
            return

        name = d["text"].strip()
        if not name:
            d["error"] = "ENTER A NAME BEFORE SAVING"
            d["select_all"] = False
            return
        if self._name_used(name, None if kind == "save" else index):
            d["error"] = "THAT NAME IS ALREADY USED"
            d["select_all"] = True
            return
        if kind == "save":
            song = self._song_snapshot()
            song["name"] = name
            songs = [song] + self.songs
            try:
                self._write_songs(songs)
            except Exception as exc:
                print("Could not save song (%s)" % exc)
                d["error"] = "COULD NOT SAVE THE LIBRARY"
                return
            self.songs = songs
            self.song_scroll = 0
            self.song_active_at = self._song_key(song)
            self._close_dialog()
            self._song_notice("SAVED")
        else:
            if not 0 <= index < len(self.songs):
                self._close_dialog()
                return
            songs = [dict(song) for song in self.songs]
            songs[index]["name"] = name
            try:
                self._write_songs(songs)
            except Exception as exc:
                print("Could not rename song (%s)" % exc)
                d["error"] = "COULD NOT SAVE THE LIBRARY"
                return
            self.songs = songs
            self._close_dialog()
            self._song_notice("RENAMED")

    def _append_typed_text(self, text, limit=40, numeric=False,
                           allow_sign=False):
        """Insert text from SDL/IME input events into the active text field."""
        if not text:
            return False
        if numeric:
            cleaned = "".join(
                ch for ch in text
                if ch.isdigit() or (allow_sign and ch in "+-")
            )
        else:
            cleaned = "".join(ch for ch in text if ch.isprintable())
        if not cleaned:
            return False
        return cleaned[:limit]

    def _handle_text_input(self, text):
        if self.dialog is not None:
            d = self.dialog
            if d["kind"] in ("save", "rename", "style_rename"):
                cleaned = self._append_typed_text(text)
                if cleaned:
                    if d.get("select_all"):
                        d["text"] = ""
                        d["select_all"] = False
                    room = 40 - len(d["text"])
                    if room > 0:
                        d["text"] += cleaned[:room]
                        d["error"] = ""
            return
        if self.edit_param is not None:
            cleaned = self._append_typed_text(
                text, numeric=True,
                allow_sign=self.edit_param == "transpose")
            if cleaned:
                if self.edit_select_all:
                    self.edit_buffer = ""
                    self.edit_select_all = False
                room = 4 - len(self.edit_buffer)
                if room > 0:
                    self.edit_buffer += cleaned[:room]
            return
        if (self.style_editor_open and self.style_editor.popup_search_focus
                and self.style_editor.popup is not None):
            self.style_editor._append_popup_text(text)
            return
        if self.plugin_manager_open and self.plugin_search_focus:
            cleaned = self._append_typed_text(text)
            if cleaned:
                self.plugin_search += cleaned
                self.plugin_scroll = 0
                self._refresh_plugin_hits()

    def _dialog_key(self, e):
        d = self.dialog
        if d is None:
            return
        if e.key == pygame.K_ESCAPE:
            self._close_dialog()
            return
        if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._confirm_dialog()
            return
        if d["kind"] == "delete":
            return
        if e.key == pygame.K_BACKSPACE:
            if d["select_all"]:
                d["text"] = ""
                d["select_all"] = False
            else:
                d["text"] = d["text"][:-1]
            d["error"] = ""
            return
        if e.key == pygame.K_DELETE:
            d["text"] = ""
            d["select_all"] = False
            d["error"] = ""
            return
        ch = e.unicode
        if not ch or not ch.isprintable() or self.text_input_active:
            return
        if d["select_all"]:
            d["text"] = ""
            d["select_all"] = False
        if len(d["text"]) < 40:
            d["text"] += ch
        d["error"] = ""

    def _dialog_rects(self):
        d = self.dialog
        if d is None:
            return None
        # Center the button pair horizontally in the dialog.
        if d["kind"] == "delete":
            box = pygame.Rect((APP_W - 440) // 2, (APP_H - 206) // 2,
                              440, 206)
            cancel_x = box.centerx - 138
            return {
                "box": box,
                "input": None,
                "cancel": pygame.Rect(cancel_x, box.y + 142, 110, 36),
                "confirm": pygame.Rect(cancel_x + 126, box.y + 142,
                                       150, 36),
            }
        box = pygame.Rect((APP_W - 460) // 2, (APP_H - 232) // 2,
                          460, 232)
        cancel_x = box.centerx - 138
        return {
            "box": box,
            "input": pygame.Rect(box.x + 28, box.y + 83,
                                 box.w - 76, 40),
            "cancel": pygame.Rect(cancel_x, box.y + 173, 110, 36),
            "confirm": pygame.Rect(cancel_x + 126, box.y + 173, 150, 36),
        }

    def _dialog_mouse_down(self, pos):
        d = self.dialog
        if d is None:
            return
        r = self._dialog_rects()
        if r["cancel"].collidepoint(pos):
            self._close_dialog()
            return
        if r["confirm"].collidepoint(pos):
            self._confirm_dialog()
            return
        if r["input"] is not None and r["input"].collidepoint(pos):
            d["select_all"] = False

    def _draw_modal_button(self, sc, rect, label, kind="normal",
                           enabled=True):
        mouse = pygame.mouse.get_pos()
        hover = enabled and rect.collidepoint(mouse)
        if not enabled:
            top, bot, border, ink = ("#202630", "#1a1f27",
                                     "#343c47", "#56606e")
        elif kind == "primary":
            top, bot, border, ink = (("#1c7093", "#12506f", "#3fb6ff",
                                      "#ffffff") if hover else
                                     ("#17617f", "#10465f", "#3fb6ff",
                                      "#ffffff"))
        elif kind == "danger":
            top, bot, border, ink = (("#8b2f2f", "#5c1b1b", "#ff7b72",
                                      "#ffffff") if hover else
                                     ("#6f2424", "#451515", "#b84a44",
                                      "#ffe7e5"))
        else:
            top, bot, border, ink = (("#454c5a", "#373d49", "#5b6474",
                                      "#ffffff") if hover else
                                     ("#3a404c", "#2f343e", "#4a5160",
                                      "#e7ecf3"))
        img = rounded_surface(rect.w, rect.h, 7, top, bot, border)
        sc.blit(img, rect.topleft)
        self.text(label, 11, ink, True, rect.center, center=True)

    def _draw_dialog(self, sc):
        d = self.dialog
        if d is None:
            return
        sc.blit(self.scrim, (0, 0))
        r = self._dialog_rects()
        box = r["box"]
        key = ("dialog", box.w, box.h)
        img = self.image_cache.get(key)
        if img is None:
            img = rounded_surface(box.w, box.h, 12,
                                  "#1a2631", "#0c1218", "#3c5566")
            self.image_cache[key] = img
        sc.blit(img, box.topleft)

        kind = d["kind"]
        title = {"save": "SAVE SONG", "rename": "RENAME SONG",
                 "delete": "DELETE SONG", "style_rename": "RENAME STYLE"}[kind]
        self.text(title, 16, "#dff9ff", True, (box.x + 28, box.y + 18))
        if kind == "save":
            self.text("Give this setup a name before saving.",
                      9, "#8b95a6", False, (box.x + 28, box.y + 44))
        elif kind == "rename":
            self.text("Choose a new name for this setup.",
                      9, "#8b95a6", False, (box.x + 28, box.y + 44))
        elif kind == "style_rename":
            self.text("Choose a new name for this style.",
                      9, "#8b95a6", False, (box.x + 28, box.y + 44))

        if kind in ("save", "rename", "style_rename"):
            label = "STYLE NAME" if kind == "style_rename" else "SONG NAME"
            self.text(label, 8, "#5f8fa5", True,
                      (box.x + 28, box.y + 69))
            field = r["input"]
            error = bool(d.get("error",""))
            fill = "#071820"
            edge = "#ff7b72" if error else "#3fb6ff"
            pygame.draw.rect(sc, fill, field, border_radius=5)
            pygame.draw.rect(sc, edge, field, 1, border_radius=5)
            text = d["text"]
            if text:
                surf = self.text(text, 14, "#dff9ff", False,
                                 (field.x + 12, field.y + 11))
                cx = field.x + 12 + surf.get_width() + 2
            else:
                self.text("Type a song name", 14, "#4f7385", False,
                          (field.x + 12, field.y + 11))
                cx = field.x + 14
            if (pygame.time.get_ticks() // 450) % 2 == 0:
                pygame.draw.line(sc, "#8be9ff",
                                 (cx, field.y + 10),
                                 (cx, field.y + 30), 2)
            confirm = r["confirm"]
            enabled = bool(d["text"].strip())
            self._draw_modal_button(sc, r["cancel"], "CANCEL")
            self._draw_modal_button(
                sc, confirm, "SAVE" if kind == "save" else "RENAME",
                "primary", enabled)
        else:
            index = d.get("index")
            name = "this song"
            if 0 <= index < len(self.songs):
                name = self.songs[index].get("name") or "this song"
            shown = self._clip_text(name, 14, box.w - 56, True)
            self.text(shown, 14, "#ffffff", True,
                      (box.x + 28, box.y + 58))
            self.text("This song will be removed permanently.",
                      9, "#9aa4b3", False, (box.x + 28, box.y + 86))
            self._draw_modal_button(sc, r["cancel"], "CANCEL")
            self._draw_modal_button(sc, r["confirm"], "DELETE",
                                    "danger", True)

        if d["error"]:
            self.text(d["error"], 9, "#ff7b72", True,
                      (box.x + 28, box.y + 129))

    def _load_song(self, song):
        self._commit_edit()
        self._close_list()
        self._midi_all_off()
        self.engine.restore(song)
        self.sustain = bool(song.get("sustain", False))
        self.harmony = bool(song.get("harmony", False))
        try:
            volume = max(0, min(200, int(song.get("volume", 60))))
        except (TypeError, ValueError):
            volume = 60
        self.volume_ctl.set_value(volume)
        self._volume(volume)
        for key, default in (("melody_vol", 100), ("comp_vol", 100),
                             ("pad_vol", 100), ("bass_vol", 100)):
            try:
                val = max(0, min(100, int(song.get(key, default))))
            except (TypeError, ValueError):
                val = default
            self._set_param_value(key, val)
        try:
            self.reverb_knob.set_value(int(song.get("reverb", 20)),
                                       notify=True)
            self.chorus_knob.set_value(int(song.get("chorus", 18)),
                                       notify=True)
            self.sustain_knob.set_value(int(song.get("sustain_level", 0)),
                                        notify=True)
        except (TypeError, ValueError):
            pass
        self.song_active_at = self._song_key(song)
        self._song_notice("LOADED")
        self._update_ui()

    def _sidebar_toggle_rect(self):
        if self.sidebar_open:
            return pygame.Rect(SIDEBAR_X + SIDEBAR_W - 66,
                               SIDEBAR_Y + 12, 52, 22)
        return pygame.Rect(APP_W - 126, 22, 104, 26)

    def _toggle_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self.key_w = KEY_W if self.sidebar_open else KEY_W_HIDDEN
        self.image_cache.clear()
        self._build_keys()

    def _draw_sidebar_toggle(self, sc):
        rect = self._sidebar_toggle_rect()
        label = "HIDE" if self.sidebar_open else "SHOW SONGS"
        hover = rect.collidepoint(pygame.mouse.get_pos())
        r = 8
        key = ("sidebar_toggle", rect.w, rect.h, hover)
        img = self.image_cache.get(key)
        if img is None:
            img = pygame.Surface((rect.w + 4, rect.h + 5), pygame.SRCALPHA)
            pygame.draw.rect(img, (0, 0, 0, 120),
                             (2, 3, rect.w, rect.h), border_radius=r)
            top = "#1f5a75" if hover else "#154055"
            bot = "#103244" if hover else "#0b2432"
            border = "#48c2ff" if hover else "#286580"
            cap = rounded_surface(rect.w, rect.h, r, top, bot, border, 1)
            pygame.draw.line(cap, (140, 225, 255, 110),
                             (r, 1), (rect.w - r - 1, 1))
            img.blit(cap, (2, 0))
            self.image_cache[key] = img
        sc.blit(img, (rect.x - 2, rect.y))
        ink = "#eefaff" if hover else "#a7d3e6"
        self.text(label, 8, ink, True, rect.center, center=True)

    def _song_rows(self):
        rows = []
        start = self.song_scroll
        songs = self.songs[start:start + SONG_ROWS]
        for i, song in enumerate(songs):
            y = 154 + i * (SONG_ROW_H + SONG_ROW_GAP)
            rows.append((pygame.Rect(1014, y, 196, SONG_ROW_H),
                         song, start + i))
        return rows

    @staticmethod
    def _song_icon_rects(row):
        rename = pygame.Rect(row.right - 44, row.y + 12, 18, 16)
        delete = pygame.Rect(row.right - 22, row.y + 12, 18, 16)
        return rename, delete

    def _clip_text(self, text, size, maxw, bold=False):
        if not text:
            return ""
        if self.text(text, size, "#ffffff", bold).get_width() <= maxw:
            return text
        out = text
        while out and self.text(out + "...", size, "#ffffff",
                                bold).get_width() > maxw:
            out = out[:-1]
        return out.rstrip() + "..."

    def _draw_song_icon(self, sc, rect, kind, color):
        cx, cy = rect.center
        if kind == "rename":
            pygame.draw.line(sc, color, (cx - 4, cy + 4),
                             (cx + 4, cy - 4), 2)
            pygame.draw.line(sc, color, (cx - 5, cy + 5),
                             (cx - 3, cy + 5), 2)
            pygame.draw.line(sc, color, (cx + 4, cy - 4),
                             (cx + 5, cy - 3), 2)
        else:
            pygame.draw.line(sc, color, (cx - 5, cy - 5),
                             (cx + 5, cy - 5), 2)
            pygame.draw.line(sc, color, (cx - 2, cy - 7),
                             (cx + 2, cy - 7), 2)
            pygame.draw.rect(sc, color, (cx - 4, cy - 3, 8, 9), 1,
                             border_radius=1)
            pygame.draw.line(sc, color, (cx - 1, cy),
                             (cx - 1, cy + 4), 1)
            pygame.draw.line(sc, color, (cx + 1, cy),
                             (cx + 1, cy + 4), 1)

    def _draw_song_sidebar(self, sc):
        if not self.sidebar_open:
            return
        x, y = SIDEBAR_X, SIDEBAR_Y
        pygame.draw.rect(sc, "#05080b", (x - 4, y + 4,
                                         SIDEBAR_W, SIDEBAR_H),
                         border_radius=12)
        sc.blit(self.song_panel_img, (x, y))
        pygame.draw.line(sc, "#3fb6ff", (x + 1, y + 12),
                         (x + 1, y + SIDEBAR_H - 12), 1)
        self.text("SONG LIBRARY", 13, "#dff9ff", True, (x + 14, y + 16))
        self.text("SAVE \u00b7 LOAD \u00b7 RENAME \u00b7 DELETE", 8,
                  "#5f8fa5", True, (x + 14, y + 36))
        self.text("SAVED SONGS", 8, "#7f8a9d", True, (1014, 134))
        self.text(str(len(self.songs)), 8, "#6fc9e6", True,
                  (1210, 134), right=True)
        pygame.draw.line(sc, "#173646", (1014, 122), (1210, 122), 1)

        mouse = pygame.mouse.get_pos()
        rows = self._song_rows()
        for rect, song, index in rows:
            active = self._song_key(song) == self.song_active_at
            hover = rect.collidepoint(mouse)
            rename, delete = self._song_icon_rects(rect)
            if active:
                fill, border = "#0c2d3b", "#3fb6ff"
            elif hover:
                fill, border = "#123442", "#2a647d"
            else:
                fill, border = "#0a202b", "#173646"
            pygame.draw.rect(sc, fill, rect, border_radius=5)
            pygame.draw.rect(sc, border, rect, 1, border_radius=5)
            if active:
                pygame.draw.rect(sc, "#3fb6ff",
                                 (rect.x + 1, rect.y + 7, 3,
                                  rect.h - 14), border_radius=1)
            name = (song.get("name") or song.get("style_name") or
                    "Untitled song")
            shown = self._clip_text(name, 10, rect.w - 62, True)
            color = "#dff9ff" if active else "#b9e6ff"
            self.text(shown, 10, color, True, (rect.x + 10, rect.y + 7))
            style = song.get("style_name") or "Unknown style"
            stamp = str(song.get("saved_at", ""))[11:16]
            sub = style + ("  \u00b7  " + stamp if stamp else "")
            self.text(self._clip_text(sub, 8, rect.w - 62), 8,
                      "#5f8fa5", True, (rect.x + 10, rect.y + 24))

            for box, kind in ((rename, "rename"), (delete, "delete")):
                icon_hover = box.collidepoint(mouse)
                if icon_hover:
                    pygame.draw.rect(sc, "#123442", box,
                                     border_radius=4)
                    pygame.draw.rect(sc, "#2a647d", box, 1,
                                     border_radius=4)
                ink = ("#ff9e96" if kind == "delete" and icon_hover
                       else "#dff9ff" if icon_hover else "#5f8fa5")
                self._draw_song_icon(sc, box, kind, ink)

        if not rows:
            self.text("NO SAVED SONGS", 10, "#4f7385", True,
                      (1112, 390), center=True)
            self.text("CLICK SAVE CURRENT SONG", 8, "#35576a", True,
                      (1112, 412), center=True)

        if len(self.songs) > SONG_ROWS:
            track = pygame.Rect(1216, 154, 3, 528)
            pygame.draw.rect(sc, "#12303d", track, border_radius=2)
            frac = SONG_ROWS / float(len(self.songs))
            thumb_h = max(16, int(track.h * frac))
            span = max(1, len(self.songs) - SONG_ROWS)
            top = track.y + int((track.h - thumb_h) *
                                (self.song_scroll / float(span)))
            pygame.draw.rect(sc, "#2a647d",
                             (track.x, top, track.w, thumb_h),
                             border_radius=2)

        now = pygame.time.get_ticks()
        if self.song_msg and now < self.song_msg_until:
            msg = self.song_msg
            color = "#45e07d" if "FAILED" not in msg else "#ff7b72"
        else:
            msg = "CLICK A SONG TO LOAD"
            color = "#35576a"
        self.text(msg, 8, color, True, (1112, 702), center=True)
        hint = ("SCROLL FOR MORE" if len(self.songs) > SONG_ROWS
                else "RENAME OR DELETE WITH THE ICONS")
        self.text(hint, 7, "#2f4c5c", True, (1112, 720), center=True)

    # ------------------------------------------------------------------
    def _update_ui(self):
        s = self.engine.state()
        self.state = s
        status = "ACMP ON" if s["acmp"] else "ACMP OFF"
        if s["waiting"]:
            section = "SYNC START"
            hint = "SYNC START \u2014 PLAY A CHORD"
        elif s["running"]:
            section = ("INTRO" if s["sec"] == "I" else
                       "ENDING" if s["sec"] == "E" else "MAIN " + s["sec"])
            if s["pend"] in ("A", "B"):
                hint = "FILL \u2192 MAIN " + s["pend"]
            elif s["pend"] == "E":
                hint = "ENDING"
            elif s["pend"] == "I":
                hint = "INTRO"
            else:
                hint = ""
        else:
            section = "MAIN " + s["main"]
            hint = ""
        self.view = {
            "style": s["style_name"], "status": status, "chord": s["chord_label"],
            "hint": hint, "tempo": self.tempo_ctl.fmt(s["tempo"]),
            "volume": self.volume_ctl.fmt(self.volume_ctl.value),
            "transpose": self.transpose_ctl.fmt(s["transpose"]),
            "melody_vol": self.melody_vol_ctl.fmt(self.melody_vol_ctl.value),
            "comp_vol": self.comp_vol_ctl.fmt(self.comp_vol_ctl.value),
            "pad_vol": self.pad_vol_ctl.fmt(self.pad_vol_ctl.value),
            "bass_vol": self.bass_vol_ctl.fmt(self.bass_vol_ctl.value),
            "section": section,
            "voice": s.get("voice_label", self.engine.voice_label(s["voice"])),
            "voice2": s.get("voice2_label",
                            self.engine.voice_label(s["voice2"])),
            "melody2_vol": "%d%%" % int(round(s["melody2_volume"] * 100)),
        }
        self.name_hits = {
            "style": pygame.Rect(52, 66, 294, 44),
            "voice1": pygame.Rect(358, 66, 150, 44),
            "voice2": pygame.Rect(514, 66, 150, 44),
        }
        self.btn_acmp.set_on(s["acmp"])
        self.btn_sync.set_on(s["sync"])
        c = s["pend"] or (s["main"] if s["sec"] == "I" else s["sec"])
        self.btn_a.set_on(c == "A")
        self.btn_b.set_on(c == "B")
        self.btn_intro.set_on(s["sec"] == "I" or s["pend"] == "I")
        self.btn_ending.set_on(c == "E")
        self.btn_fill.set_on(s["pend"] in ("A", "B") and s["running"])
        self.btn_start.set_on(s["running"])
        if s["waiting"]:
            self.btn_start.set_text("SYNC...")
        elif s["running"]:
            self.btn_start.set_text("STOP")
        else:
            self.btn_start.set_text("START")
        self.tempo_ctl.set_value(s["tempo"])
        self.transpose_ctl.set_value(s["transpose"])

    # ------------------------------------------------------------------
    def _style(self, idx):
        self.engine.select_style(idx)
        self._update_ui()

    def _import_style_file(self, path=None):
        """Import a Yamaha SFF style and make it the active style."""
        if not path:
            path = open_style_file()
        if not path:
            return False
        if not supported_file(path):
            self._notify("Unsupported file: %s" % os.path.basename(path), 4.0)
            return False
        try:
            style, info = convert_sty(path)
        except Exception as exc:
            self._notify("Could not import style: %s" % exc, 5.0)
            return False

        styles = load_user_styles()
        base = style.get("name") or "Imported Style"
        name = base
        taken = {s.get("name") for s in styles} | {
            s["name"] for s in STYLES}
        number = 2
        while name in taken:
            name = "%s (%d)" % (base, number)
            number += 1
        style["name"] = name
        styles.append(style)
        if not save_user_styles(styles):
            self._notify("Could not save the style library.", 4.0)
            return False

        self.engine.select_style_dict(style)
        self.engine.set_tempo(style.get("bpm", 120))
        self._close_list()
        self._update_ui()
        self._notify("Imported %s" % name, 4.0)
        return True

    def _voice(self, voice, slot=1):
        self.engine.set_voice(voice, slot=slot)
        self._update_ui()

    @staticmethod
    def _list_layout(kind):
        if kind == "style":
            return (pygame.Rect(48, 68, 624, 216), 60, 110,
                    3, 180, 70, 8, 12, 2)
        # Voice overlays fit a third row (categories list 20+ instruments).
        return (pygame.Rect(48, 68, 624, 300), 60, 110,
                3, 180, 70, 8, 12, 3)

    def _list_items(self):
        if self.list_overlay == "style":
            items = []
            # Built-in styles
            for i, style in enumerate(STYLES):
                items.append((('builtin', i), style["name"]))
            # User styles
            try:
                user_styles = load_user_styles()
                for i, style in enumerate(user_styles):
                    name = style.get("name", f"User {i+1}")
                    items.append((('user', i), name))
            except Exception:
                pass
            return items
        if self.list_category is not None:
            items = []
            for label, voices in self.engine.voice_groups():
                if label == self.list_category:
                    items.extend((voice, name) for voice, name in voices)
            return items
        return [(("category", key), label)
                for key, label in self.engine.voice_category_items()]

    def _refresh_list_hits(self):
        self.list_hits = []
        items = self._list_items()
        _, _, _, cols, _, _, _, _, visible_rows = self._list_layout(
            self.list_overlay)
        self.list_rows = max(1, int(math.ceil(len(items) / float(cols))))
        self.list_visible_rows = visible_rows
        self.list_scroll = max(0, min(self.list_scroll,
                                      self.list_rows - visible_rows))
        box, left, top, cols, cw, ch, gx, gy, _ = self._list_layout(
            self.list_overlay)
        first = self.list_scroll * cols
        last = min(len(items), first + visible_rows * cols)
        for i in range(first, last):
            row, col = divmod(i, cols)
            visible_row = row - self.list_scroll
            rect = pygame.Rect(left + col * (cw + gx),
                               top + visible_row * (ch + gy), cw, ch)
            value, label = items[i]
            self.list_hits.append((rect, value, label))

    def _open_list(self, kind):
        self._close_list()
        self.list_overlay = kind
        self.list_category = None
        self.list_scroll = 0
        if str(kind).startswith("voice"):
            self.engine.refresh_voices()
        self._refresh_list_hits()

    def _close_list(self):
        self.list_overlay = None
        self.list_category = None
        self.list_hits = []
        self.list_scroll = 0

    def _choose_list(self, value):
        if value is None:
            return
        if isinstance(value, tuple) and value and value[0] == "category":
            self.list_category = category_label(value[1])
            self.list_scroll = 0
            self._refresh_list_hits()
            return
        kind = self.list_overlay
        self._close_list()
        if kind == "style":
            # value may be tuple ('builtin'/'user', idx) or legacy int
            kind_val = None
            idx = None
            if isinstance(value, tuple) and len(value) == 2:
                kind_val, idx = value
            elif isinstance(value, int):
                kind_val, idx = 'builtin', value
            else:
                kind_val, idx = 'builtin', 0
            if getattr(self, "style_editor_load_mode", False):
                self.style_editor_load_mode = False
                origin = None
                if kind_val == 'builtin':
                    style = STYLES[idx] if 0 <= idx < len(STYLES) else STYLES[0]
                else:
                    try:
                        user_styles = load_user_styles()
                        style = user_styles[idx] if 0 <= idx < len(user_styles) else STYLES[0]
                        if 0 <= idx < len(user_styles):
                            origin = ("user", idx)
                    except Exception:
                        style = STYLES[0]
                self.style_editor.open(style, origin)
            else:
                if kind_val == 'builtin':
                    self._style(idx)
                else:
                    try:
                        user_styles = load_user_styles()
                        style = user_styles[idx] if 0 <= idx < len(user_styles) else None
                        if style:
                            # Convert normalized user style to engine style if needed
                            # Assume user style is already in engine format
                            self.engine.select_style_dict(style)
                            self._update_ui()
                            return
                    except Exception:
                        pass
                    # fallback to built-in
                    self._style(0)
        else:
            slot = 2 if kind == "voice2" else 1
            self._voice(value, slot=slot)

    @staticmethod
    def _plugin_box():
        return pygame.Rect(48, 62, 888, 620)

    @staticmethod
    def _plugin_search_rect():
        return pygame.Rect(64, 106, 620, 38)

    @staticmethod
    def _plugin_close_rect():
        return pygame.Rect(824, 76, 96, 26)

    def _open_settings(self):
        self._close_list()
        self.plugin_manager_open = False
        self.plugin_editor_open = False
        self.settings_open = True
        self.key_capture_action = None
        self.settings_msg = ""
        self._update_ui()

    def _close_settings(self):
        self.settings_open = False
        self.key_capture_action = None
        self._update_ui()

    @staticmethod
    def _settings_box():
        return pygame.Rect(180, 68, 880, 624)

    @staticmethod
    def _settings_close_rect():
        return pygame.Rect(1000, 82, 40, 28)

    @staticmethod
    def _settings_reset_rect():
        return pygame.Rect(868, 640, 164, 32)

    def _settings_mouse_down(self, pos):
        if self._settings_close_rect().collidepoint(pos):
            self._close_settings()
            return
        if self._settings_reset_rect().collidepoint(pos):
            self.key_bindings = {"start": "space"}
            save_bindings(self.key_bindings)
            self.key_capture_action = None
            self.settings_msg = "Defaults restored."
            return
        for rect, action in self.settings_hits:
            if rect.collidepoint(pos):
                self.key_capture_action = action
                label = dict(BINDABLE)[action]
                self.settings_msg = "Press a key for %s (Esc cancels)." % label
                return

    def _settings_key(self, event):
        if self.key_capture_action:
            if event.key == pygame.K_ESCAPE:
                self.key_capture_action = None
                self.settings_msg = "Capture cancelled."
                return
            name = pygame.key.name(event.key)
            for action, key in list(self.key_bindings.items()):
                if key == name:
                    self.key_bindings[action] = None
            self.key_bindings[self.key_capture_action] = name
            save_bindings(self.key_bindings)
            label = dict(BINDABLE)[self.key_capture_action]
            self.settings_msg = "%s = %s" % (label, name.upper())
            self.key_capture_action = None
            return
        if event.key == pygame.K_ESCAPE:
            self._close_settings()

    def _run_bound_action(self, action):
        if action == "volume_up":
            self._set_param_value("volume", self._param_value("volume") + 5)
        elif action == "volume_down":
            self._set_param_value("volume", self._param_value("volume") - 5)
        elif action == "acmp":
            self._acmp()
        elif action == "sync":
            self._sync()
        elif action == "start":
            self.engine.start_button()
        elif action == "intro":
            self._intro()
        elif action == "main_a":
            self._main("A")
        elif action == "main_b":
            self._main("B")
        elif action == "fill":
            self._fill()
        elif action == "ending":
            self._ending()
        self._update_ui()

    def _open_plugin_manager(self):
        self._close_list()
        self.plugin_manager_open = True
        self.plugin_search = ""
        self.plugin_search_focus = True
        self.plugin_scroll = 0
        # The catalog is already discovered at startup.  Re-scanning here
        # starts VST helper processes from inside the Pygame event loop and
        # can take down the app; only the manager list needs refreshing.
        self._refresh_plugin_hits()
        self._update_ui()

    def _close_plugin_manager(self):
        self.plugin_manager_open = False
        self.plugin_category_key = None
        self.plugin_search_focus = False
        self.plugin_hits = []
        self.pending_preview_key = None
        cleanup = getattr(self.synth, "cleanup_previews", None)
        if cleanup is not None:
            cleanup()
        self._update_ui()

    # Keys that the editor data model handles itself.  Everything else in a
    # style (snare_vel, pad parts, piano_notes ...) is carried through
    # untouched so that saving an edited style does not lose it.
    _STYLE_HANDLED = frozenset([
        "name", "bpm", "len", "comp_voice", "comp_len", "kick", "snare",
        "rim", "hat", "open", "crash", "comp", "bass", "B", "intro", "fill",
        "ending", "bass_voice", "intro_bars", "ending_bars", "fill_len",
        "drum_vols", "drum_kit", "drum_samples", "drum_sources",
        "note_vols",
        "snare_vel", "rim_vel",
        "melody_voice", "melody2_voice", "phrase_voice",
        "melody_vel", "melody2_vel", "phrase_vel",
    ] + list(NOTE_TRACKS))
    _B_HANDLED = frozenset(["kick", "snare", "rim", "hat", "open", "crash",
                            "comp", "bass"] + list(NOTE_TRACKS))

    @staticmethod
    def _normalize_bass(bass):
        """Bass/note entries as [pos, note, length, fade_in, fade_out, velocity].

        Notes are MIDI numbers written in C (C2 = 36 = chord root).  Old
        chord-relative offsets (0-23) become 36 + offset; "T" (third of the
        played chord) is kept as it is.
        """
        out = []
        for e in bass or []:
            if not isinstance(e, (list, tuple)) or len(e) < 2:
                continue
            note = e[1]
            if isinstance(note, int) and note < 24:
                note = 36 + note
            try:
                vel = max(0.0, min(2.0, float(e[5]))) if len(e) > 5 else 1.0
            except (TypeError, ValueError):
                vel = 1.0
            out.append([e[0], note,
                        e[2] if len(e) > 2 else 1,
                        e[3] if len(e) > 3 else 0,
                        e[4] if len(e) > 4 else 0,
                        round(vel, 2)])
        return out

    def _style_to_editor_data(self, style):
        import copy
        name = style.get("name", "Unnamed")
        length = style.get("len", 16)

        def pad_pat(pat, n=length):
            if not pat:
                return "." * n
            return (pat[:n]).ljust(n, ".")

        def drums_from(src, base):
            return {k: pad_pat(src.get(k, base.get(k, "")))
                    for k in ("kick", "snare", "rim", "hat", "open", "crash")}

        def notes_from(src, fallback):
            return {track: self._normalize_bass(
                src.get(track, fallback.get(track, [])))
                for track in NOTE_TRACKS}

        sections = {}
        base = {k: style.get(k, "") for k in ("kick", "snare", "rim", "hat", "open")}
        sections["main_a"] = {
            "drums": drums_from(style, {}),
            "bass": self._normalize_bass(style.get("bass", [])),
            "comp": pad_pat(style.get("comp", "")),
        }
        sections["main_a"].update(notes_from(style, {}))
        bsec = style.get("B", {}) or {}
        sections["main_b"] = {
            "drums": {**drums_from(bsec, base),
                      "crash": pad_pat(bsec.get("crash", ""))},
            "bass": self._normalize_bass(bsec.get("bass", style.get("bass", []))),
            "comp": pad_pat(bsec.get("comp", style.get("comp", ""))),
        }
        sections["main_b"].update(notes_from(bsec, style))
        keys = (("kick", "snare", "rim", "hat", "open", "crash",
                 "comp", "bass") + tuple(NOTE_TRACKS))
        for sec in ("intro", "fill", "ending"):
            pat = style.get(sec) or {}
            if isinstance(pat, dict) and any(pat.get(k) for k in keys):
                sections[sec] = {
                    "drums": drums_from(pat, {}),
                    "bass": self._normalize_bass(pat.get("bass", [])),
                    "comp": pad_pat(pat.get("comp", "")),
                }
                sections[sec].update(notes_from(pat, {}))
                continue
            # No pattern stored: start from the pattern the engine would
            # generate, so the section can be edited from something real.
            empty = "." * length
            drums = {k: empty for k in ("kick", "snare", "rim", "hat", "open", "crash")}
            bass, comp = [], empty
            note_tracks = {k: [] for k in NOTE_TRACKS}
            if sec == "intro":
                drums["kick"] = "".join("x" if i % 4 == 0 else "." for i in range(length))
                drums["open"] = "".join("x" if i % 2 == 0 else "." for i in range(length))
                bass = copy.deepcopy(sections["main_a"]["bass"])
                comp = sections["main_a"]["comp"]
                note_tracks = copy.deepcopy(
                    {k: sections["main_a"].get(k, []) for k in NOTE_TRACKS})
            elif sec == "fill":
                kick = ["."] * length
                kick[max(0, length - 4)] = "x"
                drums["kick"] = "".join(kick)
                drums["snare"] = "".join("x" if i >= length - 4 else "." for i in range(length))
                drums["open"] = "".join("x" if i == length - 1 else "." for i in range(length))
            else:
                for k in ("kick", "snare", "crash", "open"):
                    drums[k] = "x" + "." * (length - 1)
                bass = [[0, 36, max(1, int(length * 0.8)), 0, 0]]
                comp = "x" + "." * (length - 1)
            sections[sec] = {"drums": drums, "bass": bass, "comp": comp}
            sections[sec].update(note_tracks)

        raw_vols = style.get("drum_vols") or {}
        drum_vols = {}
        for dk in ("kick", "snare", "rim", "hat", "open", "crash"):
            default_v = 1.0
            if dk in ("snare", "rim") and (dk + "_vel") in style:
                default_v = style[dk + "_vel"]
            val = raw_vols.get(dk, default_v)
            try:
                val = max(0.0, min(1.0, float(val)))
            except (TypeError, ValueError):
                val = 1.0
            drum_vols[dk] = round(val, 2)

        raw_note_vols = style.get("note_vols") or {}
        note_vols = {}
        for track in NOTE_TRACKS:
            val = raw_note_vols.get(track, style.get(track + "_vol", 1.0))
            try:
                val = max(0.0, min(1.0, float(val)))
            except (TypeError, ValueError):
                val = 1.0
            note_vols[track] = round(val, 2)

        data = {
            "name": name,
            "bpm": style.get("bpm", 120),
            "len": length,
            "comp_voice": style.get("comp_voice", "piano"),
            "comp_len": style.get("comp_len", 2),
            "bass_voice": style.get("bass_voice", "bass"),
            "melody_voice": style.get("melody_voice", "piano"),
            "melody2_voice": style.get("melody2_voice", "ep"),
            "phrase_voice": style.get("phrase_voice", "strings"),
            "intro_bars": style.get("intro_bars", 1),
            "ending_bars": style.get("ending_bars", 1),
            "fill_len": style.get("fill_len", 4),
            "drum_vols": drum_vols,
            "note_vols": note_vols,
            "drum_kit": style.get("drum_kit") or recommend_set(name),
            "drum_samples": dict(style.get("drum_samples") or {}),
            "drum_sources": dict(style.get("drum_sources") or {}),
            "sections": sections,
            "_extra": copy.deepcopy({k: v for k, v in style.items()
                                     if k not in self._STYLE_HANDLED}),
            "_b_extra": copy.deepcopy({k: v for k, v in bsec.items()
                                       if k not in self._B_HANDLED}),
            "_orig_comp_voice": style.get("comp_voice", "piano"),
            "_orig_comp_len": style.get("comp_len", 2),
        }
        return data

    def _editor_data_to_style(self, ed):
        import copy
        sections = ed.get("sections", {})

        def get_sec(key):
            sec = sections.get(key, {})
            notes = {k: copy.deepcopy(sec.get(k, [])) for k in NOTE_TRACKS}
            return sec.get("drums", {}), sec.get("bass", []), sec.get("comp", ""), notes

        def clean(pat):
            return pat if pat else ""

        a_drums, a_bass, a_comp, a_notes = get_sec("main_a")
        b_drums, b_bass, b_comp, b_notes = get_sec("main_b")
        style = copy.deepcopy(ed.get("_extra", {}))
        raw_vols = ed.get("drum_vols") or {}
        drum_vols = {}
        for dk in ("kick", "snare", "rim", "hat", "open", "crash"):
            try:
                v = max(0.0, min(1.0, float(raw_vols.get(dk, 1.0))))
            except (TypeError, ValueError):
                v = 1.0
            drum_vols[dk] = round(v, 2)
        raw_note_vols = ed.get("note_vols") or {}
        note_vols = {}
        for track in NOTE_TRACKS:
            try:
                v = max(0.0, min(1.0, float(raw_note_vols.get(track, 1.0))))
            except (TypeError, ValueError):
                v = 1.0
            note_vols[track] = round(v, 2)
        style.update({
            "name": ed.get("name", "Untitled"),
            "bpm": ed.get("bpm", 120),
            "len": ed.get("len", 16),
            "comp_voice": ed.get("comp_voice", "piano"),
            "comp_len": ed.get("comp_len", 2),
            "kick": clean(a_drums.get("kick", "")),
            "snare": clean(a_drums.get("snare", "")),
            "rim": clean(a_drums.get("rim", "")),
            "hat": clean(a_drums.get("hat", "")),
            "open": clean(a_drums.get("open", "")),
            "crash": clean(a_drums.get("crash", "")),
            "comp": clean(a_comp),
            "bass": copy.deepcopy(a_bass),
            "melody_voice": ed.get("melody_voice", "piano"),
            "melody2_voice": ed.get("melody2_voice", "ep"),
            "phrase_voice": ed.get("phrase_voice", "strings"),
            "drum_vols": drum_vols,
            "note_vols": note_vols,
            "drum_kit": ed.get("drum_kit", DEFAULT_DRUM_SET),
            "drum_samples": dict(ed.get("drum_samples") or {}),
            "drum_sources": dict(ed.get("drum_sources") or {}),
            "intro_bars": int(ed.get("intro_bars", 1)),
            "ending_bars": int(ed.get("ending_bars", 1)),
            "fill_len": int(ed.get("fill_len", 4)),
        })
        if ed.get("bass_voice") and ed.get("bass_voice") != "bass":
            style["bass_voice"] = ed["bass_voice"]
        for track in NOTE_TRACKS:
            style[track] = copy.deepcopy(a_notes.get(track, []))

        bsec = copy.deepcopy(ed.get("_b_extra", {}))
        if ed.get("comp_voice") != ed.get("_orig_comp_voice"):
            bsec.pop("comp_voice", None)
        if ed.get("comp_len") != ed.get("_orig_comp_len"):
            bsec.pop("comp_len", None)
        changed = bool(bsec)
        for k in ("kick", "snare", "rim", "hat", "open", "crash"):
            val = clean(b_drums.get(k, ""))
            if val != style[k]:
                changed = True
                bsec[k] = val
        if clean(b_comp) != style["comp"]:
            changed = True
            bsec["comp"] = clean(b_comp)
        if b_bass != a_bass:
            changed = True
            bsec["bass"] = copy.deepcopy(b_bass)
        for track in NOTE_TRACKS:
            if b_notes.get(track) != a_notes.get(track):
                changed = True
                bsec[track] = copy.deepcopy(b_notes.get(track, []))
        if changed:
            style["B"] = bsec

        for sec in ("intro", "fill", "ending"):
            drums, bass, comp, notes = get_sec(sec)
            sec_dict = {
                "kick": clean(drums.get("kick", "")),
                "snare": clean(drums.get("snare", "")),
                "rim": clean(drums.get("rim", "")),
                "hat": clean(drums.get("hat", "")),
                "open": clean(drums.get("open", "")),
                "crash": clean(drums.get("crash", "")),
                "bass": copy.deepcopy(bass),
                "comp": clean(comp),
            }
            for track in NOTE_TRACKS:
                sec_dict[track] = copy.deepcopy(notes.get(track, []))
            if (any(sec_dict[k] and "x" in sec_dict[k]
                    for k in ("kick", "snare", "rim", "hat", "open", "crash", "comp"))
                    or sec_dict["bass"]
                    or any(sec_dict[k] for k in NOTE_TRACKS)):
                style[sec] = sec_dict
        return style

    def _open_style_editor(self):
        self._close_list()
        self.plugin_manager_open = False
        self.style_editor_load_mode = True
        self._open_list("style")

    def _refresh_plugin_hits(self):
        try:
            entries = self.synth.plugin_entries(self.plugin_search)
            all_entries = self.synth.plugin_entries()
        except Exception as exc:
            print("Plugin manager list unavailable (%s)." % exc)
            entries, all_entries = [], []
        self.plugin_total = len(all_entries)
        self.plugin_added = sum(1 for entry in all_entries if entry["added"])
        self.plugin_rows = len(entries)
        self.plugin_scroll = max(0, min(self.plugin_scroll,
                                        self.plugin_rows - 8))
        self.plugin_hits = []
        for row_index, entry in enumerate(entries[
                self.plugin_scroll:self.plugin_scroll + 8]):
            rect = pygame.Rect(64, 156 + row_index * 62, 856, 54)
            action = pygame.Rect(rect.right - 104, rect.y + 12, 92, 30)
            edit = pygame.Rect(rect.right - 210, rect.y + 12, 92, 30)
            self.plugin_hits.append((rect, edit, action, entry))

    def _plugin_toggle(self, key, added):
        if not added:
            self.plugin_category_key = key
            self.plugin_search_focus = False
            self._notify("Choose a voice category for this plugin.", 3.0)
            return
        try:
            self.synth.remove_instrument(key)
            self.engine.refresh_voices()
        except Exception as exc:
            print("Plugin removal failed for %s (%s)." % (key, exc))
            self._notify("Could not remove that plugin.", 3.0)
        self._refresh_plugin_hits()
        self._update_ui()

    @staticmethod
    def _plugin_category_box():
        return pygame.Rect(380, 190, 480, 380)

    def _choose_plugin_category(self, category):
        key = self.plugin_category_key
        self.plugin_category_key = None
        if key is None:
            return
        try:
            self.synth.add_instrument(key, category)
            self.engine.refresh_voices()
            self._notify("Added %s to %s." % (
                self.engine.voice_label(key), category_label(category)), 3.0)
        except Exception as exc:
            print("Plugin add failed for %s (%s)." % (key, exc))
            self._notify("Could not add that plugin.", 3.0)
        self._refresh_plugin_hits()
        self._update_ui()

    def _plugin_key(self, event):
        if self.plugin_category_key is not None:
            if event.key == pygame.K_ESCAPE:
                self.plugin_category_key = None
            return
        if event.key == pygame.K_ESCAPE:
            self._close_plugin_manager()
            return
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.plugin_search_focus = False
            return
        if event.key == pygame.K_DOWN:
            self.plugin_scroll += 1
            self._refresh_plugin_hits()
            return
        if event.key == pygame.K_UP:
            self.plugin_scroll -= 1
            self._refresh_plugin_hits()
            return
        if event.key == pygame.K_PAGEDOWN:
            self.plugin_scroll += 8
            self._refresh_plugin_hits()
            return
        if event.key == pygame.K_PAGEUP:
            self.plugin_scroll -= 8
            self._refresh_plugin_hits()
            return
        if event.key == pygame.K_BACKSPACE:
            self.plugin_search = self.plugin_search[:-1]
        elif event.key == pygame.K_DELETE:
            self.plugin_search = ""
        else:
            ch = event.unicode
            if (not ch or len(ch) != 1 or not ch.isprintable()
                    or self.text_input_active):
                return
            self.plugin_search_focus = True
            self.plugin_search += ch
        self.plugin_scroll = 0
        self._refresh_plugin_hits()

    def _plugin_mouse_down(self, pos):
        if self.plugin_category_key is not None:
            for rect, category in self.plugin_category_hits:
                if rect.collidepoint(pos):
                    self._choose_plugin_category(category)
                    return
            if not self._plugin_category_box().collidepoint(pos):
                self.plugin_category_key = None
            return
        if self._plugin_close_rect().collidepoint(pos):
            self._close_plugin_manager()
            return
        self.plugin_search_focus = self._plugin_search_rect().collidepoint(pos)
        for _, edit, action, entry in self.plugin_hits:
            if edit.collidepoint(pos):
                self._open_plugin_editor(
                    entry["key"], entry["label"], preview=not entry["added"])
                return
            if action.collidepoint(pos):
                self._plugin_toggle(entry["key"], entry["added"])
                return
        if not self._plugin_box().collidepoint(pos):
            self._close_plugin_manager()

    # ------------------------------------------------------------------
    def _plugin_editor_box(self):
        return pygame.Rect(120, 96, 1000, 580)

    def _plugin_editor_close_rect(self):
        return pygame.Rect(1004, 110, 96, 26)

    def _plugin_editor_test_rect(self):
        return pygame.Rect(894, 110, 100, 26)

    def _plugin_editor_add_rect(self):
        return pygame.Rect(784, 110, 100, 26)

    def _notify(self, text, seconds=3.0):
        self.notice_msg = text
        self.notice_until = time.time() + seconds

    def _open_plugin_editor(self, key, label, preview=False):
        # Only one preview instrument should be alive at a time.  Preview
        # instances are full Audio Unit / VST objects and leaving many of them
        # loaded is a common cause of crashes in the plugin manager.
        cleanup = getattr(self.synth, "cleanup_previews", None)
        if cleanup is not None:
            try:
                cleanup()
            except Exception:
                pass
        # VST3 instruments run in their own host process and show their own
        # native window; Audio Units use the parameter panel below.
        show_window = getattr(self.synth, "show_plugin_window", None)
        if show_window is not None:
            try:
                opened = show_window(key, preview=preview)
            except TypeError:
                try:
                    opened = show_window(key)
                except Exception as exc:
                    print("Plugin window failed for %s (%s)." % (key, exc))
                    opened = False
            except Exception as exc:
                print("Plugin window failed for %s (%s)." % (key, exc))
                opened = False
            if opened:
                err_fn = getattr(self.synth, "plugin_error", None)
                err = err_fn(key) if err_fn is not None else None
                if err:
                    self._notify(err, 4.0)
                else:
                    if preview:
                        self.pending_preview_key = key
                        self._notify("Previewing %s..." % label, 3.0)
                    else:
                        self._notify("Opening %s..." % label, 2.0)
                return
        self.plugin_editor_open = True
        self.plugin_editor_key = key
        self.plugin_editor_label = label
        self.plugin_editor_preview = bool(preview)
        self.plugin_editor_scroll = 0
        self.plugin_editor_drag = None
        self.plugin_editor_refresh = 0.0
        try:
            self.synth.ensure_instrument(key, preview=preview)
        except TypeError:
            try:
                self.synth.ensure_instrument(key)
            except Exception as exc:
                print("Plugin %s could not start (%s)." % (key, exc))
        except Exception as exc:
            print("Plugin %s could not start (%s)." % (key, exc))
        try:
            self.plugin_editor_params = self.synth.plugin_parameters(
                key, preview=preview)
        except TypeError:
            try:
                self.plugin_editor_params = self.synth.plugin_parameters(key)
            except Exception as exc:
                print("Plugin parameters unavailable (%s)." % exc)
                self.plugin_editor_params = []
        except Exception as exc:
            print("Plugin parameters unavailable (%s)." % exc)
            self.plugin_editor_params = []
        if preview:
            preview_fn = getattr(self.synth, "preview_note", None)
            if preview_fn is not None:
                try:
                    preview_fn(key)
                except Exception as exc:
                    print("Plugin preview failed (%s)." % exc)
        self._refresh_plugin_editor_rows()
        self._update_ui()

    def _refresh_plugin_editor_values(self):
        if not self.plugin_editor_open or self.plugin_editor_key is None:
            return
        now = time.time()
        if now - self.plugin_editor_refresh < 0.4:
            return
        self.plugin_editor_refresh = now
        for param in self.plugin_editor_params:
            try:
                value = self.synth.plugin_parameter_value(
                    self.plugin_editor_key, param["id"])
            except Exception:
                value = None
            if value is not None:
                param["value"] = value

    def _close_plugin_editor(self):
        self.plugin_editor_open = False
        self.plugin_editor_key = None
        self.plugin_editor_label = ""
        self.plugin_editor_preview = False
        self.plugin_editor_params = []
        self.plugin_editor_rows = []
        self.plugin_editor_drag = None
        self.plugin_editor_refresh = 0.0
        if not self.plugin_manager_open:
            cleanup = getattr(self.synth, "cleanup_previews", None)
            if cleanup is not None:
                cleanup()
        self._update_ui()

    def _refresh_plugin_editor_rows(self):
        self.plugin_editor_rows = []
        visible = 9
        self.plugin_editor_scroll = max(0, min(
            self.plugin_editor_scroll,
            max(0, len(self.plugin_editor_params) - visible)))
        for index in range(visible):
            position = self.plugin_editor_scroll + index
            if position >= len(self.plugin_editor_params):
                break
            rect = pygame.Rect(148, 182 + index * 52, 944, 44)
            track = pygame.Rect(rect.x + 250, rect.y + 20, 520, 6)
            self.plugin_editor_rows.append((rect, track, position))

    def _plugin_editor_value_at(self, param, ratio):
        low = param["min"]
        high = param["max"]
        span = float(high - low) or 1.0
        return low + max(0.0, min(1.0, float(ratio))) * span

    def _plugin_editor_set(self, position, value):
        if position >= len(self.plugin_editor_params):
            return
        param = self.plugin_editor_params[position]
        value = max(param["min"], min(param["max"], float(value)))
        param["value"] = value
        self.synth.set_plugin_parameter(self.plugin_editor_key, param["id"],
                                        value)

    def _plugin_editor_mouse_down(self, pos):
        if self._plugin_editor_close_rect().collidepoint(pos):
            self._close_plugin_editor()
            return
        if self._plugin_editor_test_rect().collidepoint(pos):
            preview_fn = getattr(self.synth, "preview_note", None)
            if preview_fn is not None and self.plugin_editor_key:
                preview_fn(self.plugin_editor_key)
            return
        if (self.plugin_editor_preview
                and self._plugin_editor_add_rect().collidepoint(pos)):
            key = self.plugin_editor_key
            if key:
                self.synth.add_instrument(key)
                self.engine.refresh_voices()
                if self.plugin_manager_open:
                    self._refresh_plugin_hits()
                self.plugin_editor_preview = False
                self._notify("Added %s" % self.plugin_editor_label, 2.5)
                self._update_ui()
            return
        for rect, track, position in self.plugin_editor_rows:
            if track.inflate(0, 16).collidepoint(pos):
                self.plugin_editor_drag = (position, track)
                self._plugin_editor_set(position, self._plugin_editor_value_at(
                    self.plugin_editor_params[position],
                    (pos[0] - track.x) / float(max(1, track.w))))
                return
        if not self._plugin_editor_box().collidepoint(pos):
            self._close_plugin_editor()

    def _plugin_editor_mouse_move(self, pos):
        if self.plugin_editor_drag is None:
            return
        position, track = self.plugin_editor_drag
        self._plugin_editor_set(position, self._plugin_editor_value_at(
            self.plugin_editor_params[position],
            (pos[0] - track.x) / float(max(1, track.w))))

    def _plugin_editor_key(self, event):
        if event.key == pygame.K_ESCAPE:
            self._close_plugin_editor()
            return
        if event.key == pygame.K_DOWN:
            self.plugin_editor_scroll += 1
        elif event.key == pygame.K_UP:
            self.plugin_editor_scroll -= 1
        elif event.key == pygame.K_PAGEDOWN:
            self.plugin_editor_scroll += 9
        elif event.key == pygame.K_PAGEUP:
            self.plugin_editor_scroll -= 9
        self._refresh_plugin_editor_rows()

    def _plugin_editor_wheel(self, direction):
        self.plugin_editor_scroll -= direction
        self._refresh_plugin_editor_rows()

    def _plugin_wheel(self, direction):
        self.plugin_scroll -= direction
        self._refresh_plugin_hits()

    def _mode(self, mode):
        self.engine.set_mode(mode)
        self._update_ui()

    def _tempo(self, value):
        self.engine.set_tempo(value)

    def _volume(self, value):
        self.synth.set_master(value / 100.0)

    def _reverb(self, value):
        self.synth.set_reverb(value)

    def _chorus(self, value):
        self.synth.set_chorus(value)

    def _sustain(self, value):
        self.synth.set_sustain(value)

    def _transpose(self, value):
        self.engine.set_transpose(value)
        self._update_ui()

    def _acmp(self):
        self.engine.toggle_acmp()
        self._update_ui()

    def _sync(self):
        self.engine.toggle_sync()
        self._update_ui()

    def _intro(self):
        self.engine.intro_button()
        if self.recorder.recording:
            self.recorder.marker("INTRO")
        self._update_ui()

    def _ending(self):
        self.engine.ending_button()
        if self.recorder.recording:
            self.recorder.marker("ENDING")
        self._update_ui()

    def _toggle_record(self):
        if self.recorder.recording:
            self._notify("Recording is running — press STOP to finish.", 2.5)
            return
        if self.recorder.armed:
            self.recorder.cancel()
            self._notify("Recording cancelled.", 2.0)
        else:
            self.recorder.arm()
            self._notify("Recording armed — press START to begin.", 3.0)
        self._update_ui()

    def _start(self):
        was_running = self.engine.running
        self.engine.start_button()
        if (not was_running and self.engine.running
                and self.recorder.armed):
            self.recorder.begin(self.engine.tempo, self.engine.transpose)
            self._notify("Recording started.", 2.0)
        elif was_running and not self.engine.running:
            self._finish_record()
        self._update_ui()

    def _finish_record(self):
        if not self.recorder.recording:
            return
        path = self.recorder.stop()
        if path is not None:
            self._notify("Saved %s" % path.name, 5.0)
        else:
            self._notify("Could not save recording.", 3.0)
        self._update_ui()

    def _main(self, section):
        self.engine.main_button(section)
        if self.recorder.recording:
            self.recorder.marker("MAIN " + section)
        self._update_ui()

    def _fill(self):
        self.engine.fill_button()
        if self.recorder.recording:
            self.recorder.marker("FILL")
        self._update_ui()

    # ------------------------------------------------------------------
    def _key_press(self, midi, velocity=0.5):
        if midi in self.pressed:
            return
        self.sustained.discard(midi)
        self.pressed.add(midi)
        kind = self.engine.note_on(midi, velocity)
        if self.recorder.recording:
            channel = 1 if kind == "chord" else 0
            self.record_channels[midi] = channel
            self.recorder.note_on(midi, velocity, channel=channel)
        self._update_ui()

    def _key_release(self, midi):
        if midi not in self.pressed:
            return
        self.pressed.discard(midi)
        if self.sustain:
            self.sustained.add(midi)
        else:
            self.engine.note_off(midi)
            if self.recorder.recording:
                self.recorder.note_off(
                    midi, channel=self.record_channels.pop(midi, 0))
        self._update_ui()

    def _midi_note_on(self, midi, velocity):
        self.midi_notes.add(midi)
        if midi in self.sustained:
            self.sustained.discard(midi)
            if midi in self.pressed:
                self.pressed.discard(midi)
                self.engine.note_off(midi)
        self._key_press(midi, velocity)

    def _midi_note_off(self, midi):
        self.midi_notes.discard(midi)
        self._key_release(midi)

    def _release_sustained(self):
        for midi in list(self.sustained):
            self.engine.release_note(midi)
        self.sustained.clear()

    def _midi_sustain(self, down):
        self.sustain = bool(down)
        if not self.sustain:
            self._release_sustained()
        self._update_ui()

    def _midi_all_off(self):
        self.sustain = False
        notes = self.midi_notes | self.sustained | self.pressed
        self.midi_notes.clear()
        self.sustained.clear()
        self.pressed.clear()
        for midi in notes:
            self.engine.panic_note(midi)
        self._update_ui()

    def _midi_cc(self, cc, value):
        if value < 64:
            return
        if cc == 20:
            self._ending()
        elif cc == 21:
            self._start()
        elif cc == 22:
            self._sync()
        elif cc == 24:
            self._fill()
        elif cc == 25:
            self._main("A")
        elif cc == 26:
            self._main("B")

    def _toggle_harmony(self):
        self.harmony = not self.harmony
        self.engine.set_harmony(self.harmony)
        self._update_ui()

    def _param_at(self, pos):
        for key, rect in self.param_hitboxes.items():
            if rect.collidepoint(pos):
                return key
        return None

    def _param_value(self, key):
        return {"tempo": self.tempo_ctl.value,
                "volume": self.volume_ctl.value,
                "transpose": self.transpose_ctl.value,
                "melody_vol": self.melody_vol_ctl.value,
                "comp_vol": self.comp_vol_ctl.value,
                "pad_vol": self.pad_vol_ctl.value,
                "bass_vol": self.bass_vol_ctl.value}[key]

    def _set_voice_volume(self, slot, value):
        value = max(0, min(100, int(round(value))))
        self.engine.set_melody_volume(value / 100.0, slot=slot)
        if slot == 1:
            self.melody_vol_ctl.set_value(value)
        self._update_ui()

    def _set_param_value(self, key, value):
        value = int(round(value))
        if key == "tempo":
            value = max(50, min(200, value))
            self.tempo_ctl.set_value(value)
            self.engine.set_tempo(value)
        elif key == "volume":
            value = max(0, min(200, value))
            self.volume_ctl.set_value(value)
            self._volume(value)
        elif key == "transpose":
            value = max(-12, min(12, value))
            self.transpose_ctl.set_value(value)
            self.engine.set_transpose(value)
        elif key == "melody_vol":
            value = max(0, min(100, value))
            self.melody_vol_ctl.set_value(value)
            self.engine.set_melody_volume(value / 100.0)
        elif key == "comp_vol":
            value = max(0, min(100, value))
            self.comp_vol_ctl.set_value(value)
            self.engine.set_comp_volume(value / 100.0)
        elif key == "pad_vol":
            value = max(0, min(100, value))
            self.pad_vol_ctl.set_value(value)
            self.engine.set_pad_volume(value / 100.0)
        elif key == "bass_vol":
            value = max(0, min(100, value))
            self.bass_vol_ctl.set_value(value)
            self.engine.set_bass_volume(value / 100.0)
        self._update_ui()

    def _begin_edit(self, key):
        value = self._param_value(key)
        self.edit_param = key
        self.edit_buffer = str(int(value))
        self.edit_select_all = True

    def _cancel_edit(self):
        self.edit_param = None
        self.edit_buffer = ""
        self.edit_select_all = False

    def _commit_edit(self):
        key = self.edit_param
        if key is None:
            return
        raw = self.edit_buffer.strip()
        self._cancel_edit()
        try:
            value = int(raw)
        except ValueError:
            self._update_ui()
            return
        self._set_param_value(key, value)

    def _edit_key(self, e):
        if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
            self._commit_edit()
            return
        if e.key == pygame.K_ESCAPE:
            self._cancel_edit()
            return
        if e.key == pygame.K_BACKSPACE:
            if self.edit_select_all:
                self.edit_buffer = ""
                self.edit_select_all = False
            else:
                self.edit_buffer = self.edit_buffer[:-1]
            return
        if e.key == pygame.K_DELETE:
            self.edit_buffer = ""
            self.edit_select_all = False
            return
        ch = e.unicode
        if not ch or len(ch) != 1 or self.text_input_active:
            return
        if ch.isdigit():
            if self.edit_select_all:
                self.edit_buffer = ""
                self.edit_select_all = False
            if len(self.edit_buffer) < 4:
                self.edit_buffer += ch
        elif ch in "+-" and self.edit_param == "transpose":
            if self.edit_select_all:
                self.edit_buffer = ""
                self.edit_select_all = False
            if not self.edit_buffer:
                self.edit_buffer = ch

    def _mouse_down(self, pos):
        if self.list_overlay is not None:
            if self._list_back_rect().collidepoint(pos):
                if self.list_category is not None:
                    self.list_category = None
                    self.list_scroll = 0
                    self._refresh_list_hits()
                else:
                    self._close_list()
                return
            if (self.list_overlay == "style"
                    and self.import_style_rect.collidepoint(pos)):
                self._import_style_file()
                return
            layout = self._list_layout(self.list_overlay)
            box = layout[0]
            nav_left_rect = pygame.Rect(box.right - 182, box.top + 8, 24, 24)
            nav_right_rect = pygame.Rect(box.right - 152, box.top + 8, 24, 24)
            if nav_left_rect.collidepoint(pos):
                if self.list_scroll > 0:
                    self.list_scroll = max(0, self.list_scroll - self.list_visible_rows)
                    self._refresh_list_hits()
                return
            if nav_right_rect.collidepoint(pos):
                max_scroll = max(0, self.list_rows - self.list_visible_rows)
                if self.list_scroll < max_scroll:
                    self.list_scroll = min(max_scroll, self.list_scroll + self.list_visible_rows)
                    self._refresh_list_hits()
                return
            for rect, value, _ in self.list_hits:
                if rect.collidepoint(pos):
                    self._choose_list(value)
                    return
            if not box.collidepoint(pos):
                self._close_list()
            return
        if self.record_rect.collidepoint(pos):
            self._toggle_record()
            return
        if self._sidebar_toggle_rect().collidepoint(pos):
            self._toggle_sidebar()
            return
        key = self._param_at(pos)
        if key is not None:
            if self.edit_param == key:
                return
            self._commit_edit()
            self.param_drag = {"key": key, "start_y": pos[1],
                               "start_value": self._param_value(key),
                               "moved": False}
            return
        if self.edit_param is not None:
            self._commit_edit()
        if self.sidebar_open:
            for rect, song, index in self._song_rows():
                rename, delete = self._song_icon_rects(rect)
                if rename.collidepoint(pos):
                    self._open_rename_dialog(index)
                    return
                if delete.collidepoint(pos):
                    self._open_delete_dialog(index)
                    return
                if rect.collidepoint(pos):
                    self._load_song(song)
                    return
        for slot, rect in self.voice_vol_rects.items():
            if rect.inflate(0, 10).collidepoint(pos):
                self.voice_vol_drag = slot
                self._set_voice_volume(
                    slot, (pos[0] - rect.x) / float(max(1, rect.w)) * 100.0)
                return
        if self.harmony_toggle.collidepoint(pos):
            self._toggle_harmony()
            return
        for slot, rect in self.voice_ui_rects.items():
            key = self.state.get("voice" if slot == 1 else "voice2", "")
            if key.startswith(("vst3:", "au:")) and rect.collidepoint(pos):
                self._open_plugin_editor(key, self.engine.voice_label(key))
                return
        for knob in self.knobs:
            if knob.rect.collidepoint(pos):
                self.active_knob = knob
                knob.begin_drag(pos)
                return
        for kind, rect in self.name_hits.items():
            if rect.collidepoint(pos):
                self._open_list(kind)
                return
        for mode, rect in self.mode_hits.items():
            if rect.collidepoint(pos):
                self._mode(mode)
                return
        for b in self.buttons:
            if b is self.btn_save_song and not self.sidebar_open:
                continue
            if b.rect.collidepoint(pos):
                self.active_button = b
                b.pressed = True
                return
        m = self.hit_key(pos)
        if m is not None:
            self.mouse_note = m
            self._key_press(m)

    def _mouse_up(self, pos):
        if self.voice_vol_drag is not None:
            self.voice_vol_drag = None
            return
        if self.active_knob is not None:
            self.active_knob.dragging = False
            self.active_knob = None
            return
        if self.param_drag is not None:
            drag = self.param_drag
            self.param_drag = None
            if drag["moved"]:
                self._update_ui()
            elif self._param_at(pos) == drag["key"]:
                self._begin_edit(drag["key"])
            return
        if self.active_button:
            b = self.active_button
            b.pressed = False
            self.active_button = None
            if b.rect.collidepoint(pos):
                b.command()
                self._update_ui()
        if self.mouse_note is not None:
            self._key_release(self.mouse_note)
            self.mouse_note = None

    def _mouse_move(self, pos):
        if self.voice_vol_drag is not None:
            rect = self.voice_vol_rects.get(self.voice_vol_drag)
            if rect is not None:
                self._set_voice_volume(
                    self.voice_vol_drag,
                    (pos[0] - rect.x) / float(max(1, rect.w)) * 100.0)
            return
        if self.active_knob is not None:
            self.active_knob.drag_to(pos)
            return
        if self.param_drag is not None:
            drag = self.param_drag
            dy = drag["start_y"] - pos[1]
            if abs(dy) >= 3:
                drag["moved"] = True
            if drag["moved"]:
                step = {
                    "tempo": 2.0,
                    "volume": 2.0,
                    "transpose": 8.0,
                    "melody_vol": 2.0,
                    "comp_vol": 2.0,
                    "pad_vol": 2.0,
                    "bass_vol": 2.0,
                }.get(drag["key"], 2.0)
                self._set_param_value(drag["key"],
                                      drag["start_value"] + dy / step)
            return
        if self.mouse_note is not None:
            m = self.hit_key(pos)
            if m != self.mouse_note:
                self._key_release(self.mouse_note)
                self.mouse_note = m
                if m is not None:
                    self._key_press(m)

    def _mouse_wheel(self, direction):
        if self.dialog is not None or self.edit_param is not None:
            return
        if self.list_overlay is not None:
            self.list_scroll -= direction
            self._refresh_list_hits()
            return
        pos = pygame.mouse.get_pos()
        for slot, rect in self.voice_vol_rects.items():
            if rect.inflate(0, 10).collidepoint(pos):
                cur = (self.engine.melody_volume if slot == 1
                       else self.engine.melody_volume2)
                self._set_voice_volume(slot, cur * 100 + direction * 5)
                return
        if self.sidebar_open and self.song_sidebar.collidepoint(pos):
            span = max(0, len(self.songs) - SONG_ROWS)
            self.song_scroll = max(0, min(span,
                                           self.song_scroll - direction))
            return
        for knob in self.knobs:
            if knob.rect.collidepoint(pos):
                knob.nudge(direction)
                return
        pkey = self._param_at(pos)
        if pkey is not None:
            step = 1 if pkey == "transpose" else 2
            self._set_param_value(pkey, self._param_value(pkey) + direction * step)
            return

    def _event(self, e):
        if e.type == getattr(pygame, "TEXTINPUT", -1):
            self._handle_text_input(getattr(e, "text", ""))
            return
        if e.type == getattr(pygame, "TEXTEDITING", -1):
            return
        drop_event = getattr(pygame, "DROPFILE", -1)
        if e.type == drop_event and e.type != -1:
            self._import_style_file(getattr(e, "file", ""))
            return
        if e.type == pygame.QUIT:
            self.running = False
        elif self.dialog is not None:
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self._dialog_mouse_down(e.pos)
            elif e.type == pygame.KEYDOWN:
                self._dialog_key(e)
            return
        elif self.settings_open:
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self._settings_mouse_down(e.pos)
            elif e.type == pygame.KEYDOWN:
                self._settings_key(e)
            return
        elif self.style_editor_open:
            self.style_editor.handle_event(e)
            return
        elif self.plugin_editor_open:
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self._plugin_editor_mouse_down(e.pos)
            elif e.type == pygame.MOUSEMOTION:
                self._plugin_editor_mouse_move(e.pos)
            elif e.type == pygame.MOUSEWHEEL:
                self._plugin_editor_wheel(e.y)
            elif e.type == pygame.KEYDOWN:
                self._plugin_editor_key(e)
            return
        elif self.plugin_manager_open:
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self._plugin_mouse_down(e.pos)
            elif e.type == pygame.MOUSEWHEEL:
                self._plugin_wheel(e.y)
            elif e.type == pygame.KEYDOWN:
                self._plugin_key(e)
            return
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self._mouse_down(e.pos)
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self._mouse_up(e.pos)
        elif e.type == pygame.MOUSEMOTION:
            self._mouse_move(e.pos)
        elif e.type == pygame.MOUSEWHEEL:
            self._mouse_wheel(e.y)
        elif e.type == pygame.KEYDOWN:
            if self.edit_param is not None:
                self._edit_key(e)
                return
            if self.list_overlay is not None:
                if e.key == pygame.K_ESCAPE:
                    if self.list_category is not None:
                        self.list_category = None
                        self.list_scroll = 0
                        self._refresh_list_hits()
                    else:
                        self._close_list()
                return
            bound = action_for(self.key_bindings, pygame.key.name(e.key))
            if bound is not None:
                self._run_bound_action(bound)
                return
            k = e.key
            if k == pygame.K_ESCAPE:
                self.running = False
            else:
                ch = self._key_char(e)
                midi = KEYMAP.get(ch)
                if midi is not None and midi not in self.kb_keys:
                    self.kb_keys.add(midi)
                    self._key_press(midi)
        elif e.type == pygame.KEYUP:
            ch = self._key_char(e)
            midi = KEYMAP.get(ch)
            if midi is not None:
                self.kb_keys.discard(midi)
                self._key_release(midi)

    @staticmethod
    def _key_char(e):
        try:
            ch = e.unicode.lower()
        except Exception:
            ch = ""
        if len(ch) == 1:
            return ch
        names = {
            pygame.K_a: "a", pygame.K_b: "b", pygame.K_c: "c", pygame.K_d: "d",
            pygame.K_e: "e", pygame.K_f: "f", pygame.K_g: "g", pygame.K_h: "h",
            pygame.K_i: "i", pygame.K_j: "j", pygame.K_k: "k", pygame.K_l: "l",
            pygame.K_m: "m", pygame.K_n: "n", pygame.K_o: "o", pygame.K_p: "p",
            pygame.K_q: "q", pygame.K_r: "r", pygame.K_s: "s", pygame.K_t: "t",
            pygame.K_u: "u", pygame.K_v: "v", pygame.K_w: "w", pygame.K_x: "x",
            pygame.K_y: "y", pygame.K_z: "z",
            pygame.K_0: "0", pygame.K_1: "1", pygame.K_2: "2", pygame.K_3: "3",
            pygame.K_4: "4", pygame.K_5: "5", pygame.K_6: "6", pygame.K_7: "7",
            pygame.K_8: "8", pygame.K_9: "9",
        }
        return names.get(e.key, "")

    # ------------------------------------------------------------------
    def _draw_lcd_toggles(self, sc):
        mouse = pygame.mouse.get_pos()
        rect, label, on = (self.harmony_toggle, "HARMONY", self.harmony)
        hover = rect.collidepoint(mouse)
        fill = "#173c0a" if on else ("#9cc921" if hover else "#a7d823")
        edge = "#0c2405" if on else ("#294d10" if hover else "#5b8618")
        pygame.draw.rect(sc, fill, rect, border_radius=8)
        pygame.draw.rect(sc, edge, rect, 1, border_radius=8)
        led = (rect.x + 9, rect.centery)
        if on:
            pygame.draw.circle(sc, "#498718", led, 5)
            pygame.draw.circle(sc, "#c9f23a", led, 3)
        else:
            pygame.draw.circle(sc, "#4e7614", led, 3, 1)
        color = "#ccf032" if on else ("#0c2405" if hover else "#294d10")
        self.text(label, 8, color, True, (rect.x + 17, rect.y + 2))

    def _draw_lcd_params(self, sc):
        mouse = pygame.mouse.get_pos()
        pct_keys = ("volume", "melody_vol", "comp_vol", "pad_vol", "bass_vol")
        for key, label, sub, rect in self.param_fields:
            dragging = (self.param_drag is not None and
                        self.param_drag["key"] == key)
            editing = (self.edit_param == key)
            hover = rect.collidepoint(mouse) and not editing
            if editing or dragging:
                fill, edge = "#93c21c", "#173c0a"
            elif hover:
                fill, edge = "#9ec921", "#335e12"
            else:
                fill, edge = "#a8d922", "#5f8a18"
            pygame.draw.rect(sc, fill, rect, border_radius=5)
            pygame.draw.rect(sc, edge, rect, 1, border_radius=5)

            is_mixer = key in ("melody_vol", "comp_vol", "pad_vol", "bass_vol")
            if not is_mixer:
                self.text(label, 8, "#2c5411", True, (rect.x + 10, rect.y + 7))
                if editing:
                    display = self.edit_buffer
                    if key == "volume" and display:
                        display += "%"
                    surf = self.text(display or " ", 18, "#0c2405", True,
                                     mono=True)
                    eb = pygame.Rect(rect.x + 8, rect.y + 23,
                                     max(52, min(rect.w - 16, surf.get_width() + 12)), 26)
                    pygame.draw.rect(sc, "#d8f558", eb, border_radius=4)
                    pygame.draw.rect(sc, "#173c0a", eb, 1, border_radius=4)
                    self.text(display, 18, "#0c2405", True, (eb.x + 4, eb.y + 2),
                              mono=True)
                    if (pygame.time.get_ticks() // 450) % 2 == 0:
                        cx = min(eb.right - 4, eb.x + 6 + surf.get_width())
                        pygame.draw.line(sc, "#0c2405", (cx, eb.y + 4), (cx, eb.bottom - 4), 2)
                else:
                    self.text(self.view.get(key, ""), 18, "#0c2405", True,
                              (rect.x + 10, rect.y + 25), mono=True)
                self.text(sub, 7, "#3b6616", True, (rect.x + 10, rect.bottom - 14))
            else:
                self.text(label, 8, "#2c5411", True, (rect.x + 10, rect.y + 8))
                if editing:
                    display = self.edit_buffer + ("%" if self.edit_buffer else "")
                    surf = self.text(display or " ", 13, "#0c2405", True, mono=True)
                    eb = pygame.Rect(rect.right - max(46, surf.get_width() + 10) - 8,
                                     rect.y + 4,
                                     max(46, surf.get_width() + 10), 20)
                    pygame.draw.rect(sc, "#d8f558", eb, border_radius=4)
                    pygame.draw.rect(sc, "#173c0a", eb, 1, border_radius=4)
                    self.text(display, 13, "#0c2405", True, (eb.x + 4, eb.y + 2),
                              mono=True)
                else:
                    self.text(self.view.get(key, ""), 13, "#0c2405", True,
                              (rect.right - 10, rect.y + 13), right=True, mono=True)
                val = self._param_value(key) / 100.0
                bar = pygame.Rect(rect.x + 10, rect.bottom - 13, rect.w - 20, 6)
                pygame.draw.rect(sc, "#94c41c", bar, border_radius=3)
                pygame.draw.rect(sc, "#4e7614", bar, 1, border_radius=3)
                fill_w = int(round((bar.w - 2) * max(0.0, min(1.0, val))))
                if fill_w > 0:
                    fill_r = pygame.Rect(bar.x + 1, bar.y + 1, fill_w, bar.h - 2)
                    pygame.draw.rect(sc, "#1d450d" if val > 0.0 else "#5f8a18",
                                     fill_r, border_radius=2)
                    if fill_w > 4:
                        pygame.draw.rect(sc, "#0c2405",
                                         (fill_r.right - 3, fill_r.y, 3, fill_r.h),
                                         border_radius=1)

    # ------------------------------------------------------------------
    def _draw_mode_choices(self, sc):
        prefix_x, single_x, mode_text = self.mode_line
        y = 269
        self.text("CHORD CONTROL :", 8, "#2c5411", True, (prefix_x, y))
        surf = self.text(mode_text, 8, "#0c2405", True, (single_x, y))
        pygame.draw.line(sc, "#4e7614",
                         (single_x, y + 11),
                         (single_x + surf.get_width(), y + 11), 1)

    # ------------------------------------------------------------------
    @staticmethod
    def _list_back_rect():
        return pygame.Rect(634, 76, 24, 24)

    def _draw_list_overlay(self, sc):
        kind = self.list_overlay
        layout = self._list_layout(kind)
        box = layout[0]
        pygame.draw.rect(sc, "#b8e424", box, border_radius=6)
        pygame.draw.rect(sc, "#173c0a", box, 2, border_radius=6)
        if kind == "style":
            title = "SELECT STYLE"
        elif self.list_category is not None:
            title = "SELECT %s VOICE" % self.list_category
        else:
            title = "SELECT VOICE CATEGORY"
        self.text(title, 12, "#0c2405", True, (62, 78))
        mouse = pygame.mouse.get_pos()
        # navigation buttons cleanly placed on the right, away from title and close
        nav_left_rect = pygame.Rect(box.right - 182, box.top + 8, 24, 24)
        nav_right_rect = pygame.Rect(box.right - 152, box.top + 8, 24, 24)
        left_enabled = self.list_scroll > 0
        right_enabled = (self.list_rows > self.list_visible_rows
                         and self.list_scroll < (self.list_rows - self.list_visible_rows))
        for btn_rect, label, enabled in ((nav_left_rect, "<", left_enabled),
                                         (nav_right_rect, ">", right_enabled)):
            hot = enabled and btn_rect.collidepoint(mouse)
            fill = "#173c0a" if hot else "#a3d420"
            edge = "#0c2405" if hot else ("#3b6616" if enabled else "#7ea81d")
            ink = "#ccf032" if hot else ("#0c2405" if enabled else "#6d9819")
            pygame.draw.rect(sc, fill, btn_rect, border_radius=4)
            pygame.draw.rect(sc, edge, btn_rect, 1, border_radius=4)
            self.text(label, 12, ink, True, btn_rect.center, center=True)
        page_str = "%d/%d" % (self.list_scroll // max(1, self.list_visible_rows) + 1,
                              max(1, int(math.ceil(self.list_rows / float(max(1, self.list_visible_rows))))))
        self.text(page_str, 8, "#2c5411", True, (box.right - 122, box.top + 20),
                  center=False)
        if kind == "style":
            imp = self.import_style_rect
            imp_hot = imp.collidepoint(mouse)
            pygame.draw.rect(sc, "#173c0a" if imp_hot else "#a3d420",
                             imp, border_radius=4)
            pygame.draw.rect(sc, "#0c2405" if imp_hot else "#3b6616",
                             imp, 1, border_radius=4)
            self.text("IMPORT .STY", 9, "#ccf032" if imp_hot else "#0c2405",
                      True, imp.center, center=True)
        back = self._list_back_rect()
        back_hot = back.collidepoint(mouse)
        back_fill = "#173c0a" if back_hot else "#a3d420"
        back_edge = "#0c2405" if back_hot else "#3b6616"
        back_ink = "#ccf032" if back_hot else "#0c2405"
        cx, cy = back.center
        pygame.draw.circle(sc, back_fill, (cx, cy), 9)
        pygame.draw.circle(sc, back_edge, (cx, cy), 9, 1)
        pygame.draw.line(sc, back_ink, (cx - 3, cy - 3), (cx + 3, cy + 3), 2)
        pygame.draw.line(sc, back_ink, (cx - 3, cy + 3), (cx + 3, cy - 3), 2)
        back_label = "BACK" if self.list_category is not None else "ESC"
        self.text(back_label, 8, "#2c5411", True, (back.x - 6, cy), right=True)
        pygame.draw.line(sc, "#5f8a18", (60, 102), (660, 102), 1)
        if kind == "style":
            if self.engine._custom_style is not None:
                cname = self.engine._custom_style.get("name")
                current = next(
                    (v for _, v, lbl in self.list_hits
                     if isinstance(v, tuple) and v[0] == "user" and lbl == cname),
                    None,
                )
            else:
                current = ("builtin", self.engine.style_index)
        else:
            current = (self.engine.melody_voice2
                       if self.list_overlay == "voice2"
                       else self.engine.melody_voice)
        for rect, value, label in self.list_hits:
            active = value is not None and value == current
            hover = rect.collidepoint(mouse)
            category_item = (isinstance(value, tuple) and value
                             and value[0] == "category")
            if value is None or category_item:
                fill, border = "#a3d420", "#3b6616"
            elif active:
                fill, border = "#173c0a", "#0c2405"
            elif hover:
                fill, border = "#98c91d", "#2c5411"
            else:
                fill, border = "#a8d922", "#5f8a18"
            pygame.draw.rect(sc, fill, rect, border_radius=4)
            pygame.draw.rect(sc, border, rect, 1, border_radius=4)
            if active:
                pygame.draw.rect(sc, "#ccf032",
                                 (rect.x + 7, rect.y + 10, 3, rect.h - 20),
                                 border_radius=1)
            if value is None:
                color, size = "#2c5411", 9
            elif category_item:
                color, size = "#0c2405", 11
            else:
                color = "#ccf032" if active else "#0c2405"
                size = 12 if kind == "style" else 11
            shown = self._clip_text(label, size, rect.w - 28, True)
            self.text(shown, size, color, True,
                      (rect.x + 16, rect.y + (rect.h - 15) // 2))

        if self.list_rows > self.list_visible_rows:
            top = layout[2]
            card_h = layout[5]
            gap = layout[7]
            track_h = self.list_visible_rows * card_h + (
                self.list_visible_rows - 1) * gap
            track = pygame.Rect(box.right - 14, top, 4, track_h)
            pygame.draw.rect(sc, "#8eb81c", track, border_radius=2)
            thumb_h = max(28, int(track_h * self.list_visible_rows
                                  / float(self.list_rows)))
            span = self.list_rows - self.list_visible_rows
            thumb_y = top + int((track_h - thumb_h) * self.list_scroll
                                / float(max(1, span)))
            pygame.draw.rect(sc, "#173c0a",
                             pygame.Rect(track.x, thumb_y, track.w, thumb_h),
                             border_radius=2)
            self.text("SCROLL", 7, "#2c5411", True,
                      (box.right - 20, box.bottom - 12), right=True)

    def _draw_settings(self, sc):
        box = self._settings_box()
        sc.blit(self.scrim, (0, 0))
        pygame.draw.rect(sc, "#071820", box, border_radius=8)
        pygame.draw.rect(sc, "#2f657b", box, 1, border_radius=8)
        self.text("KEY SETTINGS", 14, "#dff9ff", True, (box.x + 20, box.y + 14))
        close = self._settings_close_rect()
        ch = close.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(sc, "#123442" if ch else "#0a202b", close,
                         border_radius=4)
        pygame.draw.rect(sc, "#3fb6ff" if ch else "#2f657b", close, 1,
                         border_radius=4)
        self.text("X", 10, "#dff9ff", True, center=close.center)

        self.text("Click a control, then press a key. Esc cancels a capture.",
                  10, "#6f9aaa", False, (box.x + 20, box.y + 42))
        if self.settings_msg:
            self.text(self.settings_msg, 10,
                      "#8be9ff" if self.key_capture_action else "#b8e424",
                      True, (box.x + 20, box.y + 58))

        self.settings_hits = []
        for index, (action, label) in enumerate(BINDABLE):
            rect = pygame.Rect(box.x + 20, box.y + 78 + index * 48,
                               box.w - 40, 40)
            hover = rect.collidepoint(pygame.mouse.get_pos())
            capturing = self.key_capture_action == action
            pygame.draw.rect(sc, "#15495e" if hover or capturing else "#0c2d3b",
                             rect, border_radius=5)
            pygame.draw.rect(sc, "#3fb6ff" if capturing else "#2f657b",
                             rect, 1, border_radius=5)
            self.text(label, 12, "#dff9ff", True, (rect.x + 14, rect.y + 10))
            key = self.key_bindings.get(action)
            value = "<PRESS KEY>" if capturing else (
                str(key).upper() if key else "UNASSIGNED")
            self.text(value, 11, "#8be9ff" if capturing else (
                "#dff9ff" if key else "#5f8293"), True,
                (rect.right - 16, rect.y + 11), right=True)
            self.settings_hits.append((rect, action))

        reset = self._settings_reset_rect()
        rh = reset.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(sc, "#10465f" if rh else "#0c2d3b", reset,
                         border_radius=4)
        pygame.draw.rect(sc, "#3fb6ff" if rh else "#2f657b", reset, 1,
                         border_radius=4)
        self.text("RESET DEFAULTS", 10, "#ffffff", True, center=reset.center)

    def _draw_plugin_category(self, sc):
        box = self._plugin_category_box()
        overlay = pygame.Surface(sc.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        sc.blit(overlay, (0, 0))
        pygame.draw.rect(sc, "#071820", box, border_radius=8)
        pygame.draw.rect(sc, "#3fb6ff", box, 1, border_radius=8)
        self.text("CHOOSE VOICE CATEGORY", 13, "#dff9ff", True,
                  (box.x + 20, box.y + 16))
        self.text("Where should this plugin appear in voice lists?", 9,
                  "#6f9aaa", False, (box.x + 20, box.y + 38))
        self.plugin_category_hits = []
        for index, (key, label) in enumerate(CATEGORIES):
            rect = pygame.Rect(box.x + 20, box.y + 62 + index * 30,
                               box.w - 40, 26)
            hover = rect.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(sc, "#17617f" if hover else "#0c2d3b", rect,
                             border_radius=4)
            pygame.draw.rect(sc, "#3fb6ff" if hover else "#2f657b", rect, 1,
                             border_radius=4)
            self.text(label, 10, "#dff9ff", True, (rect.x + 12, rect.y + 6))
            self.plugin_category_hits.append((rect, key))
        self.text("Esc or click outside to cancel", 9, "#5f8293", False,
                  (box.x + 20, box.bottom - 24))

    def _draw_plugin_manager(self, sc):
        box = self._plugin_box()
        sc.blit(self.scrim, (0, 0))
        pygame.draw.rect(sc, "#071820", box, border_radius=8)
        pygame.draw.rect(sc, "#2f657b", box, 1, border_radius=8)
        self.text("PLUGIN MANAGER", 14, "#dff9ff", True, (64, 76))
        mouse = pygame.mouse.get_pos()
        close = self._plugin_close_rect()
        close_hover = close.collidepoint(mouse)
        pygame.draw.rect(sc, "#123442" if close_hover else "#0a202b",
                         close, border_radius=4)
        pygame.draw.rect(sc, "#3fb6ff" if close_hover else "#2f657b",
                         close, 1, border_radius=4)
        self.text("CLOSE", 9, "#dff9ff", True, center=close.center)

        search = self._plugin_search_rect()
        pygame.draw.rect(sc, "#0b2430", search, border_radius=5)
        pygame.draw.rect(sc,
                         "#3fb6ff" if self.plugin_search_focus else "#2f657b",
                         search, 1, border_radius=5)
        if self.plugin_search:
            self.text(self.plugin_search, 13, "#dff9ff", False,
                      (search.x + 12, search.y + 10))
        else:
            self.text("Search installed Audio Unit and VST3 instruments", 12,
                      "#5f8293", False, (search.x + 12, search.y + 11))
        if self.plugin_search_focus and int(time.time() * 2) % 2 == 0:
            text_width = self.text(self.plugin_search, 13, "#dff9ff").get_width()
            cursor_x = search.x + 12 + min(search.w - 20, text_width + 2)
            pygame.draw.line(sc, "#3fb6ff", (cursor_x, search.y + 8),
                             (cursor_x, search.bottom - 8), 1)
        self.text("%d INSTALLED  ·  %d ADDED" %
                  (self.plugin_total, self.plugin_added),
                  9, "#6f9aaa", True, (box.right - 16, 119), right=True)

        if not self.plugin_hits:
            message = ("No matching plugins" if self.plugin_search
                       else "No Audio Unit or VST3 instruments found")
            self.text(message, 14, "#6f8b9b", True, (76, 180))

        for rect, edit, action, entry in self.plugin_hits:
            added = entry["added"]
            hover = rect.collidepoint(mouse)
            fill = "#0c2d3b" if added else (
                "#123442" if hover else "#0a202b")
            border = "#2f657b" if added else "#12303d"
            pygame.draw.rect(sc, fill, rect, border_radius=5)
            pygame.draw.rect(sc, border, rect, 1, border_radius=5)
            if added:
                pygame.draw.rect(sc, "#3fb6ff",
                                 (rect.x + 8, rect.y + 10, 3, rect.h - 20),
                                 border_radius=1)
            label = self._clip_text(entry["label"], 13, 345, True)
            self.text(label, 13, "#dff9ff" if added else "#b9e6ff",
                      True, (rect.x + 20, rect.y + 18))
            status = "ADDED" if added else "AVAILABLE"
            if added:
                status += " \u00b7 " + category_label(
                    entry.get("category", DEFAULT_CATEGORY))
            self.text(status, 8, "#3fb6ff" if added else "#5f8293", True,
                      (rect.x + 380, rect.y + 22))
            edit_hover = edit.collidepoint(mouse)
            if added:
                pygame.draw.rect(sc, "#10465f" if not edit_hover else "#17617f",
                                 edit, border_radius=4)
                pygame.draw.rect(sc, "#3fb6ff", edit, 1, border_radius=4)
                self.text("OPEN UI" if str(entry["key"]).startswith("vst3:")
                          else "EDIT", 9, "#ffffff", True, center=edit.center)
            else:
                pygame.draw.rect(sc, "#0c2d3b" if not edit_hover else "#15495e",
                                 edit, border_radius=4)
                pygame.draw.rect(sc, "#2f657b" if not edit_hover else "#3fb6ff",
                                 edit, 1, border_radius=4)
                self.text("PREVIEW", 9, "#b9e6ff" if not edit_hover else "#ffffff",
                          True, center=edit.center)
            action_hover = action.collidepoint(mouse)
            action_fill = ("#4a2d28" if added else "#10465f")
            if action_hover:
                action_fill = "#64382e" if added else "#17617f"
            pygame.draw.rect(sc, action_fill, action, border_radius=4)
            pygame.draw.rect(sc,
                             "#c86b52" if added else "#3fb6ff",
                             action, 1, border_radius=4)
            self.text("REMOVE" if added else "ADD", 9, "#ffffff", True,
                      center=action.center)

        if self.plugin_rows > 8:
            track = pygame.Rect(box.right - 10, 156, 4, 488)
            pygame.draw.rect(sc, "#173340", track, border_radius=2)
            thumb_h = max(30, int(track.h * 8 / float(self.plugin_rows)))
            span = self.plugin_rows - 8
            thumb_y = track.y + int((track.h - thumb_h) * self.plugin_scroll
                                    / float(max(1, span)))
            pygame.draw.rect(sc, "#3fb6ff",
                             pygame.Rect(track.x, thumb_y, track.w, thumb_h),
                             border_radius=2)
        self.text("Only added plugins appear in Voices.  Remove detaches a plugin from this app.",
                  10, "#5f8293", False, (64, box.bottom - 22))
        if self.notice_msg and time.time() < self.notice_until:
            self.text(self._clip_text(self.notice_msg, 10, 320, True),
                      10, "#ffb02e", True, (box.right - 20, box.bottom - 22),
                      right=True)

        if self.plugin_category_key is not None:
            self._draw_plugin_category(sc)

    def _draw_plugin_editor(self, sc):
        self._refresh_plugin_editor_values()
        box = self._plugin_editor_box()
        pygame.draw.rect(sc, "#06141b", box, border_radius=10)
        pygame.draw.rect(sc, "#3fb6ff", box, 1, border_radius=10)
        title = self.plugin_editor_label or "PLUGIN"
        heading = "PLUGIN PREVIEW" if self.plugin_editor_preview else "PLUGIN EDITOR"
        self.text(heading, 14, "#dff9ff", True, (box.x + 24, box.y + 16))
        self.text(self._clip_text(title, 12, 540, True), 12, "#3fb6ff", True,
                  (box.x + 24, box.y + 40))
        mouse = pygame.mouse.get_pos()
        if self.plugin_editor_preview:
            add_r = self._plugin_editor_add_rect()
            add_hover = add_r.collidepoint(mouse)
            pygame.draw.rect(sc, "#17617f" if add_hover else "#10465f",
                             add_r, border_radius=4)
            pygame.draw.rect(sc, "#3fb6ff", add_r, 1, border_radius=4)
            self.text("ADD PLUGIN", 9, "#ffffff", True, center=add_r.center)
        test_r = self._plugin_editor_test_rect()
        test_hover = test_r.collidepoint(mouse)
        pygame.draw.rect(sc, "#123442" if test_hover else "#0a202b",
                         test_r, border_radius=4)
        pygame.draw.rect(sc, "#3fb6ff" if test_hover else "#2f657b",
                         test_r, 1, border_radius=4)
        self.text("TEST SOUND", 9, "#dff9ff", True, center=test_r.center)
        close = self._plugin_editor_close_rect()
        close_hover = close.collidepoint(mouse)
        pygame.draw.rect(sc, "#123442" if close_hover else "#0a202b",
                         close, border_radius=4)
        pygame.draw.rect(sc, "#3fb6ff" if close_hover else "#2f657b",
                         close, 1, border_radius=4)
        self.text("CLOSE", 9, "#dff9ff", True, center=close.center)
        pygame.draw.line(sc, "#123441",
                         (box.x + 24, box.y + 66), (box.right - 24, box.y + 66), 1)

        if not self.plugin_editor_params:
            self.text("This plugin exposes no automatable parameters.",
                      13, "#6f8b9b", True, (box.x + 24, box.y + 96))
            self.text("Its vendor interface has to be opened in the plugin's "
                      "own host application.", 11, "#5f8293", False,
                      (box.x + 24, box.y + 122))
            return

        for rect, track, position in self.plugin_editor_rows:
            param = self.plugin_editor_params[position]
            span = float(param["max"] - param["min"]) or 1.0
            ratio = (float(param["value"]) - param["min"]) / span
            ratio = max(0.0, min(1.0, ratio))
            self.text(param["name"], 12, "#dff9ff", True, (rect.x, rect.y + 6))
            self.text("#%d" % param["id"], 9, "#4f7385", False,
                      (rect.x, rect.y + 26))
            pygame.draw.rect(sc, "#123441", track, border_radius=3)
            filled = pygame.Rect(track.x, track.y, int(track.w * ratio),
                                 track.h)
            pygame.draw.rect(sc, "#3fb6ff", filled, border_radius=3)
            knob_x = track.x + int(track.w * ratio)
            pygame.draw.circle(sc, "#dff9ff", (knob_x, track.centery), 7)
            pygame.draw.circle(sc, "#3fb6ff", (knob_x, track.centery), 7, 2)
            self.text("%.2f" % param["value"], 13, "#dff9ff", True,
                      (track.right + 34, rect.y + 11))
            self.text("%.2f" % param["min"], 9, "#4f7385", False,
                      (track.x, rect.y + 28))
            self.text("%.2f" % param["max"], 9, "#4f7385", False,
                      (track.right, rect.y + 28), right=True)

        total = len(self.plugin_editor_params)
        if total > 9:
            self.text("%d PARAMETERS  ·  %d-%d" %
                      (total, self.plugin_editor_scroll + 1,
                       min(total, self.plugin_editor_scroll + 9)),
                      9, "#6f9aaa", True, (box.x + 24, box.bottom - 26))
        else:
            self.text("%d PARAMETERS" % total, 9, "#6f9aaa", True,
                      (box.x + 24, box.bottom - 26))
        self.text("Drag a slider to change the live plugin.  ESC closes.",
                  10, "#5f8293", False, (box.right - 24, box.bottom - 26),
                  right=True)

    # ------------------------------------------------------------------
    def draw(self):
        sc = self.screen
        sc.blit(self.bg, (0, 0))
        sc.blit(self.panel, (16, 16))
        content_right = KEY_X + self.key_w
        self.text("ARRANGER KEYBOARD", 15, "#d7dfeb", True, (40, 26))
        keys_x = 980 if self.sidebar_open else 1098
        self.text("%d KEYS  \u00b7  %s \u2013 %s" % (
                      KEY_HIGH - KEY_LOW, note_label(KEY_LOW),
                      note_label(KEY_HIGH - 1)),
                  10, "#6d788b", True, (keys_x, 30), right=True)

        sc.blit(self.lcd_img, (40, 58))
        mouse = pygame.mouse.get_pos()

        # Row 1: STYLE & VOICE selector cards
        style_card = self.name_hits["style"]
        for card in (style_card, self.name_hits["voice1"],
                     self.name_hits["voice2"]):
            hot = card.collidepoint(mouse) and self.list_overlay is None
            pygame.draw.rect(sc, "#9ec921" if hot else "#a8d922", card, border_radius=5)
            pygame.draw.rect(sc, "#2c5411" if hot else "#5f8a18", card, 1, border_radius=5)
        self.text("STYLE", 8, "#2c5411", True, (style_card.x + 10, style_card.y + 6))
        self.text(self._clip_text(self.view.get("style", ""), 15, style_card.w - 28, True),
                  15, COL_LCD_TX, True, (style_card.x + 10, style_card.y + 21))
        self.text("v", 9, "#2c5411", True, (style_card.right - 14, style_card.y + 26))

        self.voice_vol_rects = {}
        for slot, kind, key_name, value_key in (
                (1, "voice1", "voice", "voice"),
                (2, "voice2", "voice2", "voice2")):
            card = self.name_hits[kind]
            hot = card.collidepoint(mouse) and self.list_overlay is None
            pygame.draw.rect(sc, "#9ec921" if hot else "#a8d922", card,
                             border_radius=5)
            pygame.draw.rect(sc, "#2c5411" if hot else "#5f8a18", card, 1,
                             border_radius=5)
            self.text("VOICE %d" % slot, 8, "#2c5411", True,
                      (card.x + 8, card.y + 4))
            self.text(self._clip_text(self.view.get(key_name, ""), 13,
                                      card.w - 16, True),
                      13, COL_LCD_TX, True, (card.x + 8, card.y + 17))
            vol_rect = pygame.Rect(card.x + 8, card.y + 34, card.w - 44, 5)
            self.voice_vol_rects[slot] = vol_rect
            level = (self.engine.melody_volume if slot == 1
                     else self.engine.melody_volume2)
            pygame.draw.rect(sc, "#2c5411", vol_rect, border_radius=2)
            fw = int(round(vol_rect.w * level))
            if fw > 0:
                pygame.draw.rect(sc, "#0c2405",
                                 (vol_rect.x, vol_rect.y, max(2, fw),
                                  vol_rect.h), border_radius=2)
            kx = vol_rect.x + max(2, min(vol_rect.w - 2, fw))
            pygame.draw.circle(sc, "#ccf032", (kx, vol_rect.centery),
                               4 if vol_rect.inflate(0, 10).collidepoint(mouse)
                               else 3)
            self.text("%d%%" % int(round(level * 100)), 8, "#2c5411", True,
                      (card.right - 6, card.y + 31), right=True)
            cat = category_label(self.engine.voice_categories.get(
                value_key, DEFAULT_CATEGORY))
            self.text(cat[:11], 6, "#2c5411", True,
                      (card.right - 18, card.y + 5), right=True)
            self.text("v", 8, "#2c5411", True,
                      (card.right - 10, card.y + 4))
            ui_key = self.state.get(value_key, "")
            if ui_key.startswith(("vst3:", "au:")):
                urect = self.voice_ui_rects[slot]
                uh = urect.collidepoint(mouse)
                pygame.draw.rect(sc, "#173c0a" if uh else "#102c07", urect,
                                 border_radius=4)
                pygame.draw.rect(sc, "#0c2405", urect, 1, border_radius=4)
                self.text("UI", 7, "#ccf032", True, center=urect.center)

        # Row 2 Left: CHORD HERO CARD
        chord_card = pygame.Rect(52, 118, 260, 72)
        pygame.draw.rect(sc, "#a8d922", chord_card, border_radius=5)
        pygame.draw.rect(sc, "#5f8a18", chord_card, 1, border_radius=5)
        self.text("CHORD", 8, "#2c5411", True, (chord_card.x + 10, chord_card.y + 7))
        acmp_on = self.state["acmp"]
        acmp_pill = pygame.Rect(chord_card.x + 56, chord_card.y + 5, 68, 15)
        pygame.draw.rect(sc, "#173c0a" if acmp_on else "#9cc921", acmp_pill, border_radius=7)
        pygame.draw.rect(sc, "#0c2405" if acmp_on else "#4e7614", acmp_pill, 1, border_radius=7)
        pygame.draw.circle(sc, "#b8f238" if acmp_on else "#4e7614",
                           (acmp_pill.x + 8, acmp_pill.centery), 3)
        self.text(self.view.get("status", ""), 7,
                  "#ccf032" if acmp_on else "#2c5411", True,
                  (acmp_pill.x + 15, acmp_pill.y + 3))
        self.text(self.view.get("chord", "\u2013"), 40, "#0c2405", True,
                  (chord_card.x + 10, chord_card.y + 18))
        hint = self.view.get("hint", "")
        if hint:
            self.text(self._clip_text(hint, 9, chord_card.w - 20, True),
                      9, "#1f460b", True, (chord_card.x + 10, chord_card.bottom - 15))
        self._draw_lcd_toggles(sc)

        # Row 2 Right + Row 3: Global Params & 4-Part Mixer Strip
        self._draw_lcd_params(sc)

        # Row 4: Bottom Status, Beat LEDs & Section Badge
        pygame.draw.line(sc, "#5f8a18", (52, 256), (668, 256), 1)
        self._draw_mode_choices(sc)

        for i in range(4):
            bx = 352 + i * 22
            by = 276
            active_beat = self.state["running"] and self.state["beat"] == i
            if active_beat:
                halo = "#4e7614" if i == 0 else "#5f8a18"
                core = "#d95f00" if i == 0 else "#0c2405"
                pygame.draw.circle(sc, halo, (bx, by), 7)
                pygame.draw.circle(sc, core, (bx, by), 4)
            else:
                pygame.draw.circle(sc, "#74a31a", (bx, by), 4)

        sec_rect = pygame.Rect(566, 266, 102, 20)
        sec_active = self.state["running"]
        pygame.draw.rect(sc, "#173c0a" if sec_active else "#a3d420", sec_rect, border_radius=5)
        pygame.draw.rect(sc, "#0c2405" if sec_active else "#4e7614", sec_rect, 1, border_radius=5)
        self.text(self.view.get("section", "MAIN A"), 10,
                  "#ccf032" if sec_active else COL_LCD_TX, True,
                  sec_rect.center, center=True)

        # Right-hand Arranger Control Panel
        self.text("EFFECTS & MIXING", 10, "#7f8a9d", True, (700, 26))
        for knob in self.knobs:
            knob.draw(sc)
        self.text("ACCOMPANIMENT", 10, "#7f8a9d", True, (700, 128))
        self.text("SECTIONS", 10, "#7f8a9d", True, (700, 200))
        if self.notice_msg and time.time() < self.notice_until:
            self.text(self._clip_text(self.notice_msg, 9, 170, True),
                      9, "#ffb02e", True, (700, 282))
        self._draw_song_sidebar(sc)
        self._draw_sidebar_toggle(sc)
        for b in self.buttons:
            if b is self.btn_save_song and not self.sidebar_open:
                continue
            b.draw(sc)

        rec = self.record_rect
        rec_hover = rec.collidepoint(pygame.mouse.get_pos())
        active = self.recorder.armed or self.recorder.recording
        self.text("REC :", 8, COL_LCD_TX, True,
                  (rec.x - 44, rec.y + 5))
        outer = "#ff5b5b" if rec_hover else ("#d93b46" if active else "#b83945")
        pygame.draw.circle(sc, outer, rec.center, 10)
        pygame.draw.circle(sc, "#5a1620" if active else "#7a1e28",
                           rec.center, 7)
        if self.recorder.recording:
            pygame.draw.circle(sc, "#ff4d4f", rec.center, 4)
        elif self.recorder.armed:
            pygame.draw.circle(sc, "#ff9b9b", rec.center, 4)
        else:
            pygame.draw.circle(sc, "#ff4d4f", rec.center, 5)

        self.draw_keys(sc)

        split_x = int(round(KEY_X + self.ww * self.split_slot))
        pygame.draw.line(sc, COL_ORANGE, (split_x, 550), (split_x, 556), 2)
        self.text("CHORD ZONE  \u00b7  %s \u2013 %s" % (
                      note_label(KEY_LOW), note_label(SPLIT - 1)),
                  10, "#ffb347", True, ((KEY_X + split_x) // 2, 558),
                  center=True)
        self.text("MELODY  \u00b7  %s \u2013 %s" % (
                      note_label(SPLIT), note_label(KEY_HIGH - 1)),
                  10, "#8b95a6", True,
                  ((split_x + KEY_X + self.key_w) // 2, 558), center=True)

        self.text("Left hand %s\u2013%s plays chords; right hand %s\u2013%s plays the melody.  "
                  "Two-key: root + next key = minor, +4 major, +10 7th, +11 maj7, +5 sus4, +9 6th."
                  % (note_label(KEY_LOW), note_label(SPLIT - 1),
                     note_label(SPLIT), note_label(KEY_HIGH - 1)),
                  12, "#98a2b3", False, (42, 582))
        self.text("Single Finger: root with a black key at its left = minor, a white key = 7th, "
                  "both = m7.  Three or more keys are read as a fingered chord.",
                  12, "#98a2b3", False, (42, 607))
        self.text("Computer keys: Z\u2013M chord zone \u00b7 Q\u2013P melody \u00b7 Space start/stop.  "
                  "Switch MAIN A/B while playing to trigger a fill.",
                  12, "#98a2b3", False, (42, 632))
        self.text("Knobs & LCD values: drag vertically or scroll; click an LCD value to type.  "
                  "Sustain 0% cuts released notes, 100% rings out.",
                  11, "#98a2b3", False, (42, 658))

        pygame.draw.line(sc, "#2f3540", (40, 688), (content_right, 688))
        self.text("ARRANGER KEYBOARD  \u00b7  PYTHON EDITION", 9, "#525b6b",
                  True, (42, 700))
        self.text("SPLIT AT %s" % note_label(SPLIT), 9, "#525b6b", True,
                  (content_right - 2, 700), right=True)
        midi_cx = (KEY_X + content_right) // 2
        midi_surf = self.text(self.midi.status, 9, "#525b6b", True,
                              (midi_cx, 700), center=True)
        led = (midi_cx - midi_surf.get_width() // 2 - 12, 705)
        if self.midi.device is not None:
            pygame.draw.circle(sc, "#1d5c3e", led, 5)
            pygame.draw.circle(sc, "#45e07d", led, 3)
        else:
            pygame.draw.circle(sc, "#2a4a5a", led, 3, 1)
        if self.list_overlay is not None:
            self._draw_list_overlay(sc)
        if self.plugin_manager_open:
            self._draw_plugin_manager(sc)
        if self.plugin_editor_open:
            self._draw_plugin_editor(sc)
        if self.settings_open:
            self._draw_settings(sc)
        if self.style_editor_open:
            self.style_editor.draw(sc)
        if self.dialog is not None:
            self._draw_dialog(sc)

    def draw_keys(self, sc):
        x, y = KEY_X, KEY_Y
        for m, slot in self.white_notes:
            left = int(round(x + slot * self.ww))
            surf = self.key_surfs[m][1 if m in self.pressed else 0]
            sc.blit(surf, (left, y))
        for m, wi in self.black_notes:
            left = int(round(x + wi * self.ww - self.bw / 2.0))
            surf = self.key_surfs[m][1 if m in self.pressed else 0]
            sc.blit(surf, (left, y))

    @staticmethod
    def _activate_self():
        try:
            import AppKit
            AppKit.NSRunningApplication.currentApplication().activateWithOptions_(
                AppKit.NSApplicationActivateIgnoringOtherApps
            )
        except Exception:
            pass

    def _poll_plugins(self):
        poll_fn = getattr(self.synth, "poll_vst_events", None)
        if poll_fn is not None:
            try:
                closed_keys, errors = poll_fn()
            except Exception as exc:
                print("Plugin poll failed (%s)." % exc)
                return
            if closed_keys:
                self.active_button = None
                self.active_knob = None
                self.param_drag = None
                if self.mouse_note is not None:
                    self._key_release(self.mouse_note)
                    self.mouse_note = None
                for b in self.buttons:
                    b.pressed = False
                self._activate_self()
            for key, err in errors.items():
                if self.pending_preview_key == key:
                    self.pending_preview_key = None
                self._notify(err, 4.5)
        if self.pending_preview_key is not None:
            key = self.pending_preview_key
            if self.synth.instrument_ready(key):
                self.pending_preview_key = None
                preview_fn = getattr(self.synth, "preview_note", None)
                if preview_fn is not None:
                    preview_fn(key)

    # ------------------------------------------------------------------
    def loop(self):
        while self.running:
            now = pygame.time.get_ticks() / 1000.0
            for e in pygame.event.get():
                self._event(e)
            if (self.text_input_active
                    and hasattr(pygame.key, "set_text_input_rect")):
                input_rect = None
                if self.dialog is not None:
                    input_rect = self._dialog_rects().get("input")
                elif (self.style_editor_open and self.style_editor.popup_search_focus
                      and self.style_editor.popup is not None):
                    input_rect = self.style_editor.popup_search_rect
                elif self.plugin_manager_open and self.plugin_search_focus:
                    input_rect = self._plugin_search_rect()
                elif self.edit_param is not None:
                    input_rect = self.param_hitboxes.get(self.edit_param)
                if input_rect is not None:
                    pygame.key.set_text_input_rect(input_rect)
            self.midi.poll()
            self._poll_plugins()
            if self.recorder.recording and not self.engine.running:
                self._finish_record()
            pos = pygame.mouse.get_pos()
            for b in self.buttons:
                b.hover = b.rect.collidepoint(pos)
            for knob in self.knobs:
                knob.hover = knob.rect.collidepoint(pos)
            if now - self.last_ui >= 0.03:
                self._update_ui()
                self.last_ui = now
            self.draw()
            pygame.display.flip()
            self.clock.tick(60)
        self.close()

    def close(self):
        try:
            self.midi.close()
            self.engine.shutdown()
            self.synth.all_notes_off()
            self.synth.shutdown()
        finally:
            pygame.quit()


def main():
    shot = None
    for arg in sys.argv[1:]:
        if arg.startswith("--screenshot"):
            if "=" in arg:
                shot = arg.split("=", 1)[1]
            else:
                shot = "/tmp/arranger_preview.png"
    plugin_list = "--plugins" in sys.argv
    plugin_smoke = "--plugin-smoke" in sys.argv
    plugin_editor = "--plugin-editor" in sys.argv
    plugin_manager = "--plugin-manager" in sys.argv
    import_sty = next((arg.split("=", 1)[1] for arg in sys.argv[1:]
                       if arg.startswith("--import-sty=")), None)
    if (shot or plugin_list or plugin_smoke or plugin_editor
            or plugin_manager or import_sty):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    app = App()
    if import_sty:
        app._import_style_file(import_sty)
        if shot:
            app.draw()
            pygame.display.flip()
            pygame.image.save(app.screen, shot)
            print("saved", shot)
        else:
            print("IMPORTED %s" % app.engine.style["name"])
        app.close()
        return
    if plugin_manager:
        added_here = False
        entries = [entry for entry in app.synth.plugin_entries()
                   if entry["added"]]
        if not entries:
            entries = app.synth.plugin_entries()
            if entries:
                app.synth.add_instrument(entries[0]["key"])
                app.engine.refresh_voices()
                added_here = True
        app._open_plugin_manager()
        app.draw()
        pygame.display.flip()
        target = shot or "/tmp/arranger_plugin_manager.png"
        pygame.image.save(app.screen, target)
        print("saved", target)
        if added_here:
            app.synth.remove_instrument(entries[0]["key"])
        app.close()
        return
    if plugin_editor:
        entries = [entry for entry in app.synth.plugin_entries()
                   if entry["added"]]
        added_here = False
        if not entries:
            entries = app.synth.plugin_entries()
            if entries:
                app.synth.add_instrument(entries[0]["key"])
                app.engine.refresh_voices()
                entries = [entries[0]]
                added_here = True
        if entries:
            entry = entries[0]
            key = entry["key"]
            app.synth.ensure_instrument(key)
            deadline = time.time() + 8.0
            while (time.time() < deadline
                   and not app.synth.instrument_ready(key)):
                time.sleep(0.05)
            app._open_plugin_editor(key, entry["label"])
            params = app.plugin_editor_params
            print("PLUGIN_EDITOR %s | %d parameters" % (key, len(params)))
            for param in params[:6]:
                before = param["value"]
                app.synth.set_plugin_parameter(key, param["id"],
                                               param["min"] +
                                               (param["max"] - param["min"]) * 0.5)
                after = app.synth.plugin_parameter_value(key, param["id"])
                print("  PARAM %s id=%s range=%s..%s before=%s after=%s" %
                      (param["name"], param["id"], param["min"], param["max"],
                       before, after))
            app.draw()
            pygame.display.flip()
            target = shot or "/tmp/arranger_plugin_editor.png"
            pygame.image.save(app.screen, target)
            print("saved", target)
            if added_here:
                app.synth.remove_instrument(key)
        app.close()
        return
    if plugin_list or plugin_smoke:
        entries = app.synth.plugin_entries()
        for entry in entries:
            print("PLUGIN %s | %s | %s" %
                  (entry["key"], entry["label"],
                   "added" if entry["added"] else "available"))
        if plugin_smoke and entries:
            entry = next((entry for entry in entries
                          if entry["label"].startswith("FL Studio")),
                         entries[0])
            key = entry["key"]
            was_added = entry["added"]
            if not was_added:
                app.synth.add_instrument(key)
                app.engine.refresh_voices()
            try:
                app.engine.set_voice(key)
                deadline = time.time() + 8.0
                while (time.time() < deadline
                       and not app.synth.instrument_ready(key)):
                    time.sleep(0.05)
                ready = app.synth.instrument_ready(key)
                if ready:
                    app.synth.play_live(key, 60, 0.7)
                    time.sleep(0.2)
                    app.synth.stop_live(60)
                print("PLUGIN_SMOKE %s %s" %
                      (key, "ready" if ready else "failed"))
            finally:
                if not was_added:
                    app.synth.remove_instrument(key)
        app.close()
        return
    if shot:
        app.draw()
        pygame.display.flip()
        pygame.image.save(app.screen, shot)
        print("saved", shot)
        app.close()
        return
    app.loop()


if __name__ == "__main__":
    main()
