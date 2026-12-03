"""Record a live performance to a MIDI file."""

import time
from datetime import datetime
from pathlib import Path

from core import NOTE_NAMES

TICKS_PER_BEAT = 480
OUTPUT_DIR = Path.home() / "Documents" / "Arranger Keyboard"


class PerformanceRecorder:
    def __init__(self):
        self.armed = False
        self.recording = False
        self._t0 = 0.0
        self._events = []
        self.output_path = None
        self.tempo = 120
        self.transpose = 0

    def arm(self):
        self.armed = True

    def cancel(self):
        self.armed = False
        self.recording = False
        self._events = []

    def begin(self, tempo=120, transpose=0):
        self.armed = False
        self.recording = True
        self.tempo = max(50, min(200, int(tempo)))
        self.transpose = int(transpose)
        self._t0 = time.perf_counter()
        self._events = []
        self.output_path = None

    def _tick(self):
        return max(0, int(round((time.perf_counter() - self._t0)
                                * TICKS_PER_BEAT * self.tempo / 60.0)))

    def note_on(self, midi, velocity=0.5, channel=0):
        if self.recording:
            self._events.append((self._tick(), "on", int(midi),
                                 max(1, min(127, int(round(velocity * 127)))),
                                 int(channel)))

    def note_off(self, midi, channel=0):
        if self.recording:
            self._events.append((self._tick(), "off", int(midi), 0,
                                 int(channel)))

    def marker(self, text):
        if self.recording:
            self._events.append((self._tick(), "marker", str(text), 0, 0))

    def all_notes_off(self):
        if not self.recording:
            return
        tick = self._tick()
        channels = {}
        for _t, kind, _note, _vel, channel in self._events:
            if kind == "on":
                channels[channel] = True
        for channel in channels:
            # Insert a bank of note-offs just before the current time.
            self._events.append((tick, "all_off", 0, 0, channel))

    def stop(self):
        if not self.recording:
            return None
        self.recording = False
        try:
            import mido
        except Exception as exc:
            print("MIDI recording unavailable (%s)." % exc)
            self._events = []
            return None
        end = self._tick() + TICKS_PER_BEAT // 2
        messages = sorted(self._events, key=lambda event: event[0])
        mid = mido.MidiFile(type=1, ticks_per_beat=TICKS_PER_BEAT)
        tempo_track = mido.MidiTrack()
        tempo_track.append(mido.MetaMessage(
            "track_name", name="Tempo", time=0))
        tempo_track.append(mido.MetaMessage(
            "set_tempo", tempo=mido.bpm2tempo(self.tempo), time=0))
        tempo_track.append(mido.MetaMessage("end_of_track", time=end))
        mid.tracks.append(tempo_track)

        perf = mido.MidiTrack()
        perf.append(mido.MetaMessage(
            "track_name", name="Arranger Keyboard Performance", time=0))
        perf.append(mido.MetaMessage(
            "marker", text="Transpose %+d" % self.transpose, time=0))
        last = 0
        for tick, kind, note, velocity, channel in messages:
            delta = max(0, tick - last)
            last = tick
            if kind == "on":
                perf.append(mido.Message("note_on", note=note,
                                         velocity=velocity, channel=channel,
                                         time=delta))
            elif kind == "off":
                perf.append(mido.Message("note_off", note=note,
                                         velocity=0, channel=channel,
                                         time=delta))
            elif kind == "marker":
                perf.append(mido.MetaMessage("marker", text=note,
                                             time=delta))
            elif kind == "all_off":
                perf.append(mido.Message("control_change", control=123,
                                         value=0, channel=channel,
                                         time=delta))
        perf.append(mido.MetaMessage("end_of_track",
                                     time=max(0, end - last)))
        mid.tracks.append(perf)

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        path = OUTPUT_DIR / ("Performance %s.mid" % stamp)
        try:
            mid.save(str(path))
        except Exception as exc:
            print("Could not save recording (%s)." % exc)
            self._events = []
            return None
        self.output_path = path
        self._events = []
        return path
