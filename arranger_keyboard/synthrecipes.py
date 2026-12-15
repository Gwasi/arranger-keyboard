"""Parametric synthesis recipes for the built-in instrument catalog.

Every recipe in ``RECIPES`` renders one MIDI note as float32 mono audio with
numpy.  They back the ``("syn", recipe)`` sources in
``builtin_instruments.py`` — the instruments the system General MIDI bank
cannot cover (extra electric-piano, organ, bass, brass, wind and piano
characters).  The renderer is shared by the AVAudioEngine bank
(``soundbank.SynthVoiceHandle``) and the pygame fallback (``synth.Synth``).

Recipe fields (all optional unless noted)
-----------------------------------------
osc        tuple of (wave, cents, level) layers; wave is one of
           sine/tri/saw/square/pulse; cents detunes the layer (1200 = +1
           octave); the first layer carries the note frequency.
fm         (ratio, index, decay, sustain_index, level) — DX-style phase
           modulation layer, the classic electric-piano tine sound.
ks         Karplus-Strong plucked-string parameters
           {"damp": float, "blend": float, "lp": Hz or None}.
noise      white-noise level (breath, pick noise, tape hiss).
lp / hp    low-/high-pass cutoff in Hz (0 disables; repeated for cascade).
drive      tanh saturation amount (0 disables).
env        {"a": attack s, "tau": exponential decay s} for plucked voices,
           or {"a", "d", "s", "r"} ADSR for sustained voices, plus an
           optional "hold" (s) for live notes.
vib        (rate Hz, depth) pitch vibrato; "wow" is the same at slow rates.
trem       (rate Hz, depth) amplitude tremolo.
gain       output scale (default 1.0).
"""

import math
from functools import lru_cache

import numpy as np
from scipy.signal import butter, lfilter

SR = 44100

# Live notes ring for this long before the baked decay starts (seconds).
LIVE_HOLD = 3.5

