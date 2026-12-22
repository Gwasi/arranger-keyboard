"""Sample-based sounds: Apple's General MIDI DLS bank via AVAudioUnitSampler."""

import math
import os
import threading
import time

import AVFoundation as av
from Foundation import NSURL

from collections import OrderedDict

from auparams import ParameterCatalog, read_parameter, write_parameter
from builtin_instruments import (BUILTIN_BY_KEY, BUILTIN_RELEASE,
                                 DLS_MELODIC_BANK, dls_spec)
from core import SR, drumkit_path, sample_path
from drumsets import (BASE_KITS, DEFAULT_DRUM_SET, DRUM_SOURCE_NOTES,
                      SF2_FILES, resolve_set)
from engine import (TRACK_EQ_BANDS, TRACK_EQ_RANGE, TRACK_FX_DEFAULTS,
                    TRACK_FX_RANGE)
import numpy as np
from plugins import PluginCatalog
import synthrecipes
from vsthost import VstInstrument, is_vst_key, vst_path, vst_plugin_name

BANK_PATH = ("/System/Library/Components/CoreAudio.component/Contents/"
             "Resources/gs_instruments.dls")

MELODIC_BANK = 121
PERCUSSION_BANK = 120

# voice -> General MIDI program
PROGRAMS = {
    "piano": 0,      # Acoustic Grand Piano
    "ep": 4,         # Electric Piano 1
    "strings": 48,   # String Ensemble 1
    "organ": 16,     # Drawbar Organ
    "lead": 81,      # Lead 2 (sawtooth)
    "guitar": 30,    # Distortion Guitar
    "palm": 28,      # Electric Guitar (muted)
    "leadgtr": 29,   # Overdriven Guitar
    "classgtr": 24,  # Acoustic Guitar (nylon)
    "bass": 33,      # Electric Bass (finger)
    "sopranosax": 64,  # Soprano Sax
    "altosax": 65,     # Alto Sax
    "tenorsax": 66,    # Tenor Sax
    "barisax": 67,     # Baritone Sax
}

# drum name -> General MIDI percussion note
DRUM_NOTES = {
    "kick": 36,
    "rim": 37,
    "snare": 38,
    "hat": 42,
    "openhat": 46,
    "clap": 39,
    "crash": 49,
    "tom1": 45,
    "tom2": 47,
    "tom3": 50,
}

# Custom sampled drums loaded from arranger_keyboard/samples/
SAMPLE_DRUMS = {
    "rim": ("rim.wav", 0.75),
}

# Rough release time per voice, in seconds.
RELEASE = {"piano": 0.12, "ep": 0.10, "strings": 0.30,
           "organ": 0.06, "lead": 0.08, "guitar": 0.10,
           "palm": 0.04, "leadgtr": 0.10, "classgtr": 0.18,
           "bass": 0.10, "sopranosax": 0.18, "altosax": 0.18,
           "tenorsax": 0.18, "barisax": 0.20}

# Seconds a released key keeps ringing at 100 percent sustain.
MAX_SUSTAIN = 8.0

LIVE_CH = 0
TIMED_CH = 1
DRUM_CH = 9


def _velocity(v):
    v = max(0.0, min(1.0, float(v)))
    return max(1, min(127, int(round(127.0 * (v ** 0.65)))))


class SynthVoiceHandle:
    """Sampler-shaped facade for a recipe-rendered built-in voice.

    Notes are rendered offline with ``synthrecipes.render`` into PCM buffers
    (cached per voice/note) and scheduled on a small pool of
    ``AVAudioPlayerNode``s.  Exposing the ``AVAudioUnitSampler`` note API
    lets the existing token, tail, sustain, stop and recording machinery
    drive synthesized voices without any special cases.
    """

    POOL = 12
    CACHE_MAX = 48

    def __init__(self, bank, voice, recipe, fx=None, part=None):
        self._bank = bank
        self.voice = voice
        self.recipe = recipe
        self.fx = dict(fx or {})
        self.part = part
        self._players = []
        self._cache = OrderedDict()      # key -> (buffer, seconds)
        self._active = {}                # (channel, midi) -> [player, vol]
        self._gate = {}                  # midi -> scheduled length (timed)
        self._idx = 0
        self._lock = bank._lock

    # -- internals -------------------------------------------------------
    def _ensure_players(self):
        """Create the player pool (call with ``self._lock`` held)."""
        if self._players:
            return
        bank = self._bank
        fmt = bank._synth_format()
        out = bank._destination
        if self.part is not None:
            chain = bank._part_chains.get(self.part)
            if chain is not None:
                out = chain["input"]
        for _ in range(self.POOL):
            player = av.AVAudioPlayerNode.alloc().init()
            bank.engine.attachNode_(player)
            bank.engine.connect_to_fromBus_toBus_format_(
                player, out, 0, out.nextAvailableInputBus(), fmt)
            self._players.append(player)

    def _pick_player(self):
        """Reserve a free player (call with ``self._lock`` held)."""
        busy = set(id(item[0]) for item in self._active.values())
        for player in self._players:
            if id(player) in busy:
                continue
            try:
                if not player.isPlaying():
                    return player
            except Exception:
                return player
        player = self._players[self._idx % len(self._players)]
        self._idx += 1
        return player

    def _buffer(self, midi, dur, live):
        # fx must be part of the cache key: otherwise moving a strip knob
        # (reverse/attack/release) keeps playing stale renders of the note.
        fx_key = tuple(sorted((k, round(float(v), 1))
                              for k, v in (self.fx or {}).items()))
        key = (int(midi), bool(live), 0.0 if live else round(float(dur), 2),
               fx_key)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
        if hit is not None:
            return hit
        sig = synthrecipes.render(self.recipe, midi,
                                  0.0 if live else dur, live, fx=self.fx)
        buf = self._bank._pcm_buffer(sig)
        entry = (buf, len(sig) / float(SR))
        with self._lock:
            self._cache[key] = entry
            self._cache.move_to_end(key)
            while len(self._cache) > self.CACHE_MAX:
                self._cache.popitem(last=False)
        return entry

    def _hard_stop(self, player):
        try:
            player.setVolume_(0.0)
            player.stop()
        except Exception:
            pass

    # -- sampler-compatible note API --------------------------------------
    def prepare_timed(self, midi, dur):
        """Tell the handle how long a scheduled timed note will gate."""
        with self._lock:
            self._gate[int(midi)] = max(0.05, float(dur))

    def startNote_withVelocity_onChannel_(self, midi, vel, channel):
        midi = int(midi)
        channel = int(channel)
        with self._lock:
            old = self._active.pop((channel, midi), None)
            gate = self._gate.pop(midi, None) if channel == TIMED_CH else None
        if old is not None:
            self._hard_stop(old[0])
        live = channel == LIVE_CH
        try:
            buf, _seconds = self._buffer(midi, gate or 0.5, live)
            vol = max(0.0, min(1.0, float(vel) / 127.0))
            with self._lock:
                # Reserve the player atomically so concurrent notes from the
                # engine and UI threads never share one.
                self._ensure_players()
                player = self._pick_player()
                # If the pool was exhausted and a busy player was stolen,
                # drop the stolen note's bookkeeping so its later stop
                # cannot fade/stop the new note on the shared player.
                for stolen in [k for k, v in self._active.items()
                               if v[0] is player]:
                    self._active.pop(stolen, None)
                self._active[(channel, midi)] = [player, vol]
            player.setVolume_(vol)
            if not player.isPlaying():
                player.play()
            player.scheduleBuffer_atTime_options_completionHandler_(
                buf, None, 0, None)
        except Exception as exc:
            with self._lock:
                self._active.pop((channel, midi), None)
            print("Synth voice %s could not play (%s)." % (self.voice, exc))
            return

    def stopNote_onChannel_(self, midi, channel):
        with self._lock:
            item = self._active.pop((int(channel), int(midi)), None)
        if item is None:
            return
        player = item[0]
        try:
            if not player.isPlaying():
                return
        except Exception:
            return
        self._bank._fade_player(player, item[1])

    def sendController_withValue_onChannel_(self, controller, value,
                                            channel):
        controller = int(controller)
        if controller in (120, 123):        # all sounds off / all notes off
            self.hard_stop_channel(int(channel))

    def setVolume_(self, value):
        """Live volume used by the comp-fade ramps; clamped to 0..1."""
        value = max(0.0, min(1.0, float(value)))
        with self._lock:
            items = list(self._active.values())
        for item in items:
            try:
                item[0].setVolume_(value)
                item[1] = value
            except Exception:
                pass

    # -- bulk stops ----------------------------------------------------------
    def hard_stop_channel(self, channel=None):
        with self._lock:
            if channel is None:
                items = list(self._active.items())
                self._active.clear()
            else:
                items = [(k, v) for k, v in self._active.items()
                         if k[0] == int(channel)]
                for k, _v in items:
                    self._active.pop(k, None)
        for _key, item in items:
            self._hard_stop(item[0])

    def hard_stop_all(self):
        self.hard_stop_channel(None)

    def shutdown(self):
        self.hard_stop_all()
        players, self._players = self._players, []
        for player in players:
            try:
                self._bank.engine.detachNode_(player)
            except Exception:
                pass


