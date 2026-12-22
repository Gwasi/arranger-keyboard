"""Record the app's output to an audio file (WAV)."""

import wave
from datetime import datetime
from pathlib import Path

OUTPUT_DIR = Path.home() / "Documents" / "Arranger Keyboard"


class PerformanceRecorder:
    """Captures master output via the synth backend and writes a WAV file."""

    def __init__(self, synth=None):
        self.synth = synth
        self.armed = False
        self.recording = False
        self.output_path = None
        self.tempo = 120
        self.transpose = 0

    def arm(self):
        self.armed = True

    def cancel(self):
        self.armed = False
        self.recording = False

    def begin(self, tempo=120, transpose=0):
        self.armed = False
        self.tempo = tempo
        self.transpose = transpose
        self.output_path = None
        start = getattr(self.synth, "start_recording", None)
        if callable(start) and start():
            self.recording = True
        else:
            print("Audio recording could not start.")

    # Note/marker hooks are kept so the UI can call them unchanged; the
    # audio tap captures the performance itself, so no event data is needed.
    def note_on(self, midi, velocity=0.5, channel=0):
        pass

    def note_off(self, midi, channel=0):
        pass

    def marker(self, text):
        pass

    def all_notes_off(self):
        pass

    def stop(self):
        if not self.recording:
            return None
        self.recording = False
        data = None
        stop = getattr(self.synth, "stop_recording", None)
        if callable(stop):
            data = stop()
        if data is None:
            return None
        pcm, sample_rate = data
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        path = OUTPUT_DIR / ("Performance %s.wav" % stamp)
        try:
            with wave.open(str(path), "wb") as out:
                out.setnchannels(2)
                out.setsampwidth(2)
                out.setframerate(sample_rate)
                out.writeframes(pcm)
        except Exception as exc:
            print("Could not save recording (%s)." % exc)
            return None
        self.output_path = path
        return path