RECIPES = {
    # ---- piano family -------------------------------------------------
    "upright": {
        "osc": (("tri", 0, 0.62), ("sine", 1200, 0.22), ("sine", 1902, 0.08)),
        "env": {"a": 0.006, "tau": 1.05}, "lp": 2600, "gain": 0.9,
    },
    "digital": {
        "osc": (("tri", 0, 0.55), ("sine", 1200, 0.30), ("sine", 1902, 0.12),
                ("sine", 2400, 0.06)),
        "env": {"a": 0.004, "tau": 1.30}, "lp": 4500,
    },
    "lofi": {
        "osc": (("tri", -4, 0.60), ("sine", 1196, 0.25), ("sine", 1898, 0.09)),
        "env": {"a": 0.008, "tau": 0.95}, "lp": 3000, "noise": 0.012,
        "vib": (3.8, 0.004), "gain": 0.92,
    },
    "house": {
        "osc": (("tri", 0, 0.50), ("sine", 1200, 0.35), ("sine", 1902, 0.10),
                ("sine", 2400, 0.08)),
        "env": {"a": 0.002, "tau": 0.80}, "lp": 5200, "drive": 1.15,
    },
    "prepared": {
        "osc": (("tri", 0, 0.50), ("sine", 1200, 0.25), ("sine", 1732, 0.18),
                ("sine", 2946, 0.12)),
        "env": {"a": 0.005, "tau": 1.20}, "lp": 4200,
    },
    "dissonant": {
        "osc": (("tri", -5, 0.42), ("tri", 6, 0.40), ("sine", 1200, 0.22)),
        "env": {"a": 0.006, "tau": 1.40}, "lp": 3600, "vib": (0.9, 0.0015),
    },

    # ---- electric piano family ------------------------------------------
    "rhodes": {
        "fm": (14.0, 2.4, 0.22, 0.30, 0.55),
        "osc": (("sine", 0, 0.45), ("sine", 1200, 0.20)),
        "env": {"a": 0.004, "d": 0.5, "s": 0.40, "r": 0.30}, "lp": 4800,
        "gain": 0.85,
    },
    "rhodes_punch": {
        "fm": (14.0, 3.4, 0.14, 0.22, 0.60),
        "osc": (("sine", 0, 0.40), ("sine", 1200, 0.25)),
        "env": {"a": 0.002, "d": 0.35, "s": 0.35, "r": 0.25}, "lp": 5600,
        "drive": 1.25,
    },
    "wurlitzer": {
        "fm": (14.0, 1.6, 0.25, 0.20, 0.35),
        "osc": (("square", 0, 0.30), ("saw", 0, 0.15), ("sine", 0, 0.40)),
        "env": {"a": 0.003, "d": 0.45, "s": 0.35, "r": 0.25},
        "hp": 120, "lp": 4200, "drive": 1.4, "noise": 0.008,
    },
    "wurlitzer_bass": {
        "fm": (14.0, 1.8, 0.40, 0.22, 0.35),
        "osc": (("square", 0, 0.28), ("sine", 0, 0.40),
                ("sine", -1200, 0.30)),
        "env": {"a": 0.003, "d": 0.5, "s": 0.38, "r": 0.28},
        "lp": 3000, "drive": 1.5,
    },
    "clav_d6": {
        "osc": (("pulse", 0, 0.55), ("square", 0, 0.25), ("saw", 0, 0.15)),
        "env": {"a": 0.002, "d": 0.30, "s": 0.18, "r": 0.10},
        "lp": (2400, 2400), "drive": 2.2, "noise": 0.010,
    },
    "clav_funk": {
        "osc": (("pulse", -5, 0.50), ("pulse", 5, 0.30), ("square", 0, 0.20),
                ("saw", 0, 0.15)),
        "env": {"a": 0.001, "d": 0.22, "s": 0.12, "r": 0.08},
        "lp": (3800, 3800), "drive": 2.8, "noise": 0.008,
    },
    "electra": {
        "fm": (3.0, 0.9, 0.45, 0.35, 0.50),
        "osc": (("sine", 0, 0.50), ("sine", 1902, 0.15)),
        "env": {"a": 0.005, "d": 0.8, "s": 0.45, "r": 0.30}, "lp": 5200,
    },
    "fm_bell": {
        "fm": (14.0, 4.2, 0.12, 0.04, 0.70),
        "osc": (("sine", 0, 0.35), ("sine", 2400, 0.15)),
        "env": {"a": 0.002, "d": 0.6, "s": 0.20, "r": 0.25}, "lp": 6500,
    },
    "crystal_ep": {
        "fm": (7.0, 2.2, 0.55, 0.50, 0.55),
        "osc": (("sine", 0, 0.40),),
        "env": {"a": 0.006, "d": 1.0, "s": 0.55, "r": 0.40}, "lp": 6000,
        "vib": (5.2, 0.0015),
    },
    "tremolo_ep": {
        "fm": (14.0, 2.4, 0.22, 0.30, 0.55),
        "osc": (("sine", 0, 0.45), ("sine", 1200, 0.20)),
        "env": {"a": 0.004, "d": 0.5, "s": 0.40, "r": 0.30}, "lp": 4800,
        "trem": (5.6, 0.35), "gain": 0.85,
    },
    "octave_ep": {
        "fm": (14.0, 2.4, 0.22, 0.30, 0.50),
        "osc": (("sine", 0, 0.40), ("sine", -1200, 0.40),
                ("sine", 1200, 0.18)),
        "env": {"a": 0.004, "d": 0.5, "s": 0.40, "r": 0.30}, "lp": 4600,
    },
    "keys70s": {
        "osc": (("saw", 0, 0.45), ("square", 6, 0.25), ("sine", 0, 0.20)),
        "env": {"a": 0.008, "d": 0.7, "s": 0.40, "r": 0.25}, "lp": 3000,
        "drive": 1.2,
    },
    "warm_ep": {
        "fm": (14.0, 1.3, 0.40, 0.35, 0.45),
        "osc": (("sine", 0, 0.50),),
        "env": {"a": 0.006, "d": 0.9, "s": 0.50, "r": 0.35}, "lp": 3800,
        "gain": 0.9,
    },

    # ---- organ family (drawbar harmonic stacks) --------------------------
    "hammond": {
        "osc": (("sine", 0, 1.0), ("sine", 1200, 0.50), ("sine", 1902, 0.30),
                ("sine", 2400, 0.22), ("sine", 3102, 0.14),
                ("sine", 3600, 0.08)),
        "env": {"a": 0.004, "d": 0.05, "s": 0.95, "r": 0.12},
        "lp": 5200, "drive": 1.5, "noise": 0.006,
    },
    "leslie": {
        "osc": (("sine", 0, 1.0), ("sine", 1200, 0.50), ("sine", 1902, 0.30),
                ("sine", 2400, 0.22), ("sine", 3102, 0.14),
                ("sine", 3600, 0.08), ("sine", 4200, 0.06)),
        "env": {"a": 0.005, "d": 0.05, "s": 0.95, "r": 0.15},
        "lp": 5600, "drive": 1.9, "vib": (6.0, 0.005), "trem": (6.0, 0.22),
    },
    "jazz_organ": {
        "osc": (("sine", 0, 1.0), ("sine", 1200, 0.28), ("sine", 1902, 0.18),
                ("sine", 2400, 0.40), ("sine", 3102, 0.10)),
        "env": {"a": 0.008, "d": 0.05, "s": 0.90, "r": 0.15},
        "lp": 4200, "drive": 1.1, "vib": (4.6, 0.003),
    },
    "gospel_organ": {
        "osc": (("sine", 0, 1.0), ("sine", 1200, 0.60), ("sine", 1902, 0.40),
                ("sine", 2400, 0.30), ("sine", 3102, 0.20),
                ("sine", 3600, 0.12), ("sine", 4800, 0.08)),
        "env": {"a": 0.005, "d": 0.05, "s": 0.95, "r": 0.15},
        "lp": 5600, "drive": 2.3,
    },
    "farfisa": {
        "osc": (("square", 0, 0.55), ("saw", -6, 0.30), ("sine", 0, 0.35)),
        "env": {"a": 0.006, "d": 0.05, "s": 0.85, "r": 0.15},
        "lp": 3600, "drive": 1.7,
    },
    "transistor": {
        "osc": (("sine", 1200, 0.50), ("sine", 0, 0.45),
                ("sine", 2400, 0.20), ("sine", 1902, 0.15)),
        "env": {"a": 0.005, "d": 0.05, "s": 0.85, "r": 0.15},
        "lp": 6500, "drive": 1.1,
    },
    "pop_organ": {
        "osc": (("sine", 0, 0.60), ("sine", 1200, 0.30), ("sine", 1902, 0.15),
                ("sine", 2400, 0.10)),
        "env": {"a": 0.006, "d": 0.05, "s": 0.90, "r": 0.15}, "lp": 5200,
    },
    "chord_organ": {
        "osc": (("saw", 0, 0.28), ("square", 0, 0.28), ("sine", 0, 0.45)),
        "env": {"a": 0.012, "d": 0.08, "s": 0.80, "r": 0.18},
        "lp": 3200, "trem": (5.0, 0.12),
    },
    "home_organ": {
        "osc": (("square", 0, 0.30), ("sine", 0, 0.50)),
        "env": {"a": 0.014, "d": 0.08, "s": 0.80, "r": 0.18},
        "lp": 3000, "drive": 1.0,
    },

    # ---- guitar family ---------------------------------------------------
    "strat": {
        "osc": (("saw", 0, 0.45), ("saw", 6, 0.30), ("square", 0, 0.12)),
        "env": {"a": 0.003, "d": 0.8, "s": 0.35, "r": 0.20},
        "lp": 3400, "drive": 1.7, "noise": 0.010,
    },
    "rhythm_elec": {
        "osc": (("saw", -6, 0.40), ("saw", 6, 0.40), ("square", 0, 0.18)),
        "env": {"a": 0.003, "d": 0.9, "s": 0.40, "r": 0.20},
        "lp": 4000, "drive": 2.4, "noise": 0.008,
    },
    "strum": {
        "ks": {"damp": 0.9965, "blend": 0.55, "lp": 3200},
        "env": {"a": 0.002, "tau": 2.2}, "gain": 0.95,
    },
    "nylon_acoustic": {
        "ks": {"damp": 0.994, "blend": 0.40, "lp": 2600},
        "env": {"a": 0.002, "tau": 1.8},
    },
    "tremolo_elec": {
        "osc": (("saw", 0, 0.40), ("saw", 9, 0.30), ("sine", 0, 0.20)),
        "env": {"a": 0.004, "d": 0.8, "s": 0.40, "r": 0.22},
        "lp": 3800, "drive": 1.2, "trem": (5.2, 0.30),
    },

    # ---- bass family ------------------------------------------------------
    "precision": {
        "osc": (("square", 0, 0.55), ("sine", 0, 0.55), ("saw", 0, 0.12)),
        "env": {"a": 0.005, "d": 0.5, "s": 0.50, "r": 0.12},
        "lp": 900, "drive": 1.35,
    },
    "electric_bass": {
        "osc": (("sine", 0, 0.75), ("saw", 0, 0.18), ("square", 0, 0.10)),
        "env": {"a": 0.006, "d": 0.55, "s": 0.50, "r": 0.12}, "lp": 700,
    },
    "fingered_synth": {
        "osc": (("saw", 0, 0.50), ("sine", 0, 0.50)),
        "env": {"a": 0.004, "d": 0.45, "s": 0.45, "r": 0.12}, "lp": 950,
    },
    "sub_bass": {
        "osc": (("sine", 0, 0.90), ("sine", -1200, 0.45)),
        "env": {"a": 0.008, "d": 0.8, "s": 0.60, "r": 0.20}, "lp": 320,
    },
    "moog_bass": {
        "osc": (("saw", -9, 0.50), ("saw", 9, 0.50), ("square", 0, 0.18)),
        "env": {"a": 0.003, "d": 0.4, "s": 0.50, "r": 0.10},
        "lp": (750, 750), "drive": 1.9,
    },
    "reese_bass": {
        "osc": (("saw", -31, 0.50), ("saw", 31, 0.50), ("saw", 0, 0.25)),
        "env": {"a": 0.004, "d": 0.5, "s": 0.55, "r": 0.12},
        "lp": 560, "drive": 1.4, "vib": (0.7, 0.0008),
    },
    "acid_bass": {
        "osc": (("square", 0, 0.60), ("saw", 0, 0.15)),
        "env": {"a": 0.002, "d": 0.28, "s": 0.25, "r": 0.08},
        "lp": (1300, 1300), "drive": 3.2,
    },
    "violin_bass": {
        "osc": (("saw", 0, 0.28), ("sine", 0, 0.60), ("tri", 0, 0.18)),
        "env": {"a": 0.012, "d": 0.6, "s": 0.35, "r": 0.15}, "lp": 950,
    },
    "washtub": {
        "osc": (("sine", 0, 0.80), ("tri", 0, 0.18)),
        "env": {"a": 0.006, "d": 0.4, "s": 0.25, "r": 0.10},
        "lp": 420, "drive": 1.2, "noise": 0.020,
    },

    # ---- strings family ----------------------------------------------------
    "mellotron": {
        "osc": (("saw", -8, 0.28), ("saw", 8, 0.28), ("tri", 0, 0.20)),
        "env": {"a": 0.12, "d": 0.3, "s": 0.70, "r": 0.35},
        "lp": 2600, "noise": 0.012, "vib": (3.4, 0.005), "drive": 1.05,
    },

    # ---- brass family --------------------------------------------------------
    "cornet": {
        "osc": (("saw", 0, 0.45), ("saw", 5, 0.28), ("square", 0, 0.12)),
        "env": {"a": 0.030, "d": 0.25, "s": 0.75, "r": 0.15},
        "lp": 3800, "drive": 1.25, "vib": (5.4, 0.0018),
    },
    "bass_trombone": {
        "osc": (("saw", 0, 0.55), ("tri", 0, 0.30)),
        "env": {"a": 0.045, "d": 0.30, "s": 0.75, "r": 0.18},
        "lp": 2400, "drive": 1.15,
    },
    "brass_ensemble": {
        "osc": (("saw", -8, 0.30), ("saw", 8, 0.30), ("sine", -1200, 0.20),
                ("saw", 1200, 0.15)),
        "env": {"a": 0.050, "d": 0.30, "s": 0.80, "r": 0.20},
        "lp": 3200, "drive": 1.2, "vib": (4.6, 0.0022),
    },
    "brass_stack": {
        "osc": (("saw", -1200, 0.28), ("saw", 0, 0.50), ("saw", 1200, 0.28),
                ("square", 0, 0.15)),
        "env": {"a": 0.022, "d": 0.25, "s": 0.75, "r": 0.15},
        "lp": 3600, "drive": 1.55,
    },

    # ---- wind family -----------------------------------------------------------
    "melodica": {
        "osc": (("square", 0, 0.35), ("saw", 0, 0.18), ("sine", 0, 0.45)),
        "env": {"a": 0.030, "d": 0.20, "s": 0.80, "r": 0.12},
        "lp": 3600, "noise": 0.030,
    },
    "bass_flute": {
        "osc": (("sine", 0, 0.85), ("tri", 0, 0.12)),
        "env": {"a": 0.060, "d": 0.25, "s": 0.80, "r": 0.15},
        "lp": 2600, "noise": 0.040,
    },
    "alto_flute": {
        "osc": (("sine", 0, 0.88), ("tri", 0, 0.08)),
        "env": {"a": 0.050, "d": 0.25, "s": 0.80, "r": 0.15}, "noise": 0.035,
    },
    "dizi": {
        "osc": (("sine", 0, 0.70), ("tri", 0, 0.18)),
        "env": {"a": 0.035, "d": 0.20, "s": 0.80, "r": 0.12},
        "lp": 5200, "noise": 0.060, "vib": (6.5, 0.002),
    },
    "didgeridoo": {
        "osc": (("saw", -7, 0.28), ("saw", 7, 0.28), ("square", -1200, 0.20),
                ("sine", 0, 0.40)),
        "env": {"a": 0.080, "d": 0.40, "s": 0.90, "r": 0.30},
        "lp": 1300, "trem": (1.2, 0.08),
    },
    "kazoo": {
        "osc": (("square", 0, 0.45), ("saw", 0, 0.25)),
        "env": {"a": 0.020, "d": 0.20, "s": 0.75, "r": 0.10},
        "hp": 280, "lp": 2600, "drive": 3.6, "noise": 0.050,
    },
}