class BankSynth:
    """Plays real sampled instruments from the macOS GM sound bank."""

    def __init__(self, master=0.6):
        if not os.path.exists(BANK_PATH):
            raise RuntimeError("GM sound bank not found at " + BANK_PATH)
        self._url = NSURL.fileURLWithPath_(BANK_PATH)
        self._lock = threading.RLock()
        self._timers = set()
        self._live = {}
        self._live_tails = {}
        self._tokens = {}
        self._seq = 0
        self._fade_seq = 0
        self._fade_tokens = {}
        self._closed = False
        self.master = float(master)
        self._plugin_catalog = PluginCatalog()
        self._param_catalog = ParameterCatalog()
        self._plugin_units = {}
        self._plugin_pending = set()
        self._plugin_queue = {}
        self._preview_keys = set()
        self._reported_errors = {}
        self._builtin_units = {}      # voice -> ("dls"|"syn", sampler|handle)
        self._synth_fmt = None
        self._track_fx = {}           # part -> normalized per-track FX dict
        self._track_eq = {}           # part -> {"low","mid","high"} dB gains
        self._part_chains = {}        # part -> FX chain (EQ+delay+reverb)
        self._fx_units = {}           # (voice, part) -> dedicated unit
        self._tempo_bpm = 120.0
        self._tap_rate = SR

        self.engine = av.AVAudioEngine.alloc().init()
        self._mixer = self.engine.mainMixerNode()
        # The mixer stays at 1.0: all master gain goes through the EQ gain
        # stage below (which also allows >100%). Applying the level to both
        # would square it below 100%.
        self._mixer.setOutputVolume_(1.0)
        self._master_gain = av.AVAudioUnitEQ.alloc().init()
        self.engine.attachNode_(self._master_gain)
        self.engine.connect_to_fromBus_toBus_format_(
            self._master_gain, self._mixer, 0,
            self._mixer.nextAvailableInputBus(), None)
        self._master_gain.setGlobalGain_(
            20.0 * math.log10(max(self.master, 0.0001)))

        self.reverb = 20.0
        self.chorus = 18.0
        self.sustain = 0.0
        self._fx_mix = None
        self._reverb = None
        self._chorus = None
        self._fx_ok = False
        self._fx_loop_thread = None
        try:
            self._build_fx()
            self._fx_ok = True
        except Exception as exc:
            print("Effects unavailable (%s); using dry output." % exc)
            self._fx_mix = None

        out_node = self._fx_mix if self._fx_ok else self._mixer
        self._destination = out_node
        self._out_node = out_node

        self._voices = {}
        self._live_voices = {}
        self._samplers = {}
        for voice, program in PROGRAMS.items():
            for bank in (self._voices, self._live_voices):
                sampler = av.AVAudioUnitSampler.alloc().init()
                self.engine.attachNode_(sampler)
                self.engine.connect_to_fromBus_toBus_format_(
                    sampler, out_node, 0,
                    out_node.nextAvailableInputBus(), None)
                ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                    self._url, program, MELODIC_BANK, 0, None)
                if not ok:
                    raise RuntimeError("could not load %s: %s" % (voice, err))
                bank[voice] = sampler
                self._samplers[id(sampler)] = sampler

        # Every available GM percussion kit is preloaded once.  A drum set
        # can then borrow individual pieces from different kits without any
        # loading delay while the style is playing.
        self._drum_samplers = {}
        self.sf2_kits = {}
        for kit_key, _label, program, _desc in BASE_KITS:
            sampler = av.AVAudioUnitSampler.alloc().init()
            self.engine.attachNode_(sampler)
            self.engine.connect_to_fromBus_toBus_format_(
                sampler, out_node, 0,
                out_node.nextAvailableInputBus(), None)
            filename = SF2_FILES.get(kit_key)
            sf2_path = drumkit_path(filename) if filename else None
            gm_program = program
            if sf2_path is not None:
                url = NSURL.fileURLWithPath_(str(sf2_path))
                program = 0
                self.sf2_kits[kit_key] = str(sf2_path)
            else:
                url = self._url
            ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                url, program, PERCUSSION_BANK, 0, None)
            if not ok and sf2_path is not None:
                # Fall back to the system bank's GM program for this kit
                # (not the SF2-only program 0).
                ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                    self._url, gm_program, PERCUSSION_BANK, 0, None)
                if ok:
                    self.sf2_kits.pop(kit_key, None)
            if not ok:
                raise RuntimeError("could not load drum kit %s: %s"
                                   % (kit_key, err))
            self._drum_samplers[kit_key] = sampler
        # Backwards-compatible alias for any code that still expects one kit.
        self._drums = self._drum_samplers.get(DEFAULT_DRUM_SET)
        self.drum_set_key = DEFAULT_DRUM_SET
        _label, self._drum_parts = resolve_set(DEFAULT_DRUM_SET)

        self._sample_drums = {}
        self._user_sample_drums = {}
        self._user_sample_paths = {}
        self._user_drum_sources = {}
        self._recording = False
        self._record_chunks = []
        self._tap_block = None
        self._tap_format = None
        for drum_name, (filename, gain) in SAMPLE_DRUMS.items():
            entry = self._load_sample_drum(filename, gain, out_node)
            if entry is not None:
                self._sample_drums[drum_name] = entry

        ok, err = self.engine.startAndReturnError_(None)
        if not ok:
            try:
                self.engine.stop()
            except Exception:
                pass
            raise RuntimeError("audio engine failed to start: %s" % err)

        if self._fx_ok:
            self.set_reverb(self.reverb)
            self.set_chorus(self.chorus)
            self._fx_loop_thread = threading.Thread(
                target=self._fx_loop, daemon=True)
            self._fx_loop_thread.start()

    # ------------------------------------------------------------------
    def _build_fx(self):
        self._fx_mix = av.AVAudioMixerNode.alloc().init()
        self._chorus = av.AVAudioUnitDelay.alloc().init()
        self._reverb = av.AVAudioUnitReverb.alloc().init()
        for node in (self._fx_mix, self._chorus, self._reverb):
            self.engine.attachNode_(node)
        self.engine.connect_to_fromBus_toBus_format_(
            self._fx_mix, self._chorus, 0, 0, None)
        self.engine.connect_to_fromBus_toBus_format_(
            self._chorus, self._reverb, 0, 0, None)
        self.engine.connect_to_fromBus_toBus_format_(
            self._reverb, self._master_gain, 0, 0, None)
        self._chorus.setDelayTime_(0.011)
        self._chorus.setFeedback_(6.0)
        self._chorus.setLowPassCutoff_(7000.0)
        self._chorus.setWetDryMix_(0.0)
        self._reverb.loadFactoryPreset_(av.AVAudioUnitReverbPresetMediumHall)
        self._reverb.setWetDryMix_(0.0)

    def _fx_loop(self):
        phase = 0.0
        while not self._closed:
            try:
                if self.chorus > 0.0:
                    phase += 0.04 * 2.0 * math.pi * 0.7
                    self._chorus.setDelayTime_(0.011 + 0.0025 * math.sin(phase))
            except Exception:
                return
            time.sleep(0.04)

    # ------------------------------------------------------------------
    def _later(self, delay, func, *args):
        if self._closed:
            return

        def run():
            with self._lock:
                self._timers.discard(timer)
            if self._closed:
                return
            try:
                func(*args)
            except Exception:
                pass

        timer = threading.Timer(max(0.01, delay), run)
        timer.daemon = True
        self._timers.add(timer)
        timer.start()

    @staticmethod
    def _start(sampler, midi, vel, channel):
        sampler.startNote_withVelocity_onChannel_(
            int(midi), _velocity(vel), channel)

    @staticmethod
    def _stop(sampler, midi, channel):
        try:
            sampler.stopNote_onChannel_(int(midi), channel)
        except Exception:
            pass

    def _play(self, sampler, voice, midi, dur, vel, part=None):
        with self._lock:
            self._seq += 1
            token = self._seq
            key = (id(sampler), TIMED_CH, int(midi))
            self._tokens[key] = token
            self._start(sampler, midi, vel, TIMED_CH)
        self._later(dur + self._release_tail(voice, part),
                    self._timed_stop, sampler, midi, key, token, TIMED_CH)

    def _timed_stop(self, sampler, midi, key, token, channel=TIMED_CH,
                    layer=0):
        with self._lock:
            if self._tokens.get(key) != token:
                return
            del self._tokens[key]
            if channel == LIVE_CH:
                self._live_tails.pop((int(midi), int(layer)), None)
            elif (id(sampler), LIVE_CH, int(midi)) in self._tokens:
                return
            self._stop(sampler, midi, channel)

    # ---- built-in instrument catalog (builtin_instruments.py) ----------
    def _synth_format(self):
        """Format of rendered synth buffers (probed through the file path)."""
        if self._synth_fmt is None:
            probe = self._pcm_buffer(np.zeros(64, dtype=np.float32))
            self._synth_fmt = probe.format()
        return self._synth_fmt

    def _pcm_buffer(self, sig):
        """Wrap rendered audio in an AVAudioPCMBuffer.

        The samples travel through a temporary WAV file and ``AVAudioFile``
        — the same path the sample drums use.  Writing large float buffers
        through PyObjC's channel-data views is not safe (the views can
        expose memory beyond the allocation and corrupt the heap), while
        CoreAudio's own ``readIntoBuffer`` fill is.
        """
        import tempfile
        import wave
        frames = int(sig.shape[0])
        if frames < 1:
            frames = 1
            sig = np.zeros(1, dtype=np.float32)
        pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype("<i2")
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="arranger_")
        try:
            with os.fdopen(fd, "wb") as fh:
                writer = wave.open(fh, "wb")
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(SR)
                writer.writeframes(pcm.tobytes())
                writer.close()
            url = NSURL.fileURLWithPath_(path)
            audio_file, err = av.AVAudioFile.alloc().initForReading_error_(
                url, None)
            if audio_file is None or err is not None:
                raise RuntimeError("temp wav unreadable (%s)" % err)
            fmt = audio_file.processingFormat()
            buf = av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(
                fmt, audio_file.length())
            ok, err = audio_file.readIntoBuffer_error_(buf, None)
            if not ok or err is not None:
                raise RuntimeError("temp wav read failed (%s)" % err)
            return buf
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def _make_builtin_sampler(self, part=None):
        sampler = av.AVAudioUnitSampler.alloc().init()
        self.engine.attachNode_(sampler)
        out = self._destination
        if part is not None:
            chain = self._part_chains.get(part)
            if chain is not None:
                out = chain["input"]
        self.engine.connect_to_fromBus_toBus_format_(
            sampler, out, 0, out.nextAvailableInputBus(), None)
        return sampler

    def _ensure_builtin_voice(self, voice):
        """Lazily instantiate one built-in instrument. True when ready."""
        entry = BUILTIN_BY_KEY.get(voice)
        if entry is None:
            return False
        with self._lock:
            if voice in self._builtin_units:
                return True
        spec = entry[3]
        if spec[0] == "dls":
            pair = dls_spec(voice)
            if pair is None:
                return False
            sampler = self._make_builtin_sampler()
            ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                self._url, pair[0], DLS_MELODIC_BANK, pair[1], None)
            if not ok:
                print("Built-in %s could not load from the sound bank (%s)."
                      % (voice, err))
                try:
                    self.engine.detachNode_(sampler)
                except Exception:
                    pass
                return False
            unit = sampler
        else:
            if spec[1] not in synthrecipes.RECIPES:
                print("Unknown synth recipe %r for built-in %s."
                      % (spec[1], voice))
                return False
            unit = SynthVoiceHandle(self, voice, spec[1])
        with self._lock:
            if voice in self._builtin_units:
                duplicate = True
            else:
                self._builtin_units[voice] = (spec[0], unit)
                self._voices[voice] = unit
                self._live_voices[voice] = unit
                self._samplers[id(unit)] = unit
                duplicate = False
        if duplicate:
            # Another thread created the unit first; discard ours.
            if isinstance(unit, SynthVoiceHandle):
                unit.shutdown()
            else:
                try:
                    self.engine.detachNode_(unit)
                except Exception:
                    pass
        return True

    def _fade_player(self, player, base_vol, fade_ms=120):
        """Step-fade one player node, then stop it (click-free key-off)."""
        steps = 8
        base_vol = max(0.0, min(1.0, float(base_vol)))
        with self._lock:
            self._fade_seq += 1
            token = self._fade_seq
            self._fade_tokens[id(player)] = token

        def run(i):
            try:
                if self._closed:
                    return
                # A newer note on this reused player invalidates the fade.
                if self._fade_tokens.get(id(player)) != token:
                    return
                if i < steps:
                    player.setVolume_(base_vol * (1.0 - i / float(steps)))
                    self._later(fade_ms / 1000.0 / steps, run, i + 1)
                else:
                    self._fade_tokens.pop(id(player), None)
                    player.setVolume_(0.0)
                    player.stop()
            except Exception:
                pass

        run(0)

    # ---- per-track FX strip (style editor tabs) -------------------------
    def set_tempo(self, bpm):
        """Keep tempo-synced echo delays in step with the style."""
        try:
            self._tempo_bpm = max(30.0, min(240.0, float(bpm)))
        except (TypeError, ValueError):
            return
        for chain in list(self._part_chains.values()):
            self._apply_chain_time(chain)

    def _apply_chain_time(self, chain):
        beat = 60.0 / self._tempo_bpm
        try:
            chain["delay"].setDelayTime_(min(1.5, max(0.02, beat / 2.0)))
        except Exception:
            pass

    def set_track_fx(self, part, fx):
        """Apply one track's FX strip; returns the normalized dict."""
        fx = fx if isinstance(fx, dict) else {}
        clean = {}
        for field, (lo, hi, _step) in TRACK_FX_RANGE.items():
            default = TRACK_FX_DEFAULTS[field]
            try:
                value = max(lo, min(hi, float(fx.get(field, default))))
            except (TypeError, ValueError):
                value = default
            clean[field] = int(round(value))
        active = (clean["echo"] > 0 or clean["room"] > 0
                  or clean["reverse"] > 0 or clean["attack"] > 0
                  or clean["release"] != TRACK_FX_DEFAULTS["release"])
        chained = clean["echo"] > 0 or clean["room"] > 0
        with self._lock:
            if active:
                self._track_fx[part] = clean
            else:
                self._track_fx.pop(part, None)
            for (v, p), unit in list(self._fx_units.items()):
                if p == part and isinstance(unit, SynthVoiceHandle):
                    unit.fx = dict(clean) if active else {}
        chain = self._part_chains.get(part)
        if chained:
            self._ensure_chain(part)
        elif chain is not None:
            self._apply_chain(part)
        return clean

    def _ensure_chain(self, part):
        chain = self._part_chains.get(part)
        if chain is not None:
            return chain
        inp = av.AVAudioMixerNode.alloc().init()
        eq = av.AVAudioUnitEQ.alloc().initWithNumberOfBands_(3)
        delay = av.AVAudioUnitDelay.alloc().init()
        reverb = av.AVAudioUnitReverb.alloc().init()
        for node in (inp, eq, delay, reverb):
            self.engine.attachNode_(node)
        self.engine.connect_to_fromBus_toBus_format_(inp, eq, 0, 0, None)
        self.engine.connect_to_fromBus_toBus_format_(eq, delay, 0, 0, None)
        self.engine.connect_to_fromBus_toBus_format_(delay, reverb, 0, 0, None)
        self.engine.connect_to_fromBus_toBus_format_(
            reverb, self._destination, 0,
            self._destination.nextAvailableInputBus(), None)
        try:
            # band 0 = Low shelf, band 1 = Mid parametric, band 2 = High shelf
            bands = eq.bands()
            bands[0].setFilterType_(7)
            bands[0].setFrequency_(120.0)
            bands[1].setFilterType_(0)
            bands[1].setFrequency_(900.0)
            bands[2].setFilterType_(8)
            bands[2].setFrequency_(5000.0)
            delay.setLowPassCutoff_(7000.0)
            delay.setWetDryMix_(0.0)
            reverb.loadFactoryPreset_(av.AVAudioUnitReverbPresetSmallRoom)
            reverb.setWetDryMix_(0.0)
        except Exception as exc:
            print("Track FX chain unavailable (%s)." % exc)
        chain = {"input": inp, "eq": eq, "delay": delay, "reverb": reverb,
                 "preset": av.AVAudioUnitReverbPresetSmallRoom}
        with self._lock:
            existing = self._part_chains.get(part)
            if existing is None:
                self._part_chains[part] = chain
        if existing is not None:
            for node in (inp, eq, delay, reverb):
                try:
                    self.engine.detachNode_(node)
                except Exception:
                    pass
            return existing
        self._apply_chain_time(chain)
        self._apply_chain(part)
        return chain

    def _apply_chain(self, part):
        chain = self._part_chains.get(part)
        if chain is None:
            return
        fx = self._track_fx.get(part) or {}
        eq = self._track_eq.get(part) or {}
        delay = chain["delay"]
        reverb = chain["reverb"]
        echo = float(fx.get("echo", 0))
        times = int(fx.get("times", 1))
        try:
            # AVAudioUnitDelay feedback is a percentage (-100..100).
            delay.setFeedback_(0.0 if echo <= 0 else
                               30.0 + (times - 1) * (45.0 / 7.0))
            delay.setWetDryMix_(echo)
        except Exception:
            pass
        room = float(fx.get("room", 0))
        preset = (av.AVAudioUnitReverbPresetSmallRoom if room <= 25 else
                  av.AVAudioUnitReverbPresetMediumRoom if room <= 50 else
                  av.AVAudioUnitReverbPresetLargeRoom if room <= 75 else
                  av.AVAudioUnitReverbPresetLargeHall)
        try:
            if chain.get("preset") != preset:
                reverb.loadFactoryPreset_(preset)
                chain["preset"] = preset
            reverb.setWetDryMix_(room)
        except Exception:
            pass
        try:
            bands = chain["eq"].bands()
            for band, name in zip(bands, TRACK_EQ_BANDS):
                band.setGain_(float(eq.get(name, 0.0)))
        except Exception:
            pass

    def set_track_eq(self, part, eq):
        """Apply one track's Hi/Mid/Low EQ gains (dB); returns the dict."""
        eq = eq if isinstance(eq, dict) else {}
        lo, hi, _step = TRACK_EQ_RANGE
        clean = {}
        for band in TRACK_EQ_BANDS:
            try:
                value = max(lo, min(hi, float(eq.get(band, 0.0))))
            except (TypeError, ValueError):
                value = 0.0
            clean[band] = round(value, 1)
        active = any(abs(v) > 0.01 for v in clean.values())
        with self._lock:
            if active:
                self._track_eq[part] = clean
            else:
                self._track_eq.pop(part, None)
        if active:
            # Creates the chain when EQ was the first chainable setting;
            # _ensure_chain applies the current FX + EQ state itself.
            self._ensure_chain(part)
        elif self._part_chains.get(part) is not None:
            self._apply_chain(part)
        return clean

    def _unit_for(self, voice, part=None):
        """Unit that sounds ``voice``; a dedicated one when the part has FX."""
        fx = self._track_fx.get(part) if part else None
        eq = self._track_eq.get(part) if part else None
        routed = bool(fx) or bool(eq)
        entry = BUILTIN_BY_KEY.get(voice)
        if entry is None:
            # Legacy GM voices (piano, bass, ...) only need a dedicated
            # unit when their part carries FX or EQ, so they can be
            # routed through the part chain.
            if not routed or voice not in PROGRAMS:
                return None
            key = (voice, part)
            with self._lock:
                unit = self._fx_units.get(key)
            if unit is not None:
                return unit
            unit = self._make_builtin_sampler(part)
            ok, err = unit.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                self._url, PROGRAMS[voice], DLS_MELODIC_BANK, 0, None)
            if not ok:
                print("Voice %s could not load from the sound bank (%s)."
                      % (voice, err))
                try:
                    self.engine.detachNode_(unit)
                except Exception:
                    pass
                return None
            with self._lock:
                duplicate = key in self._fx_units
                if not duplicate:
                    self._fx_units[key] = unit
                    self._samplers[id(unit)] = unit
            if duplicate:
                if isinstance(unit, SynthVoiceHandle):
                    unit.shutdown()
                else:
                    try:
                        self.engine.detachNode_(unit)
                    except Exception:
                        pass
                return self._fx_units.get(key)
            return unit
        if not routed:
            if self._ensure_builtin_voice(voice):
                return self._voices.get(voice)
            return None
        key = (voice, part)
        with self._lock:
            unit = self._fx_units.get(key)
        if unit is not None:
            return unit
        if entry[3][0] == "dls":
            pair = dls_spec(voice)
            if pair is None:
                return None
            unit = self._make_builtin_sampler(part)
            ok, err = unit.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                self._url, pair[0], DLS_MELODIC_BANK, pair[1], None)
            if not ok:
                print("Built-in %s could not load from the sound bank (%s)."
                      % (voice, err))
                try:
                    self.engine.detachNode_(unit)
                except Exception:
                    pass
                return None
        else:
            unit = SynthVoiceHandle(self, voice, entry[3][1], fx=fx,
                                    part=part)
        with self._lock:
            duplicate = key in self._fx_units
            if not duplicate:
                self._fx_units[key] = unit
                self._samplers[id(unit)] = unit
        if duplicate:
            if isinstance(unit, SynthVoiceHandle):
                unit.shutdown()
            else:
                try:
                    self.engine.detachNode_(unit)
                except Exception:
                    pass
            return self._fx_units.get(key)
        return unit

    def available_instruments(self):
        return self._plugin_catalog.instruments()

    def refresh_instruments(self):
        self._plugin_catalog.discover()
        return self.available_instruments()

    def instrument_ready(self, voice):
        if voice in BUILTIN_BY_KEY:
            return self._ensure_builtin_voice(voice)
        with self._lock:
            unit = self._plugin_units.get(voice)
            if unit is None:
                return False
            if isinstance(unit, VstInstrument):
                return unit.ready and unit.alive
            return True

    def plugin_entries(self, query=""):
        return self._plugin_catalog.manager_entries(query)

    def plugin_category(self, key):
        return self._plugin_catalog.category(key)

    def set_plugin_category(self, key, category):
        self._plugin_catalog.set_category(key, category)

    def plugin_parameters(self, voice, preview=False):
        """Return the editable parameters of an added or previewed plugin.

        Each entry carries the parameter identifier, label, range and the
        current value of the instrument that is playing inside the app.
        """
        description = (self._plugin_catalog.preview_description(voice)
                       if preview else self._plugin_catalog.description(voice))
        if description is None or is_vst_key(voice):
            return []
        specs = self._param_catalog.parameters(voice, description)
        with self._lock:
            unit = self._plugin_units.get(voice)
        params = []
        for spec in specs:
            value = read_parameter(unit, spec["id"]) if unit is not None else None
            if value is None:
                value = spec["default"]
            if value is None:
                value = spec["min"]
            params.append({
                "id": spec["id"],
                "name": spec["name"],
                "min": spec["min"],
                "max": spec["max"],
                "value": value,
            })
        return params

    def plugin_presets(self, voice, preview=False):
        """Return the factory presets of an added or previewed plugin."""
        description = (self._plugin_catalog.preview_description(voice)
                       if preview else self._plugin_catalog.description(voice))
        if description is None or is_vst_key(voice):
            return []
        return self._param_catalog.presets(voice, description)

    def set_plugin_parameter(self, voice, parameter_id, value):
        """Change one parameter of a playing plugin."""
        with self._lock:
            unit = self._plugin_units.get(voice)
        if unit is None:
            return False
        return write_parameter(unit, parameter_id, value)

    def plugin_parameter_value(self, voice, parameter_id):
        """Read one parameter of a playing plugin."""
        with self._lock:
            unit = self._plugin_units.get(voice)
        if unit is None:
            return None
        return read_parameter(unit, parameter_id)

    def add_instrument(self, key, category=None):
        added = self._plugin_catalog.add(key, category)
        if added:
            with self._lock:
                self._preview_keys.discard(key)
        return added

    def _detach_unit(self, key):
        with self._lock:
            for (midi, layer), (voice, _) in list(self._live.items()):
                if voice == key:
                    self.panic_live(midi, layer=layer)
            self.stop_timed(key)
            self._plugin_queue.pop(key, None)
            self._preview_keys.discard(key)
            self._reported_errors.pop(key, None)
            unit = self._plugin_units.pop(key, None)
            self._param_catalog.release(key)
            if unit is not None:
                self._samplers.pop(id(unit), None)
                if isinstance(unit, VstInstrument):
                    unit.close()
                else:
                    try:
                        self.engine.detachNode_(unit)
                    except Exception as exc:
                        print("Audio Unit %s could not detach (%s)." %
                              (key, exc))

    def remove_instrument(self, key):
        removed = self._plugin_catalog.remove(key)
        self._detach_unit(key)
        return removed

    def cleanup_previews(self):
        with self._lock:
            stale = [k for k in self._preview_keys
                     if not self._plugin_catalog.is_added(k)]
        for key in stale:
            self._detach_unit(key)

    def poll_vst_events(self):
        """Return (closed_keys, errors_dict) for active VST3 units."""
        closed = []
        errors = {}
        with self._lock:
            items = [(k, u) for k, u in self._plugin_units.items()
                     if isinstance(u, VstInstrument)]
        for key, unit in items:
            if unit.just_closed:
                unit.just_closed = False
                closed.append(key)
            if unit.error and self._reported_errors.get(key) != unit.error:
                self._reported_errors[key] = unit.error
                errors[key] = unit.error
        return closed, errors

    # ---- VST3 instruments (hosted in helper processes) -----------------
    def _ensure_vst(self, voice, preview=False):
        with self._lock:
            unit = self._plugin_units.get(voice)
            if unit is not None and unit.alive:
                if preview and not self._plugin_catalog.is_added(voice):
                    self._preview_keys.add(voice)
                return True
            if unit is not None:
                self._plugin_units.pop(voice, None)
                self._samplers.pop(id(unit), None)
                unit.close()
            description = (self._plugin_catalog.preview_description(voice)
                           if preview else self._plugin_catalog.description(voice))
            if description is None:
                return False
            self._reported_errors.pop(voice, None)
            try:
                unit = VstInstrument(
                    vst_path(voice),
                    self.master,
                    plugin_name=vst_plugin_name(voice),
                )
            except Exception as exc:
                print("VST3 %s could not start (%s)." % (voice, exc))
                return False
            if preview and not self._plugin_catalog.is_added(voice):
                self._preview_keys.add(voice)
            with self._lock:
                if voice in self._plugin_units:
                    duplicate = True
                else:
                    self._plugin_units[voice] = unit
                    self._samplers[id(unit)] = unit
                    duplicate = False
            if duplicate:
                unit.close()
            return True

    def plugin_error(self, voice):
        with self._lock:
            unit = self._plugin_units.get(voice)
            if isinstance(unit, VstInstrument):
                return unit.error
        return None

    def show_plugin_window(self, voice, preview=False):
        """Open the native window of a VST3 instrument.

        Returns False for anything that is not a VST3, so the caller can fall
        back to the parameter panel.
        """
        if not is_vst_key(voice):
            return False
        desc = (self._plugin_catalog.preview_description(voice)
                if preview else self._plugin_catalog.description(voice))
        if desc is None:
            return False
        if not self._ensure_vst(voice, preview=preview):
            return False
        with self._lock:
            unit = self._plugin_units.get(voice)
        if unit is not None:
            unit.show_editor()
        return True

    def _is_active_plugin(self, voice):
        return self._plugin_catalog.is_added(voice) or voice in self._preview_keys

    def ensure_instrument(self, voice, preview=False):
        if voice in BUILTIN_BY_KEY:
            return self._ensure_builtin_voice(voice)
        if is_vst_key(voice):
            return self._ensure_vst(voice, preview=preview)
        with self._lock:
            if voice in self._plugin_units:
                if preview and not self._plugin_catalog.is_added(voice):
                    self._preview_keys.add(voice)
                return True
            if voice in self._plugin_pending:
                if preview and not self._plugin_catalog.is_added(voice):
                    self._preview_keys.add(voice)
                return False
            description = (self._plugin_catalog.preview_description(voice)
                           if preview else self._plugin_catalog.description(voice))
            if description is None:
                return False
            if preview and not self._plugin_catalog.is_added(voice):
                self._preview_keys.add(voice)
            self._plugin_pending.add(voice)

        def completed(unit, error):
            with self._lock:
                self._plugin_pending.discard(voice)
                if error is not None or unit is None:
                    print("Audio Unit %s could not load." % voice)
                    return
                if not self._is_active_plugin(voice):
                    return
                try:
                    self.engine.attachNode_(unit)
                    self.engine.connect_to_fromBus_toBus_format_(
                        unit,
                        self._destination,
                        0,
                        self._destination.nextAvailableInputBus(),
                        None,
                    )
                except Exception as exc:
                    print("Audio Unit %s could not connect (%s)." %
                          (voice, exc))
                    return
                if not self._is_active_plugin(voice):
                    try:
                        self.engine.detachNode_(unit)
                    except Exception:
                        pass
                    return
                self._plugin_units[voice] = unit
                self._samplers[id(unit)] = unit
                queued = self._plugin_queue.pop(voice, [])
            for kind, midi, dur, vel in queued:
                if kind == "live":
                    self.play_live(voice, midi, vel)
                else:
                    self.play(voice, midi, dur, vel)

        try:
            av.AVAudioUnit.instantiateWithComponentDescription_options_completionHandler_(
                description,
                0,
                completed,
            )
        except Exception as exc:
            with self._lock:
                self._plugin_pending.discard(voice)
            print("Audio Unit %s could not start (%s)." % (voice, exc))
            return False
        return False

    def preview_note(self, voice, midi=60, dur=0.45, vel=0.75):
        """Play a short test note on an added or previewed plugin."""
        if voice in BUILTIN_BY_KEY:
            if not self._ensure_builtin_voice(voice):
                return False
            sampler = self._voices.get(voice)
            if sampler is None:
                return False
            if isinstance(sampler, SynthVoiceHandle):
                sampler.prepare_timed(midi, dur)
            self._play(sampler, voice, midi, dur, vel)
            return True
        if not self._is_active_plugin(voice):
            self.ensure_instrument(voice, preview=True)
        sampler = self._plugin_units.get(voice)
        if sampler is None:
            self._queue_plugin_event(voice, "timed", midi, dur, vel)
            return False
        if isinstance(sampler, VstInstrument) and not sampler.ready:
            return False
        self._play(sampler, voice, midi, dur, vel)
        return True

    def _queue_plugin_event(self, voice, kind, midi, dur=0.0, vel=0.5):
        with self._lock:
            events = self._plugin_queue.setdefault(voice, [])
            if kind == "live":
                events[:] = [event for event in events
                             if not (event[0] == "live" and event[1] == midi)]
            events.append((kind, int(midi), float(dur), float(vel)))
            # Bound the backlog: a plugin that never becomes ready must
            # not accumulate notes forever (and then burst them all).
            del events[:-128]

    def _retry_until_vst_ready(self, voice, fn, *args, attempts=30):
        """Re-run ``fn`` once a VST3 helper reports ready (else drop)."""
        def attempt(left):
            unit = self._plugin_units.get(voice)
            if isinstance(unit, VstInstrument) and not unit.ready:
                if left > 0:
                    self._later(0.1, attempt, left - 1)
                return
            fn(*args)

        attempt(attempts)

    # ------------------------------------------------------------------
    def play(self, voice, midi, dur, vel=0.4, live=False, part=None):
        if float(vel) <= 0.0:
            return
        if live:
            self.play_live(voice, midi, vel, part=part)
            return
        sampler = self._voices.get(voice)
        if part and (self._track_fx.get(part) or self._track_eq.get(part)):
            sampler = None      # route through the part's FX chain unit
        if sampler is None:
            if voice in BUILTIN_BY_KEY or voice in PROGRAMS:
                sampler = self._unit_for(voice, part)
                if sampler is None:
                    return
            elif self._plugin_catalog.description(voice) is None:
                return
            else:
                if not self.ensure_instrument(voice):
                    self._queue_plugin_event(
                        voice,
                        "timed",
                        midi,
                        dur,
                        vel,
                    )
                    return
                sampler = self._plugin_units.get(voice)
                if sampler is None:
                    return
        if isinstance(sampler, VstInstrument) and not sampler.ready:
            # The helper is still starting; retry instead of dropping.
            self._retry_until_vst_ready(
                voice, self.play, voice, midi, dur, vel, live, part)
            return
        if isinstance(sampler, SynthVoiceHandle):
            sampler.prepare_timed(midi, dur)
        self._play(sampler, voice, midi, dur, vel, part)

    def stop_timed(self, voice=None):
        """Stop all scheduled notes, optionally for one instrument voice."""
        with self._lock:
            # Queued-but-not-yet-played notes must not fire after a stop.
            if voice is not None:
                self._plugin_queue.pop(voice, None)
            else:
                self._plugin_queue.clear()
            stop_ids = set()
            if voice is not None:
                target = self._voices.get(voice)
                if target is not None:
                    stop_ids.add(id(target))
                else:
                    plugin = self._plugin_units.get(voice)
                    if plugin is not None:
                        stop_ids.add(id(plugin))
                for (v, _p), unit in self._fx_units.items():
                    if v == voice:
                        stop_ids.add(id(unit))
                if not stop_ids:
                    return
            for key in list(self._tokens):
                sid, channel, midi = key
                if channel != TIMED_CH:
                    continue
                if stop_ids and sid not in stop_ids:
                    continue
                self._tokens.pop(key, None)
                sampler = self._samplers.get(sid)
                if sampler is not None and (id(sampler), LIVE_CH, midi) not in self._tokens:
                    self._stop(sampler, midi, channel)

    def play_live(self, voice, midi, vel=0.5, layer=0, part=None):
        if float(vel) <= 0.0:
            return
        sampler = self._live_voices.get(voice)
        if part and (self._track_fx.get(part) or self._track_eq.get(part)):
            sampler = None      # route through the part's FX chain unit
        if sampler is None:
            if voice in BUILTIN_BY_KEY or voice in PROGRAMS:
                sampler = self._unit_for(voice, part)
                if sampler is None:
                    return
            elif self._plugin_catalog.description(voice) is None:
                return
            else:
                if not self.ensure_instrument(voice):
                    self._queue_plugin_event(voice, "live", midi, 0.0, vel)
                    return
                sampler = self._plugin_units.get(voice)
                if sampler is None:
                    return
        if isinstance(sampler, VstInstrument) and not sampler.ready:
            self._retry_until_vst_ready(
                voice, self.play_live, voice, midi, vel, layer, part)
            return
        key = (int(midi), int(layer))
        with self._lock:
            if key in self._live or key in self._live_tails:
                self.panic_live(midi, layer=layer)
            self._start(sampler, midi, vel, LIVE_CH)
            self._live[key] = (voice, sampler)
            self._seq += 1
            self._tokens[(id(sampler), LIVE_CH, int(midi))] = self._seq

    def stop_live(self, midi, fade_ms=150, layer=0):
        """Release a played note; the sustain knob decides how long it rings."""
        self._stop_live_with_tail(midi, self._sustain_tail(), layer=layer)

    def release_live(self, midi, layer=0):
        """Release a note with the voice's natural decay (sustain pedal up)."""
        with self._lock:
            item = self._live.get((int(midi), int(layer)))
            voice = item[0] if item is not None else None
        self._stop_live_with_tail(midi, self._release_tail(voice), layer=layer)

    def panic_live(self, midi, layer=0):
        """Stop a note right away, ignoring the sustain knob."""
        self._stop_live_with_tail(midi, 0.0, layer=layer)

    def _stop_live_with_tail(self, midi, tail, layer=0):
        live_key = (int(midi), int(layer))
        with self._lock:
            for events in self._plugin_queue.values():
                events[:] = [event for event in events
                             if not (event[0] == "live" and event[1] == midi)]
            pending = self._live_tails.pop(live_key, None)
            item = self._live.pop(live_key, None)
            if pending is not None:
                self._tokens.pop(pending[1], None)
            if item is None and pending is None:
                return
            if item is not None:
                voice, sampler = item
                token_key = (id(sampler), LIVE_CH, int(midi))
            else:
                sampler, token_key, _token = pending
            if tail <= 0.02:
                self._tokens.pop(token_key, None)
                self._stop(sampler, midi, LIVE_CH)
                return
            self._seq += 1
            token = self._seq
            self._tokens[token_key] = token
            self._live_tails[live_key] = (sampler, token_key, token)
        self._later(tail, self._timed_stop, sampler, midi, token_key, token,
                    LIVE_CH, layer)

    def _load_sample_drum(self, filename, gain, out_node, voices=4,
                          direct_path=None):
        path = direct_path if direct_path is not None else sample_path(filename)
        if path is None or not os.path.exists(str(path)):
            return None
        try:
            url = NSURL.fileURLWithPath_(str(path))
            audio_file, err = av.AVAudioFile.alloc().initForReading_error_(url, None)
            if audio_file is None or err is not None:
                return None
            fmt = audio_file.processingFormat()
            buf = av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(
                fmt, audio_file.length())
            ok, err = audio_file.readIntoBuffer_error_(buf, None)
            if not ok or err is not None:
                return None
            players = []
            for _ in range(voices):
                player = av.AVAudioPlayerNode.alloc().init()
                self.engine.attachNode_(player)
                self.engine.connect_to_fromBus_toBus_format_(
                    player, out_node, 0,
                    out_node.nextAvailableInputBus(), fmt)
                players.append(player)
            return {"buffer": buf, "players": players, "idx": 0, "gain": gain}
        except Exception as exc:
            print("Sample drum %s unavailable (%s)." % (filename, exc))
            return None

    def play_drum(self, name, vel=1.0, open_=False):
        part = "openhat" if open_ else name
        source = self._user_drum_sources.get(name)
        if source is not None:
            kit_key, note = source
            sampler = self._drum_samplers.get(kit_key)
            if sampler is not None:
                with self._lock:
                    self._start(sampler, note, vel, DRUM_CH)
                return
        sample = self._user_sample_drums.get(name) or self._sample_drums.get(name)
        if sample is not None:
            v = max(0.0, min(1.0, float(vel)))
            if v <= 0.0:
                return
            gain = (v ** 0.65) * sample["gain"]
            with self._lock:
                players = sample["players"]
                player = players[sample["idx"]]
                sample["idx"] = (sample["idx"] + 1) % len(players)
                if not player.isPlaying():
                    player.play()
                player.setVolume_(gain)
                player.scheduleBuffer_atTime_options_completionHandler_(
                    sample["buffer"], None,
                    av.AVAudioPlayerNodeBufferInterrupts, None)
            return
        note = DRUM_NOTES.get(part)
        if note is None:
            return
        with self._lock:
            kit_key = self._drum_parts.get(part, self._drum_parts.get("kick"))
            sampler = self._drum_samplers.get(kit_key, self._drums)
            if sampler is None:
                return
            self._start(sampler, note, vel, DRUM_CH)

    def set_drum_set(self, key):
        """Select a drum set (base kit key or style preset key)."""
        _label, parts = resolve_set(key)
        with self._lock:
            self.drum_set_key = key
            self._drum_parts = parts

    def _detach_sample(self, entry):
        """Stop and detach a sample entry's player nodes from the engine."""
        if not entry:
            return
        for player in entry.get("players", ()):
            try:
                player.stop()
            except Exception:
                pass
            try:
                self.engine.detachNode_(player)
            except Exception:
                pass

    def load_user_drum(self, name, path):
        """Load a user-supplied audio file for one drum piece."""
        entry = self._load_sample_drum(name, 1.0, self._out_node,
                                       direct_path=path)
        if entry is None:
            return False
        with self._lock:
            old = self._user_sample_drums.get(name)
            if old is not None:
                self._detach_sample(old)
            self._user_sample_drums[name] = entry
            self._user_sample_paths[name] = path
        return True

    def set_user_drum_source(self, name, kit_key, note=None):
        if kit_key not in self._drum_samplers:
            return False
        if note is None:
            note = DRUM_SOURCE_NOTES.get(name, 36)
        with self._lock:
            old = self._user_sample_drums.pop(name, None)
            self._user_sample_paths.pop(name, None)
            self._user_drum_sources[name] = (kit_key, int(note))
        self._detach_sample(old)
        return True

    def set_drum_sources(self, mapping):
        mapping = mapping or {}
        with self._lock:
            replaced = []
            for name in list(self._user_drum_sources):
                if name not in mapping:
                    self._user_drum_sources.pop(name, None)
            for name, value in mapping.items():
                if not isinstance(value, (list, tuple)) or len(value) != 2:
                    continue
                kit_key, note = value
                if kit_key not in self._drum_samplers:
                    continue
                try:
                    note = int(note)
                except (TypeError, ValueError):
                    note = DRUM_SOURCE_NOTES.get(name, 36)
                self._user_drum_sources[name] = (kit_key, note)
                # A kit-sourced piece replaces any loaded user sample.
                old = self._user_sample_drums.pop(name, None)
                self._user_sample_paths.pop(name, None)
                if old is not None:
                    replaced.append(old)
        for old in replaced:
            self._detach_sample(old)

    def clear_user_drum(self, name):
        with self._lock:
            old = self._user_sample_drums.pop(name, None)
            self._user_sample_paths.pop(name, None)
            self._user_drum_sources.pop(name, None)
        self._detach_sample(old)

    def set_drum_samples(self, mapping):
        """Apply the custom drum samples stored in a style."""
        mapping = mapping or {}
        for name in list(self._user_sample_drums):
            if name not in mapping:
                self.clear_user_drum(name)
        for name, path in mapping.items():
            if not isinstance(path, str) or not path:
                continue
            if self._user_sample_paths.get(name) == path:
                continue
            if not self.load_user_drum(name, path):
                with self._lock:
                    self._user_sample_paths.pop(name, None)

    # ---- output recording -------------------------------------------
    def _recording_formats(self):
        """Candidate tap formats: the device's own rate first."""
        out = []
        try:
            fmt = self.engine.outputNode().outputFormatForBus_(0)
            if fmt is not None and fmt.channelCount() >= 2:
                out.append(fmt)
        except Exception:
            pass
        for rate in (SR, 48000, 96000):
            out.append(av.AVAudioFormat.alloc().initStandardFormatWithSampleRate_channels_(
                rate, 2))
        return out

    def start_recording(self):
        """Tap the master output and buffer PCM audio until stopped."""
        if self._recording:
            return False

        def tap(buffer, when):
            if not self._recording:
                return
            frames = int(buffer.frameLength())
            if frames <= 0:
                return
            data = buffer.floatChannelData()
            try:
                left = np.frombuffer(bytes(data[0].as_buffer(frames)),
                                     dtype="<f4")
                right = np.frombuffer(bytes(data[1].as_buffer(frames)),
                                      dtype="<f4")
            except Exception:
                return
            # CoreAudio can hand back garbage (NaN or huge finite values)
            # when no output device is connected or the audio daemon is in a
            # bad state.  Silence those samples instead of aborting the take.
            left = np.where(np.isfinite(left), left, 0.0)
            right = np.where(np.isfinite(right), right, 0.0)
            left = np.clip(left, -1.0, 1.0)
            right = np.clip(right, -1.0, 1.0)
            with self._lock:
                self._record_chunks.append((left.astype("<f4").tobytes(),
                                            right.astype("<f4").tobytes()))

        self._tap_block = tap
        with self._lock:
            self._record_chunks = []
            self._recording = True
        last = None
        for fmt in self._recording_formats():
            self._tap_format = fmt
            try:
                self._mixer.installTapOnBus_bufferSize_format_block_(
                    0, 1024, fmt, tap)
                self._tap_rate = int(fmt.sampleRate())
                return True
            except Exception as exc:
                last = exc
        with self._lock:
            self._recording = False
        print("Output tap unavailable (%s)." % last)
        return False

    def stop_recording(self):
        """Return interleaved 16-bit PCM and its sample rate."""
        if not self._recording:
            return None
        try:
            self._mixer.removeTapOnBus_(0)
        except Exception:
            pass
        with self._lock:
            self._recording = False
            chunks = list(self._record_chunks)
            self._record_chunks = []
        self._tap_block = None
        self._tap_format = None
        if not chunks:
            return b"", self._tap_rate
        left = b"".join(item[0] for item in chunks)
        right = b"".join(item[1] for item in chunks)
        import numpy as np
        l = np.frombuffer(left, dtype="<f4")
        r = np.frombuffer(right, dtype="<f4")
        count = min(len(l), len(r))
        stereo = np.empty(count * 2, dtype=np.float32)
        stereo[0::2] = l[:count]
        stereo[1::2] = r[:count]
        pcm = np.nan_to_num(stereo, nan=0.0, posinf=1.0, neginf=-1.0)
        pcm = np.clip(pcm, -1.0, 1.0)
        pcm = (pcm * 32767.0).astype("<i2")
        return pcm.tobytes(), self._tap_rate

    # ------------------------------------------------------------------
    def set_master(self, value):
        value = max(0.0, min(2.0, float(value)))
        self.master = value
        try:
            self._mixer.setOutputVolume_(1.0)
        except Exception:
            pass
        try:
            self._master_gain.setGlobalGain_(
                20.0 * math.log10(max(value, 0.0001)))
        except Exception:
            pass
        with self._lock:
            hosted = [u for u in self._plugin_units.values()
                      if isinstance(u, VstInstrument)]
        for unit in hosted:
            unit.set_master(value)

    def set_reverb(self, value):
        value = max(0.0, min(100.0, float(value)))
        self.reverb = value
        if self._reverb is not None:
            try:
                self._reverb.setWetDryMix_(value * 0.8)
            except Exception:
                pass

    def set_chorus(self, value):
        value = max(0.0, min(100.0, float(value)))
        self.chorus = value
        if self._chorus is not None:
            try:
                self._chorus.setWetDryMix_(value * 0.6)
            except Exception:
                pass

    def set_sustain(self, value):
        """Set the voice sustain level, 0-100 percent."""
        self.sustain = max(0.0, min(1.0, float(value) / 100.0))

    def _sustain_tail(self):
        """Seconds a released key keeps ringing; 0 means no sustain at all."""
        return self.sustain * MAX_SUSTAIN

    def _release_tail(self, voice=None, part=None):
        """Natural release of a voice, without the sustain knob."""
        tail = RELEASE.get(voice, 0.1)
        if voice is not None:
            entry = BUILTIN_BY_KEY.get(voice)
            if entry is not None:
                if entry[3][0] == "syn":
                    # The rendered buffer already contains this exact tail,
                    # so the scheduled stop lands after the note is over.
                    tail = synthrecipes.baked_tail(entry[3][1])
                else:
                    tail = BUILTIN_RELEASE.get(entry[2], 0.15)
            fx = self._track_fx.get(part) if part else None
            if fx:
                tail *= 0.2 + float(fx.get("release", 50)) / 100.0 * 1.6
        return tail

    def fade_voice(self, voice, delay, duration,
                   start=1.0, end=0.0):
        with self._lock:
            sampler = self._voices.get(voice)
            if sampler is None:
                sampler = self._plugin_units.get(voice)
            if sampler is None:
                return
            self._fade_seq += 1
            token = self._fade_seq
            self._fade_tokens[voice] = token
            try:
                sampler.setVolume_(max(0.0, min(1.0, float(start))))
            except Exception:
                return
        steps = max(2, int(max(0.01, duration) * 30))
        self._later(max(0.0, delay), self._fade_step,
                    voice, token, 0, steps, start, end,
                    max(0.01, duration))

    def _fade_step(self, voice, token, i, steps, start, end, duration):
        with self._lock:
            if self._fade_tokens.get(voice) != token:
                return
            sampler = self._voices.get(voice)
            if sampler is None:
                sampler = self._plugin_units.get(voice)
            if sampler is None:
                return
            value = start + (end - start) * (i / float(steps))
            try:
                sampler.setVolume_(max(0.0, min(1.0, value)))
            except Exception:
                return
        if i < steps:
            self._later(duration / steps, self._fade_step,
                        voice, token, i + 1, steps, start, end, duration)

    def all_notes_off(self):
        with self._lock:
            live = list(self._live.items())
            self._live.clear()
            for events in self._plugin_queue.values():
                events.clear()
            for (midi, _layer), (_, sampler) in live:
                self._stop(sampler, midi, LIVE_CH)
            samplers = (list(self._voices.values())
                        + list(self._live_voices.values())
                        + list(self._plugin_units.values())
                        + list(self._drum_samplers.values())
                        + list(self._fx_units.values()))
            for sampler in samplers:
                for ch in (LIVE_CH, TIMED_CH, DRUM_CH):
                    try:
                        sampler.sendController_withValue_onChannel_(123, 0, ch)
                    except Exception:
                        pass
            for sample in list(self._sample_drums.values()) + list(
                    self._user_sample_drums.values()):
                for player in sample["players"]:
                    try:
                        player.stop()
                    except Exception:
                        pass

    def shutdown(self):
        with self._lock:
            self._closed = True
            if self._fx_loop_thread is not None:
                self._fx_loop_thread.join(timeout=0.2)
            for timer in list(self._timers):
                timer.cancel()
            self._timers.clear()
            if self._recording:
                try:
                    self._mixer.removeTapOnBus_(0)
                except Exception:
                    pass
                self._recording = False
            self.all_notes_off()
            for _kind, unit in list(self._builtin_units.values()):
                if isinstance(unit, SynthVoiceHandle):
                    unit.shutdown()
            for unit in list(self._fx_units.values()):
                if isinstance(unit, SynthVoiceHandle):
                    unit.shutdown()
            for unit in list(self._plugin_units.values()):
                if isinstance(unit, VstInstrument):
                    unit.close()
            try:
                self.engine.stop()
            except Exception:
                pass
