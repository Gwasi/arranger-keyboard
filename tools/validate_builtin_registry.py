"""Validate the built-in instrument registry end to end.

Checks:
  1. Exactly 20 built-ins in every voice category.
  2. Unique keys, labels, and DLS (program, lsb) pairs; no overlap with the
     legacy voices' bank slots.
  3. Every DLS pair exists in gs_instruments.dls and loads through
     AVAudioUnitSampler (bank MSB 121).
  4. Every synth recipe exists and renders finite, audible audio.

Usage: .venv/bin/python tools/validate_builtin_registry.py
"""

import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "arranger_keyboard"))

import numpy as np

import synthrecipes
from builtin_instruments import (BUILTIN_BY_KEY, BUILTIN_CHOICES,
                                 BUILTIN_INSTRUMENTS, BUILTIN_CATEGORY_MAP)
from voices import CATEGORIES

BANK = ("/System/Library/Components/CoreAudio.component/Contents/"
        "Resources/gs_instruments.dls")
DRUM_FLAG = 0x80000000

# Legacy voices load these (program, lsb=0) slots; built-ins must not reuse
# them so every category entry is a distinct sound.
LEGACY_PROGRAMS = {0, 4, 48, 16, 81, 30, 28, 29, 24, 33, 64, 65, 66, 67}

failures = []


def check(cond, message):
    if not cond:
        failures.append(message)
        print("  FAIL:", message)


def bank_table():
    """(program, lsb, name) for every melodic instrument in the DLS."""
    with open(BANK, "rb") as fh:
        data = fh.read()

    def chunks(off, end):
        while off + 8 <= end:
            cid = data[off:off + 4]
            size = struct.unpack_from("<I", data, off + 4)[0]
            body = off + 8
            if size == 0xFFFFFFFF:
                size = struct.unpack_from("<Q", data, body)[0]
                body += 8
            nxt = body + size
            yield cid, body, size, nxt
            off = nxt + (size & 1)

    table = {}
    for cid, body, size, nxt in chunks(12, len(data)):
        if cid == b"LIST" and data[body:body + 4] == b"lins":
            for cid2, body2, size2, nxt2 in chunks(body + 4, nxt):
                if cid2 == b"LIST" and data[body2:body2 + 4] == b"ins ":
                    insh = None
                    name = "?"
                    for cid3, body3, size3, nxt3 in chunks(body2 + 4, nxt2):
                        if cid3 == b"insh":
                            insh = data[body3:body3 + size3]
                        elif cid3 == b"LIST" and data[body3:body3 + 4] == b"INFO":
                            for cid4, body4, size4, _ in chunks(body3 + 4, nxt3):
                                if cid4 == b"INAM":
                                    raw = data[body4:body4 + size4]
                                    if raw[:1] == b"\x00":
                                        name = raw[1:].decode(
                                            "utf-16-be", "replace")
                                    else:
                                        name = raw.decode("latin1")
                    if insh is None or len(insh) < 12:
                        continue
                    a, b, c = struct.unpack_from("<III", insh, 0)
                    if b & DRUM_FLAG:
                        continue
                    table[(c, (b >> 8) & 0xFF)] = name.strip()
    return table


def main():
    print("== structure ==")
    check(len(BUILTIN_INSTRUMENTS) == 200,
          "expected 200 built-ins, got %d" % len(BUILTIN_INSTRUMENTS))
    keys = [e[0] for e in BUILTIN_INSTRUMENTS]
    check(len(set(keys)) == len(keys), "duplicate built-in keys")
    labels = [e[1].lower() for e in BUILTIN_INSTRUMENTS]
    dupes = sorted({l for l in labels if labels.count(l) > 1})
    check(not dupes, "duplicate labels: %s" % dupes)
    for key, label in BUILTIN_CHOICES:
        check(key in BUILTIN_BY_KEY, "choice/key mismatch %s" % key)

    counts = {}
    for entry in BUILTIN_INSTRUMENTS:
        counts[entry[2]] = counts.get(entry[2], 0) + 1
    valid_cats = {k for k, _ in CATEGORIES}
    for cat, label in CATEGORIES:
        check(counts.get(cat, 0) == 20,
              "category %s has %s built-ins (need 20)"
              % (label, counts.get(cat, 0)))
    check(set(counts) <= valid_cats,
          "unknown categories: %s" % (set(counts) - valid_cats))
    check(set(BUILTIN_CATEGORY_MAP) == set(keys), "category map mismatch")

    print("== bank slots ==")
    table = bank_table()
    dls_entries = [e for e in BUILTIN_INSTRUMENTS if e[3][0] == "dls"]
    syn_entries = [e for e in BUILTIN_INSTRUMENTS if e[3][0] == "syn"]
    print("  %d DLS-backed, %d synth-backed" % (len(dls_entries),
                                                len(syn_entries)))
    seen = set()
    for entry in BUILTIN_INSTRUMENTS:
        kind = entry[3][0]
        if kind != "dls":
            continue
        a, b = entry[3][1], entry[3][2]
        check((a, b) not in seen, "duplicate DLS slot %s" % ((a, b),))
        seen.add((a, b))
        check(0 <= a <= 127, "program out of range: %s" % a)
        check(0 <= b <= 255, "lsb out of range: %s" % b)
        check((a, b) in table, "no bank instrument at %s" % ((a, b),))
        check(a not in LEGACY_PROGRAMS or b != 0,
              "slot %s collides with a legacy voice" % ((a, b),))

    print("== recipes ==")
    used_recipes = {e[3][1] for e in syn_entries}
    check(used_recipes <= set(synthrecipes.RECIPES),
          "missing recipes: %s" % (used_recipes - set(synthrecipes.RECIPES)))
    for recipe in sorted(used_recipes):
        sig = synthrecipes.render(recipe, 60, 0.8)
        check(np.isfinite(sig).all(), "non-finite audio: %s" % recipe)
        check(float(np.max(np.abs(sig))) > 0.02, "silent recipe: %s" % recipe)
        sig_live = synthrecipes.render(recipe, 60, 0.8, live=True)
        check(np.isfinite(sig_live).all(), "non-finite live audio: %s" % recipe)

    print("== DLS load test ==")
    import AVFoundation as av
    from Foundation import NSURL
    url = NSURL.fileURLWithPath_(BANK)
    sampler = av.AVAudioUnitSampler.alloc().init()
    loaded = 0
    for (prog, lsb) in sorted(seen):
        ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
            url, prog, 121, lsb, None)
        if not ok:
            failures.append("load failed %s: %s" % ((prog, lsb), err))
        loaded += 1
        if loaded % 40 == 0:
            print("  loaded %d/%d" % (loaded, len(seen)), flush=True)
    print("  all %d slots exercised" % loaded)

    print()
    if failures:
        print("VALIDATION FAILED (%d problem(s))" % len(failures))
        return 1
    print("VALIDATION PASSED: 20 built-ins in each of %d categories"
          % len(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