# ----------------------------------------------------------------------
# rendering helpers
# ----------------------------------------------------------------------
def midi_hz(midi):
    return 440.0 * 2.0 ** ((int(midi) - 69) / 12.0)


@lru_cache(maxsize=256)
def _low_coeffs(fc):
    wn = min(0.99, max(0.0005, float(fc) / (SR / 2.0)))
    return butter(2, wn, btype="low")


@lru_cache(maxsize=256)
def _high_coeffs(fc):
    wn = min(0.99, max(0.0005, float(fc) / (SR / 2.0)))
    return butter(2, wn, btype="high")


def _apply_filter(sig, cutoffs, kind):
    if not cutoffs:
        return sig
    if not isinstance(cutoffs, (tuple, list)):
        cutoffs = (cutoffs,)
    for fc in cutoffs:
        if fc and fc > 0:
            b, a = (_low_coeffs(fc) if kind == "lp" else _high_coeffs(fc))
            sig = lfilter(b, a, sig)
    return sig


def _wave(phase, name):
    if name == "sine":
        return np.sin(phase)
    if name == "tri":
        return (2.0 / math.pi) * np.arcsin(np.sin(phase))
    if name == "saw":
        return 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
    if name == "square":
        return np.sign(np.sin(phase))
    if name == "pulse":
        return np.where((phase / (2.0 * math.pi)) % 1.0 < 0.25, 1.0, -1.0)
    raise ValueError("unknown wave " + name)


