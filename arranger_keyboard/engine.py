"""Arranger engine: chord recognition, styles, sections and the step clock."""

import threading
import time

from builtin_instruments import BUILTIN_CHOICES
from core import (BLACK_PCS, CHORD_TYPES, KEY_LOW, NOTE_NAMES, SPLIT, STYLES,
                  TWO_KEY, VOICES, load_user_styles)
from drumsets import DEFAULT_DRUM_SET
from voices import (BUILTIN_CATEGORIES, CATEGORIES, CATEGORY_LABELS,
                    DEFAULT_CATEGORY, category_label)

NOTE_TRACKS = ("melody", "melody2", "phrase")


class Engine:
    def __init__(self, synth):
        self.synth = synth
        self.lock = threading.RLock()
        self.style_index = 0
        self._custom_style = None
        self.tempo = STYLES[0]["bpm"]
        self.melody_voice = "piano"
        self.melody_voice2 = "strings"
        self.voice_choices = []
        self.voice_labels = {}
        self.voice_categories = dict(BUILTIN_CATEGORIES)
        self.refresh_voices()
        self.transpose = 0
        self.balance = 50
        self.melody_volume = 1.0
        self.melody_volume2 = 0.0
        self.note_vols = dict((track, 1.0) for track in NOTE_TRACKS)
        self.comp_volume = 1.0
        self.pad_volume = 1.0
        self.bass_volume = 1.0
        self.live = {}
        self.mode = "s"                 # single finger only
        self.acmp = True
        self.sync = False
        self.harmony = False
        self.main = "A"
        self.sec = "A"
        self.pend = None
        self.waiting = None             # None | True | 'I'
        self.intro_left = 0
        self.ending_left = 0
        self.step = 0
        self.beat = -1
        self.crash_next = True
        self.chord = None               # (root pc, type)
        self.held = set()
        self.active = {}                # sustained style parts
        self.running = False
        self.next_t = 0.0
        self.alive = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ------------------------------------------------------------------
    @property
    def style(self):
        if self._custom_style is not None:
            return self._custom_style
        return STYLES[self.style_index]

    def voice_label(self, voice):
        return self.voice_labels.get(voice, voice)

    def voice_category_items(self):
        """Return ``[(key, label), ...]`` for the category menu."""
        return list(CATEGORIES)

    def voice_groups(self):
        """Return ``[(category_label, [(key, label), ...]), ...]``."""
        groups = []
        for key, label in CATEGORIES:
            items = [(voice, name) for voice, name in self.voice_choices
                     if self.voice_categories.get(voice, DEFAULT_CATEGORY) == key]
            if items:
                groups.append((label, items))
        # Any voice with a stale/unknown category still needs to be visible.
        known = set(k for k, _ in CATEGORIES)
        extra = [(voice, name) for voice, name in self.voice_choices
                 if self.voice_categories.get(voice, DEFAULT_CATEGORY)
                 not in known]
        if extra:
            groups.append((CATEGORY_LABELS[DEFAULT_CATEGORY], extra))
        return groups

    def grouped_choices(self):
        """Flat ``(label, value)`` list with non-selectable category headers."""
        items = []
        for label, voices in self.voice_groups():
            items.append((label, None))
            items.extend((name, voice) for voice, name in voices)
        return items

    def refresh_voices(self):
        plugins = []
        refresh = getattr(self.synth, "refresh_instruments", None)
        try:
            if refresh is not None:
                plugins = refresh()
            else:
                plugins = self.synth.available_instruments()
        except Exception:
            plugins = []
        with self.lock:
            self.voice_choices = list(VOICES) + list(BUILTIN_CHOICES) \
                + list(plugins)
            self.voice_labels = dict(self.voice_choices)
            self.voice_categories = dict(BUILTIN_CATEGORIES)
            category_fn = getattr(self.synth, "plugin_category", None)
            for key, _label in plugins:
                category = DEFAULT_CATEGORY
                if category_fn is not None:
                    try:
                        category = category_fn(key)
                    except Exception:
                        pass
                self.voice_categories[key] = category
            if self.melody_voice not in self.voice_labels:
                self.melody_voice = "piano"
            if self.melody_voice2 not in self.voice_labels:
                self.melody_voice2 = "strings"

    def detect(self, notes):
        a = sorted(notes)
        n = len(a)
        if n == 0:
            return None
        if n == 1:
            return (a[0] % 12, "M")
        # 1) Single-finger neighbour-key detection (C + Bb = Cm, C + B = C7, C + Bb + B = Cm7)
        root = a[-1]
        lower = [k for k in a if k < root]
        if not lower:
            return (root % 12, "M")
        def nearest_left(note, is_black):
            for i in range(1, 13):
                cand = note - i
                pc = cand % 12
                if is_black:
                    if pc in BLACK_PCS:
                        return cand
                else:
                    if pc not in BLACK_PCS:
                        return cand
            return None
        nb = nearest_left(root, True)
        nw = nearest_left(root, False)
        lower_set = set(lower)
        if lower_set == {nb}:
            return (root % 12, "m")
        if lower_set == {nw}:
            return (root % 12, "7")
        if lower_set == {nw, nb}:
            return (root % 12, "m7")

        # 2) Fingered chord matching for 3+ keys (triads, 7ths, sus, dim, aug, 6th)
        if n >= 3:
            pcs = sorted({k % 12 for k in a})
            for cand_root in [k % 12 for k in a]:
                rel = tuple(sorted((p - cand_root) % 12 for p in pcs))
                for name, (_, iv) in CHORD_TYPES.items():
                    if tuple(iv) == rel:
                        return (cand_root, name)

        # 3) Two-key interval detection (root on left + interval on right)
        if n == 2:
            diff = (a[1] - a[0]) % 12
            if diff == 3:
                return (a[0] % 12, "m")
            if diff in TWO_KEY:
                return (a[0] % 12, TWO_KEY[diff])

        # Fallback heuristic
        bk = any((k % 12) in BLACK_PCS for k in lower)
        wk = any((k % 12) not in BLACK_PCS for k in lower)
        t = "m7" if (bk and wk) else "m" if bk else "7" if wk else "M"
        return (root % 12, t)

    def chord_label(self):
        """Display the chord family as played (C, Cm, C7 ...).

        Transpose only changes the sounding pitch; it never changes the name
        shown on the LCD, so a C chord stays "C" at every transpose setting.
        """
        if not self.chord:
            return "\u2013"
        root, typ = self.chord
        return NOTE_NAMES[root % 12] + CHORD_TYPES[typ][0]

    # ------------------------------------------------------------------
    def note_on(self, midi, velocity=0.5):
        with self.lock:
            if KEY_LOW <= midi < SPLIT and self.acmp:
                old = self.chord
                self.held.add(midi)
                self.chord = self.detect(self.held)
                if old != self.chord:
                    self._revoice()
                if self.waiting:
                    self._start(self.waiting == "I")
                return "chord"
            if midi < SPLIT:
                layers = (("piano", 1.0),)
            else:
                layers = ((self.melody_voice, self.melody_volume),
                          (self.melody_voice2, self.melody_volume2))
            notes = [midi + self.transpose]
            if self.harmony and midi >= SPLIT:
                notes.append(midi + self.transpose + 7)
            gain = self._voice_gain()
            playing = []
            if gain > 0.0:
                for layer, (voice, level) in enumerate(layers):
                    if level <= 0.0:
                        continue
                    for i, out in enumerate(notes):
                        vel = velocity * level * (0.62 if i else 1.0)
                        self.synth.play_live(
                            voice, out, self._gain_velocity(vel, gain),
                            layer=layer)
                        playing.append((out, layer))
            self.live[midi] = playing
            return "note"

    def note_off(self, midi):
        """Key released: the sustain knob controls how long it keeps ringing."""
        with self.lock:
            self.held.discard(midi)
            outs = self.live.pop(midi, None)
            if outs is not None:
                for out, layer in outs:
                    self.synth.stop_live(out, layer=layer)

    def release_note(self, midi):
        """Sustain pedal lifted: the note fades with the voice's own decay."""
        with self.lock:
            outs = self.live.pop(midi, None)
            if outs is not None:
                for out, layer in outs:
                    self.synth.release_live(out, layer=layer)

    def panic_note(self, midi):
        """Stop a note immediately, ignoring the sustain knob."""
        with self.lock:
            outs = self.live.pop(midi, None)
            if outs is not None:
                for out, layer in outs:
                    self.synth.panic_live(out, layer=layer)

    # ------------------------------------------------------------------
    def _bars(self, key):
        try:
            return max(1, min(8, int(self.style.get(key, 1))))
        except (TypeError, ValueError):
            return 1

    def _bass_voice(self):
        return self.style.get("bass_voice") or "bass"

    def _start(self, intro):
        self.sec = "I" if intro else self.main
        self.intro_left = self._bars("intro_bars")
        self.step = 0
        self.pend = None
        self.next_t = time.perf_counter() + 0.08
        self.running = True
        self.waiting = None
        self.beat = 0
        self.crash_next = True

    def start_button(self):
        with self.lock:
            if self.running:
                self._stop()
            elif self.waiting:
                self.waiting = None
            elif self.sync and self.acmp and not self.held:
                self.waiting = True
            else:
                self._start(False)

    def _stop(self):
        self.running = False
        self.waiting = None
        self.sec = self.main
        self.pend = None
        self.step = 0
        self.beat = -1
        self._silence_active()

    def stop(self):
        with self.lock:
            self._stop()

    def intro_button(self):
        with self.lock:
            if self.running:
                self.pend = "I"
            elif self.sync and self.acmp and not self.held:
                self.waiting = "I"
            else:
                self._start(True)

    def main_button(self, section):
        with self.lock:
            if self.running:
                self.pend = section
            else:
                self.main = section

    def ending_button(self):
        with self.lock:
            if self.running:
                self.pend = "E"

    def fill_button(self):
        with self.lock:
            if self.running:
                self.pend = self.sec if self.sec in ("A", "B") else self.main

    # ------------------------------------------------------------------
    def toggle_acmp(self):
        with self.lock:
            self.acmp = not self.acmp

    def toggle_sync(self):
        with self.lock:
            self.sync = not self.sync
            if not self.sync and not self.running:
                self.waiting = None

    def select_style(self, index):
        with self.lock:
            index = max(0, min(len(STYLES) - 1, int(index)))
            self._silence_active()
            self.style_index = index
            self._custom_style = None
            if self.running:
                self.crash_next = True
            self.tempo = STYLES[index]["bpm"]
            if self.step >= STYLES[index]["len"]:
                self.step = 0
            self._apply_drum_set()
            self._apply_note_vols()
            self._preload_voices()

    def _apply_drum_set(self):
        """Tell the synth which drum set the current style uses."""
        setter = getattr(self.synth, "set_drum_set", None)
        if setter is not None:
            key = self.style.get("drum_kit", DEFAULT_DRUM_SET)
            try:
                setter(key)
            except Exception:
                pass
        samples = getattr(self.synth, "set_drum_samples", None)
        if samples is not None:
            try:
                samples(self.style.get("drum_samples") or {})
            except Exception:
                pass
        sources = getattr(self.synth, "set_drum_sources", None)
        if sources is not None:
            try:
                sources(self.style.get("drum_sources") or {})
            except Exception:
                pass

    def _preload_voices(self):
        """Start plugin instruments a style uses before they are needed."""
        ensure = getattr(self.synth, "ensure_instrument", None)
        if ensure is None:
            return
        style = self.style
        for voice in (style.get("comp_voice"), style.get("bass_voice"),
                      style.get("pad_voice"), style.get("note_voice"),
                      style.get("melody_voice"), style.get("melody2_voice"),
                      style.get("phrase_voice")):
            if voice:
                try:
                    ensure(voice)
                except Exception:
                    pass

    def update_style_dict(self, style_dict):
        """Swap the pattern data of the running style without a restart.

        Used by the style editor so every edit can be heard immediately.
        """
        with self.lock:
            self._custom_style = style_dict
            if self.step >= style_dict.get("len", 16):
                self.step = 0
        self._apply_drum_set()
        self._apply_note_vols()
        self._preload_voices()

    def play_now(self, intro=False):
        """Start the style immediately, ignoring SYNC START."""
        with self.lock:
            if not self.running:
                self._start(intro)

    def audition_chord(self):
        """Give the style a chord to play when no key is held."""
        with self.lock:
            if self.chord is None:
                self.chord = (0, "M")

    def select_style_dict(self, style_dict):
        with self.lock:
            self._silence_active()
            self._custom_style = style_dict
            self.style_index = 0
            if self.running:
                self.crash_next = True
            self.tempo = style_dict.get("bpm", 120)
            if self.step >= style_dict.get("len", 16):
                self.step = 0
            self._apply_drum_set()
            self._apply_note_vols()
            self._preload_voices()

    def restore(self, data):
        """Apply a saved song snapshot without starting playback."""
        with self.lock:
            self._stop()
            for outs in self.live.values():
                for out, layer in outs:
                    self.synth.panic_live(out, layer=layer)
            self.live.clear()

            index = data.get("style_index", 0)
            name = data.get("style_name")
            matched_custom = None
            if name:
                found_builtin = False
                for i, style in enumerate(STYLES):
                    if style["name"] == name:
                        index = i
                        found_builtin = True
                        break
                if not found_builtin:
                    for ustyle in load_user_styles():
                        if ustyle.get("name") == name:
                            matched_custom = ustyle
                            break
            try:
                index = int(index)
            except (TypeError, ValueError):
                index = 0
            self.style_index = max(0, min(len(STYLES) - 1, index))
            self._custom_style = matched_custom
            self._apply_drum_set()
            self._apply_note_vols()

            try:
                self.tempo = max(50, min(200, int(data.get("tempo",
                                                            self.style.get("bpm", self.tempo)))))
            except (TypeError, ValueError):
                self.tempo = self.style.get("bpm", 120)

            voice = data.get("voice")
            if voice in self.voice_labels:
                self.melody_voice = voice
            voice2 = data.get("voice2")
            if voice2 in self.voice_labels:
                self.melody_voice2 = voice2
            try:
                self.melody_volume2 = max(0.0, min(1.0,
                    float(data.get("melody2_volume", 0.0))))
            except (TypeError, ValueError):
                self.melody_volume2 = 0.0

            try:
                self.transpose = max(-12, min(12, int(data.get("transpose", 0))))
            except (TypeError, ValueError):
                self.transpose = 0
            try:
                self.balance = max(0, min(100, int(data.get("balance", 50))))
            except (TypeError, ValueError):
                self.balance = 50

            self.mode = data.get("mode") if data.get("mode") in ("s",) else "s"
            self.acmp = bool(data.get("acmp", True))
            self.sync = bool(data.get("sync", False))
            self.harmony = bool(data.get("harmony", False))
            main = data.get("main")
            self.main = main if main in ("A", "B") else "A"
            self.sec = self.main
            self.chord = None
            chord = data.get("chord")
            if isinstance(chord, (list, tuple)) and len(chord) == 2:
                root, typ = chord
                try:
                    root = int(root) % 12
                except (TypeError, ValueError):
                    root = None
                if root is not None and typ in CHORD_TYPES:
                    self.chord = (root, typ)
            self.held.clear()
            self.step = 0
            self.beat = -1
            self.crash_next = True

    def set_tempo(self, value):
        with self.lock:
            self.tempo = max(50, min(200, int(round(value))))

    def set_voice(self, voice, slot=1):
        with self.lock:
            if voice not in self.voice_labels:
                return
            if slot == 2:
                self.melody_voice2 = voice
            else:
                self.melody_voice = voice
            ensure = getattr(self.synth, "ensure_instrument", None)
            if ensure is not None:
                ensure(voice)

    def set_harmony(self, on):
        with self.lock:
            self.harmony = bool(on)

    def set_transpose(self, value):
        with self.lock:
            self.transpose = max(-12, min(12, int(round(value))))

    def set_balance(self, value):
        with self.lock:
            self.balance = max(0, min(100, int(round(value))))

    def set_melody_volume(self, value, slot=1):
        with self.lock:
            value = max(0.0, min(1.0, float(value)))
            if slot == 2:
                self.melody_volume2 = value
            else:
                self.melody_volume = value

    def set_note_track_volume(self, track, value):
        if track not in NOTE_TRACKS:
            return
        with self.lock:
            self.note_vols[track] = max(0.0, min(1.0, float(value)))

    def _apply_note_vols(self):
        raw = self.style.get("note_vols") or {}
        for track in NOTE_TRACKS:
            try:
                value = max(0.0, min(1.0, float(raw.get(track, 1.0))))
            except (TypeError, ValueError):
                value = 1.0
            self.note_vols[track] = value

    def set_comp_volume(self, value):
        with self.lock:
            self.comp_volume = max(0.0, min(1.0, float(value)))

    def set_pad_volume(self, value):
        with self.lock:
            self.pad_volume = max(0.0, min(1.0, float(value)))

    def set_bass_volume(self, value):
        with self.lock:
            self.bass_volume = max(0.0, min(1.0, float(value)))

    def _voice_gain(self):
        return min(1.0, self.balance / 50.0)

    def _style_gain(self):
        return min(1.0, (100 - self.balance) / 50.0)

    @staticmethod
    def _gain_velocity(velocity, gain):
        if gain >= 0.999:
            return velocity
        return max(0.0, min(1.0, velocity * (gain ** (1.0 / 0.65))))

    def _drum(self, name, vel=1.0, open_=False):
        if vel <= 0.0:
            return
        if name == "hat":
            vel *= 0.65
        elif name == "openhat":
            vel *= 0.5
        gain = self._style_gain()
        if gain > 0.0:
            self.synth.play_drum(
                name, self._gain_velocity(vel, gain), open_)

    @staticmethod
    def _drum_vol(style, pattern, dk, legacy_key=None):
        vols = style.get("drum_vols")
        if isinstance(vols, dict) and dk in vols:
            try:
                return max(0.0, min(1.0, float(vols[dk])))
            except (TypeError, ValueError):
                pass
        if legacy_key is not None:
            val = pattern.get(legacy_key, style.get(legacy_key, 1.0))
            try:
                return max(0.0, min(1.0, float(val)))
            except (TypeError, ValueError):
                pass
        return 1.0

    def set_mode(self, mode):
        with self.lock:
            old = self.chord
            self.mode = mode
            if self.held:
                self.chord = self.detect(self.held)
                if old != self.chord:
                    self._revoice()

    # ------------------------------------------------------------------
    def state(self):
        with self.lock:
            return {
                "style": self.style_index,
                "style_name": self.style["name"],
                "tempo": self.tempo,
                "transpose": self.transpose,
                "running": self.running,
                "waiting": self.waiting,
                "main": self.main,
                "sec": self.sec,
                "pend": self.pend,
                "beat": self.beat if self.running else -1,
                "chord": self.chord,
                "chord_label": self.chord_label(),
                "acmp": self.acmp,
                "sync": self.sync,
                "mode": self.mode,
                "voice": self.melody_voice,
                "voice_label": self.voice_label(self.melody_voice),
                "voice2": self.melody_voice2,
                "voice2_label": self.voice_label(self.melody_voice2),
                "harmony": self.harmony,
                "balance": self.balance,
                "melody_volume": self.melody_volume,
                "melody2_volume": self.melody_volume2,
                "comp_volume": self.comp_volume,
                "pad_volume": self.pad_volume,
                "bass_volume": self.bass_volume,
                "held": set(self.held),
            }

    # ------------------------------------------------------------------
    def _loop(self):
        while self.alive:
            if not self.running:
                time.sleep(0.01)
                continue
            now = time.perf_counter()
            if now + 0.001 < self.next_t:
                time.sleep(min(0.004, max(0.001, self.next_t - now)))
                continue
            with self.lock:
                if not self.running:
                    continue
                s = self.step
                self._play_step(s)
                if s % 4 == 0:
                    self.beat = s // 4
                step_dur = 60.0 / self.tempo / 4.0
                self.next_t += step_dur
                self.step = s + 1
                if self.step >= self.style["len"]:
                    self.step = 0
                    self._bar_end()
                now2 = time.perf_counter()
                if self.next_t < now2 - 0.05:
                    self.next_t = now2 + step_dur

    def _bar_end(self):
        if self.sec == "E":
            self.ending_left -= 1
            if self.ending_left <= 0:
                self._stop()
            return
        if self.sec == "I":
            self.intro_left -= 1
            if self.intro_left <= 0:
                self.sec = self.main
                self.crash_next = True
        if self.pend:
            self.sec = self.pend
            if self.sec in ("A", "B"):
                self.main = self.sec
            if self.sec == "I":
                self.intro_left = self._bars("intro_bars")
            if self.sec == "E":
                self.ending_left = self._bars("ending_bars")
            self.pend = None
            self.crash_next = True

    # ------------------------------------------------------------------
    @staticmethod
    def _on(pattern, s):
        return bool(pattern) and s < len(pattern) and pattern[s] == "x"

    def _mark_active(self, part, voice, offset, vel, dur):
        self.active[part] = {
            "voice": voice, "offset": offset, "vel": vel,
            "end_t": time.perf_counter() + max(0.05, dur),
        }

    def _revoice(self):
        if not self.running or not self.acmp or not self.chord:
            return
        now = time.perf_counter()
        jobs = []
        for part in ("bass", "comp", "pad") + NOTE_TRACKS:
            item = self.active.get(part)
            if not item:
                continue
            remaining = item["end_t"] - now
            if remaining <= 0.06:
                self.active.pop(part, None)
                continue
            jobs.append((part, dict(item), remaining))
        if not jobs:
            return
        stop_timed = getattr(self.synth, "stop_timed", None)
        if stop_timed is not None:
            for voice in {item["voice"] for _, item, _ in jobs}:
                stop_timed(voice)
        for part, item, remaining in jobs:
            if part == "bass":
                offset = item["offset"]
                if isinstance(offset, int) and offset >= 24:
                    self._play_bass_midi(offset, remaining, vel=item["vel"], vol_mult=self.bass_volume)
                else:
                    self._bass(self.chord, offset, remaining, item["vel"], vol_mult=self.bass_volume)
            elif part in NOTE_TRACKS:
                self._play_note_track(item["offset"], remaining, item["voice"],
                                      item["vel"],
                                      vol_mult=(self.comp_volume
                                                * self.note_vols[part]))
            else:
                vol_mult = self.comp_volume if part == "comp" else self.pad_volume
                self._comp(self.chord, remaining, item["voice"],
                           item["vel"], vol_mult=vol_mult)
            item["end_t"] = now + remaining
            self.active[part] = item

    def _silence_active(self):
        voices = {item["voice"] for item in self.active.values()}
        self.active.clear()
        stop_timed = getattr(self.synth, "stop_timed", None)
        if stop_timed is not None:
            for voice in voices:
                stop_timed(voice)

    def _play_step(self, s):
        S = self.style
        L = S["len"]
        sp = 60.0 / self.tempo / 4.0
        intro_pat = S.get("intro") or {}
        fill_pat = S.get("fill") or {}
        ending_pat = S.get("ending") or {}

        part_keys = ["kick", "snare", "rim", "hat", "open", "crash",
                     "comp", "bass"] + list(NOTE_TRACKS)

        def has_pat(pat):
            return bool(pat and any(pat.get(k) for k in part_keys))

        try:
            fill_len = int(S.get("fill_len", 4))
        except (TypeError, ValueError):
            fill_len = 4
        fill_len = max(1, min(L, fill_len)) if has_pat(fill_pat) else 4
        fill = bool(self.pend and self.pend != "I"
                    and self.sec not in ("E", "I") and s >= L - fill_len)
        fill_parts = bool(fill and (fill_pat.get("bass")
                                    or ("x" in (fill_pat.get("comp") or ""))
                                    or any(fill_pat.get(k) for k in NOTE_TRACKS)))

        # Ending with pattern support
        if self.sec == "E" and not has_pat(ending_pat):
            if s == 0:
                self._drum("kick", 1.0 * self._drum_vol(S, S, "kick"))
                self._drum("snare", 1.0 * self._drum_vol(S, S, "snare", "snare_vel"))
                self._drum("crash", 0.9 * self._drum_vol(S, S, "crash"))
                self._drum("openhat", 1.0 * self._drum_vol(S, S, "open"), True)
                if self.acmp and self.chord:
                    bdur = sp * L * 0.8
                    cdur = sp * L * 0.9
                    self._bass(self.chord, 0, bdur, vol_mult=self.bass_volume)
                    self._comp(self.chord, cdur, vol_mult=self.comp_volume)
                    self._mark_active("bass", self._bass_voice(), 0, 0.5, bdur)
                    self._mark_active("comp", self.style["comp_voice"], 0, self.style.get("comp_vel", 0.14), cdur)
            return

        # Base pattern
        P = dict(S)
        if self.sec == "B" and "B" in S:
            P.update(S["B"])

        intro_generated = self.sec == "I" and not has_pat(intro_pat)
        fill_generated = fill and not has_pat(fill_pat)

        if self.sec == "I" and not intro_generated:
            P = {**S, **intro_pat}
        if fill and not fill_generated:
            P = {**P, **fill_pat}
        if self.sec == "E" and has_pat(ending_pat):
            P = {**S, **ending_pat}

        v_kick = self._drum_vol(S, P, "kick")
        v_snare = self._drum_vol(S, P, "snare", "snare_vel")
        v_rim = self._drum_vol(S, P, "rim", "rim_vel")
        v_hat = self._drum_vol(S, P, "hat")
        v_open = self._drum_vol(S, P, "open")
        v_crash = self._drum_vol(S, P, "crash")

        crashed = False
        if s == 0:
            if self.crash_next:
                self._drum("crash", 1.0 * v_crash)
                self.crash_next = False
                crashed = True

        if self.sec == "I" and intro_generated:
            if s % 4 == 0:
                self._drum("kick", 1.0 * v_kick)
            if s % 2 == 0:
                self._drum("openhat", (1.0 if s % 4 == 0 else 0.5) * v_open, True)
        elif fill and fill_generated:
            if s == L - 4:
                self._drum("kick", 1.0 * v_kick)
            self._drum("snare", (0.5 + 0.12 * (s - (L - 4))) * v_snare)
            if s == L - 1:
                self._drum("openhat", 0.8 * v_open, True)
        else:
            if self._on(P.get("kick"), s):
                self._drum("kick", 1.0 * v_kick)
            if self._on(P.get("snare"), s):
                self._drum("snare", v_snare)
            if self._on(P.get("rim"), s):
                self._drum("rim", v_rim)
            if self._on(P.get("hat"), s):
                self._drum("hat", (0.45 if s % 4 else 0.9) * v_hat, False)
            if self._on(P.get("open"), s):
                self._drum("openhat", 0.8 * v_open, True)
            if not crashed and self._on(P.get("crash"), s):
                self._drum("crash", 0.9 * v_crash)

        if self.acmp and self.chord and (not fill or fill_parts):
            for bass_entry in P.get("bass", ()):
                # support [pos, midi/length?, dur] or [pos, note, length, fade_in, fade_out]
                if len(bass_entry) < 3:
                    continue
                pos, note_or_off = bass_entry[0], bass_entry[1]
                if pos != s:
                    continue
                # determine if entry uses midi note or offset
                # midi notes are >= 24 typical bass range; offsets are small ints or 'T'
                midi_note = None
                fade_in = 0
                fade_out = 0
                if len(bass_entry) >= 3:
                    # check if third element is length or dur
                    # For pattern playback we need dur for this step; original format is [pos, offset, dur]
                    # New editor format is [pos, midi, length, fade_in, fade_out] where length is steps
                    # We'll treat note as midi if >= 24 else offset
                    if isinstance(note_or_off, int) and note_or_off >= 24:
                        midi_note = note_or_off
                        dur_steps = bass_entry[2] if len(bass_entry) > 2 else 1
                        fade_in = bass_entry[3] if len(bass_entry) > 3 else 0
                        fade_out = bass_entry[4] if len(bass_entry) > 4 else 0
                    else:
                        # legacy offset format
                        offset = note_or_off
                        dur_steps = bass_entry[2] if len(bass_entry) > 2 else 1
                        midi_note = None
                        fade_in = 0
                        fade_out = 0
                else:
                    continue
                bdur = dur_steps * sp
                # default to 0.05 if very short
                bdur = max(0.05, bdur)
                note_vel = self._note_velocity(bass_entry)
                bass_vel = 0.5 * note_vel
                if midi_note is not None:
                    self._play_bass_midi(midi_note, bdur, fade_in, fade_out,
                                         vel=bass_vel,
                                         vol_mult=self.bass_volume)
                    self._mark_active("bass", self._bass_voice(), midi_note,
                                      bass_vel, bdur)
                else:
                    self._bass(self.chord, offset, bdur, vel=bass_vel,
                               vol_mult=self.bass_volume)
                    self._mark_active("bass", self._bass_voice(), offset,
                                      bass_vel, bdur)
            if self._on(P.get("comp"), s):
                voice = P.get("comp_voice", S["comp_voice"])
                vel = P.get("comp_vel", S.get("comp_vel", 0.14))
                cdur = P.get("comp_len", S["comp_len"]) * sp
                self._comp(self.chord, cdur, voice, vel, vol_mult=self.comp_volume)
                self._mark_active("comp", voice, 0, vel, cdur)
                fade = P.get("comp_fade")
                if fade:
                    start, end = fade
                    self.synth.fade_voice(
                        voice, max(0.0, (start - s) * sp),
                        max(0.01, (end - start) * sp))
            if self._on(P.get("pad"), s):
                voice = P.get("pad_voice", S.get("pad_voice", "strings"))
                dur = P.get("pad_len", S.get("pad_len", S["comp_len"])) * sp
                vel = P.get("pad_vel", S.get("pad_vel", 0.09))
                self._comp(self.chord, dur, voice, vel, vol_mult=self.pad_volume)
                self._mark_active("pad", voice, 0, vel, dur)
            for track in NOTE_TRACKS:
                voice = P.get(track + "_voice",
                              S.get(track + "_voice", "piano"))
                vel = P.get(track + "_vel", S.get(track + "_vel", 0.22))
                for entry in P.get(track, ()):
                    if len(entry) < 3 or entry[0] != s:
                        continue
                    ndur = max(0.05, float(entry[2]) * sp)
                    note = entry[1]
                    if not isinstance(note, int):
                        continue
                    note_vel = self._note_velocity(entry)
                    play_vel = vel * note_vel
                    self._play_note_track(note, ndur, voice, play_vel,
                                          vol_mult=(self.comp_volume
                                                    * self.note_vols[track]))
                    self._mark_active(track, voice, note, play_vel, ndur)
            for pos, degree, dur in P.get("piano_notes", ()):
                if pos == s:
                    voice = P.get("note_voice", S.get("note_voice", "piano"))
                    vel = P.get("note_vel", S.get("note_vel", 0.22))
                    self._piano_note(self.chord, degree, dur * sp,
                                     voice, vel)

    @staticmethod
    def _map_c_pattern_note(midi_note, chord):
        """Transpose a pattern note written in C (C2 = 36) to follow ``chord``."""
        root, typ = chord
        iv = CHORD_TYPES[typ][1]
        octaves, deg = divmod(int(midi_note) - 36, 12)
        if deg == 0:
            mapped = 0
        elif deg == 4:
            mapped = iv[1] if len(iv) > 1 else 4
        elif deg == 3:
            mapped = 3 if 3 in iv else (iv[1] if len(iv) > 1 else 3)
        elif deg == 7:
            mapped = iv[2] if len(iv) > 2 else 7
        elif deg in (10, 11):
            if len(iv) > 3 and iv[3] in (10, 11):
                mapped = iv[3]
            elif deg == 11 and 10 in iv:
                mapped = 10
            else:
                mapped = deg
        elif deg == 9:
            mapped = iv[3] if (len(iv) > 3 and iv[3] == 9) else 9
        else:
            mapped = deg
        return 28 + ((root - 28) % 12) + octaves * 12 + mapped

    def _play_bass_midi(self, midi_note, dur, fade_in=0, fade_out=0, vel=0.5, vol_mult=1.0):
        # Simulate fade with velocity ramps by splitting duration into attack/sustain/release
        gain = self._style_gain()
        if gain <= 0.0 or vol_mult <= 0.0:
            return
        # Pattern notes are written in C (C2 = 36 = chord root); move them to
        # the chord (root + quality) that is being played.
        if self.chord:
            midi_note = self._map_c_pattern_note(midi_note, self.chord)
        midi_note = midi_note + self.transpose
        vel = self._gain_velocity(vel, gain) * vol_mult
        if vel <= 0.0:
            return
        # Simple velocity ramp simulation
        # If fade_in or fade_out >0, reduce average velocity slightly
        # More accurate simulation would schedule segments; keep simple for now
        if fade_in > 0 or fade_out > 0:
            # Scale velocity by a factor based on fade lengths
            # Assume fade steps are in 16th notes
            fade_factor = 1.0 - 0.3 * (fade_in + fade_out) / max(1, (dur * 4 * self.tempo / 60)) if dur > 0 else 1.0
            vel = max(0.05, min(1.0, vel * max(0.3, fade_factor)))
        self.synth.play(self._bass_voice(), midi_note, max(0.05, dur), vel)

    def _bass(self, chord, offset, dur, vel=0.5, vol_mult=1.0):
        root, typ = chord
        iv = CHORD_TYPES[typ][1]
        off = iv[1] if offset == "T" else offset
        midi = 28 + ((root - 28) % 12) + off + self.transpose
        gain = self._style_gain()
        if gain > 0.0 and vol_mult > 0.0:
            out_vel = self._gain_velocity(vel, gain) * vol_mult
            if out_vel > 0.0:
                self.synth.play(
                    self._bass_voice(), midi, max(0.05, dur), out_vel)

    @staticmethod
    def _note_velocity(entry):
        if len(entry) < 6:
            return 1.0
        try:
            return max(0.0, min(2.0, float(entry[5])))
        except (TypeError, ValueError):
            return 1.0

    def _play_note_track(self, midi_note, dur, voice="piano", vel=0.22,
                         vol_mult=1.0):
        """Play a style note written in C (C2 = 36) against the current chord."""
        gain = self._style_gain()
        if gain <= 0.0 or vol_mult <= 0.0 or float(vel) <= 0.0:
            return
        note = midi_note
        if self.chord:
            note = self._map_c_pattern_note(note, self.chord)
        note += self.transpose
        out_vel = self._gain_velocity(vel, gain) * vol_mult
        if out_vel > 0.0:
            self.synth.play(voice, note, max(0.05, dur), out_vel)

    def _piano_note(self, chord, degree, dur, voice="piano", vel=0.22):
        root, typ = chord
        iv = CHORD_TYPES[typ][1]
        octave, idx = divmod(degree, len(iv))
        midi = 60 + ((root - 60) % 12) + iv[idx] + 12 * octave
        midi += self.transpose
        gain = self._style_gain()
        if gain > 0.0 and self.comp_volume > 0.0:
            out_vel = self._gain_velocity(vel, gain) * self.comp_volume
            if out_vel > 0.0:
                self.synth.play(voice, midi, max(0.05, dur), out_vel)

    def _comp(self, chord, dur, voice=None, vel=0.14, vol_mult=1.0):
        root, typ = chord
        gain = self._style_gain()
        if gain <= 0.0 or vol_mult <= 0.0:
            return
        vel = self._gain_velocity(vel, gain) * vol_mult
        if vel <= 0.0:
            return
        voice = voice or self.style["comp_voice"]
        for iv in CHORD_TYPES[typ][1]:
            midi = 55 + ((root + iv - 55) % 12) + self.transpose
            self.synth.play(voice, midi, max(0.05, dur), vel)

    def shutdown(self):
        self.alive = False
        self.running = False
        self.thread.join(timeout=0.5)