def _frequencies(base, cents_list, t, vib):
    """Per-layer frequencies, optionally vibrato-modulated."""
    freqs = []
    for cents in cents_list:
        f = base * 2.0 ** (cents / 1200.0)
        if vib:
            rate, depth = vib
            f = f * (1.0 + depth * np.sin(2.0 * math.pi * rate * t))
        freqs.append(f)
    return freqs


def _phase(freqs, t):
    """Integrated phase for a list of (possibly time-varying) frequencies."""
    phases = []
    for f in freqs:
        if np.ndim(f) == 0:
            phases.append(2.0 * math.pi * float(f) * t)
        else:
            phases.append(2.0 * math.pi * np.cumsum(f) / SR)
    return phases


def _karplus(base, n, ks, rng):
    """Karplus-Strong plucked string, block-vectorised."""
    delay = max(2, int(SR / max(base, 20.0)))
    damp = float(ks.get("damp", 0.996))
    blend = float(ks.get("blend", 0.5))
    total = n + delay + 2
    buf = np.zeros(total)
    # One leading zero sample keeps the "previous-previous" slice in range.
    buf[1:1 + delay] = rng.uniform(-1.0, 1.0, delay)
    for start in range(1 + delay, total, delay):
        end = min(start + delay, total)
        width = end - start
        prev = buf[start - delay:start - delay + width]
        prev2 = buf[start - delay - 1:start - delay - 1 + width]
        buf[start:end] = damp * ((1.0 - blend) * prev + blend * prev2)
    sig = buf[1:1 + n].copy()
    # pick attack shaping
    a = max(1, int(0.002 * SR))
    sig[:a] *= np.linspace(0.0, 1.0, a)
    if ks.get("lp"):
        sig = _apply_filter(sig, (ks["lp"],), "lp")
    peak = float(np.max(np.abs(sig))) if sig.size else 0.0
    if peak > 0.9:
        sig *= 0.9 / peak
    return sig


def _envelope(n, env, gate_end, live, attack_ms=0.0, rel_scale=1.0):
    """Attack/decay (tau) or ADSR envelope ending in a smooth release."""
    t = np.arange(n) / SR
    attack = max(0.0005, float(env.get("a", 0.005)))
    if attack_ms > 0.0:
        attack = max(attack, attack_ms)
    tau = env.get("tau")
    if tau:
        ramp = np.minimum(t / attack, 1.0)
        decay = np.exp(-np.maximum(t - attack, 0.0)
                       / (float(tau) * rel_scale))
        return ramp * decay
    dec = float(env.get("d", 0.1))
    sust = float(env.get("s", 0.7))
    rel = max(0.02, float(env.get("r", 0.2)) * rel_scale)
    hold = float(env.get("hold", LIVE_HOLD if live else gate_end))
    if live:
        hold = max(hold, gate_end)
    gate_n = int(hold * SR)
    gate_n = max(1, min(gate_n, n))
    out = np.empty(n)
    a_n = max(1, min(int(attack * SR), gate_n))
    out[:a_n] = np.linspace(0.0, 1.0, a_n)
    d_n = max(0, min(int(dec * SR), gate_n - a_n))
    if d_n:
        out[a_n:a_n + d_n] = np.linspace(1.0, sust, d_n)
    out[a_n + d_n:gate_n] = sust
    if gate_n < n:
        out[gate_n:] = sust * np.exp(-(t[gate_n:] - hold) / rel)
    return out


def release_seconds(recipe_id):
    """Natural release length of a recipe, in seconds."""
    env = RECIPES[recipe_id].get("env", {})
    if env.get("tau"):
        return float(env["tau"])
    return max(0.05, float(env.get("r", 0.2)))


def baked_tail(recipe_id):
    """Seconds a rendered timed note keeps ringing past its gate length."""
    return max(0.3, release_seconds(recipe_id) * 3.0)


def render(recipe_id, midi, dur=1.0, live=False, fx=None):
    """Render one note as float32 mono numpy audio at SR.

    ``fx`` optionally carries per-track shaping from the style editor:
    ``attack`` (0-100, onset softening), ``release`` (0-100, ring-out
    scaling where 50 is neutral) and ``reverse`` (play the note
    backwards, a swell into a hard cut).
    """
    rec = RECIPES[recipe_id]
    midi = int(midi)
    dur = max(0.05, float(dur))
    fx = fx or {}
    attack_ms = float(fx.get("attack", 0.0)) / 100.0 * 0.25
    rel_scale = 0.2 + float(fx.get("release", 50.0)) / 100.0 * 1.6
    env_spec = rec.get("env", {"a": 0.005, "tau": 1.0})
    release = release_seconds(recipe_id) * rel_scale
    if live:
        total = float(env_spec.get("hold", LIVE_HOLD)) + max(1.5,
                                                             release * 3.0)
    else:
        total = dur + max(0.3, release * 3.0)
    n = max(64, int(total * SR))
    t = np.arange(n) / SR
    base = midi_hz(midi)
    rng = np.random.default_rng(0x5EED ^ midi)

    sig = np.zeros(n)
    if "ks" in rec:
        sig = _karplus(base, n, rec["ks"], rng)
    else:
        vib = rec.get("vib")
        osc = rec.get("osc", (("sine", 0, 1.0),))
        cents = [layer[1] for layer in osc]
        freqs = _frequencies(base, cents, t, vib)
        phases = _phase(freqs, t)
        for (name, _cents, level), phase in zip(osc, phases):
            sig += level * _wave(phase, name)
        fm = rec.get("fm")
        if fm:
            ratio, index, decay, sus_index, level = fm
            main = phases[0]
            mod = np.sin(2.0 * math.pi * base * ratio * t)
            dev = index * np.exp(-t / max(0.01, decay)) + sus_index
            sig += level * np.sin(main + dev * mod)
    noise = rec.get("noise", 0.0)
    if noise:
        nz = rng.uniform(-1.0, 1.0, n)
        if rec.get("lp"):
            nz = _apply_filter(nz, rec["lp"], "lp")
        sig += noise * nz

    sig = _apply_filter(sig, rec.get("lp"), "lp")
    sig = _apply_filter(sig, rec.get("hp"), "hp")
    drive = rec.get("drive", 0.0)
    if drive:
        sig = np.tanh(drive * sig) / math.tanh(drive)

    gate_end = dur if not live else float(env_spec.get("hold", LIVE_HOLD))
    sig = sig * _envelope(n, env_spec, gate_end, live,
                          attack_ms=attack_ms, rel_scale=rel_scale)

    trem = rec.get("trem")
    if trem:
        rate, depth = trem
        sig = sig * (1.0 + depth * np.sin(2.0 * math.pi * rate * t))

    sig *= float(rec.get("gain", 1.0))
    rev = float(fx.get("reverse", 0.0)) / 100.0
    if rev > 0:
        # 0-100% crossfades forward -> fully reversed; above 100% a
        # phase-inverted dry layer grows under the reversed note.  The
        # reversed layer is weighted down towards the end of the note:
        # unweighted, its loud reversed attack lands exactly where the
        # note cuts, and the swell-into-hard-cut read as an echo "delay"
        # hanging after every note.  The forward note keeps its natural
        # decay shape either way.
        fwd = sig
        rvs = fwd[::-1].copy()
        mix = min(rev, 1.0)
        weight = np.linspace(1.0, 0.0, n, dtype=np.float32)
        sig = (1.0 - mix) * fwd + mix * (rvs * weight)
        if rev > 1.0:
            sig += (rev - 1.0) * (-fwd)
    peak = float(np.max(np.abs(sig))) if sig.size else 0.0
    if peak > 0.92:
        sig *= 0.92 / peak
    fade = min(n, int(0.005 * SR))
    if fade > 1:
        sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    return np.nan_to_num(sig, nan=0.0).astype(np.float32)
