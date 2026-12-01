"""Build small drum-only SF2 files from FluidR3 GM (MIT licensed).

Usage: python tools/make_drum_sf2.py /path/to/FluidR3_GM.sf2
Outputs arranger_keyboard/drumkits/*.sf2

Only the samples referenced by a kit's preset are copied, so each file is a
few hundred kilobytes instead of the 140 MB original bank.
"""

import os
import struct
import sys

from sf2utils.sf2parse import Sf2File

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "arranger_keyboard", "drumkits")

# FluidR3 GM percussion presets: program -> (file name, program label)
KITS_FLUID = {
    0: ("standard.sf2", "Standard"),
    1: ("standard1.sf2", "Standard 1"),
    2: ("standard2f.sf2", "Standard 2"),
    10: ("room2.sf2", "Room 2"),
    18: ("power2.sf2", "Power 2"),
    8: ("room.sf2", "Room"),
    9: ("room1.sf2", "Room 1"),
    16: ("power.sf2", "Power"),
    17: ("power1.sf2", "Power 1"),
    24: ("electronic.sf2", "Electronic"),
    25: ("analog808.sf2", "Analog 808"),
    32: ("jazz.sf2", "Jazz"),
    33: ("jazz1.sf2", "Jazz 1"),
    40: ("brush.sf2", "Brush"),
    41: ("brush1.sf2", "Brush 1"),
    48: ("orchestra.sf2", "Orchestra"),
}

# GeneralUser GS supplies SFX and the CM-64 retro kit.  Its 808/909 and
# Dance kits were removed because their samples clipped in the app.
KITS_GU = {
    8: ("guroom.sf2", "Room Kit (GU)"),
    24: ("guelectronic.sf2", "Electronic Kit (GU)"),
    56: ("sfx.sf2", "SFX"),
    127: ("cm64.sf2", "CM-64/32L"),
}

# ChaosBank (CC0) supplies clean electronic kits: TR-909 for hip-hop/trap and
# the SC-88P electronic kit for dance/EDM.
KITS_CHAOS = {
    0: ("sc88std.sf2", "SC-88 Standard"),
    8: ("sc88room.sf2", "SC-88 Room"),
    16: ("sc88power.sf2", "SC-88 Power"),
    24: ("dance.sf2", "Drum [Elec]"),
    30: ("analog909.sf2", "Drum [TR909]"),
    32: ("sc88jazz.sf2", "SC-88 Jazz"),
    40: ("sc88brush.sf2", "SC-88 Brush"),
}

EOP_GEN = struct.pack("<HH", 0, 0)
EOP_MOD = struct.pack("<HHHHH", 0, 0, 0, 0, 0)


def chunk(cid, data):
    if len(data) % 2:
        data += b"\0"
    return cid + struct.pack("<I", len(data)) + data


def list_chunk(name, data):
    return chunk(b"LIST", name + data)


def name20(text):
    return (text or "")[:19].encode("latin-1", "replace").ljust(20, b"\0")


def name16(text):
    return (text or "")[:15].encode("latin-1", "replace").ljust(16, b"\0")


def gens_bytes(bag, overrides=None, extra=None):
    values = dict((oper, gen.amount) for oper, gen in bag.gens.items())
    values.update(overrides or {})
    values.update(extra or {})
    return b"".join(struct.pack("<HH", oper, values[oper] & 0xFFFF)
                    for oper in sorted(values))


def mods_bytes(bag):
    out = b""
    for mod in bag.mods:
        out += struct.pack("<HHHHH", mod.src_oper, mod.dest_oper,
                           mod.amount, mod.amount_src_oper, mod.trans_oper)
    return out


def build(sf2, preset):
    """Return the bytes of a compact SF2 containing a single drum preset."""
    inst_ids = {}
    for bag in preset.bags:
        inst = bag.instrument
        if inst is not None and id(inst) not in inst_ids:
            inst_ids[id(inst)] = len(inst_ids)
    instruments = [None] * len(inst_ids)
    for bag in preset.bags:
        inst = bag.instrument
        if inst is not None:
            instruments[inst_ids[id(inst)]] = inst

    sample_ids = {}
    samples = []
    for inst in instruments:
        for ibag in inst.bags:
            sample = ibag.sample
            if sample is not None and id(sample) not in sample_ids:
                sample_ids[id(sample)] = len(samples)
                samples.append(sample)

    # ---- sdta: copy only the samples this kit uses ----
    smpl = b""
    shdrs = []
    for sample in samples:
        data = sample.raw_sample_data
        start = len(smpl) // 2
        smpl += data
        count = len(data) // 2
        loop_start = start + max(0, sample.start_loop - sample.start)
        loop_end = start + max(0, sample.end_loop - sample.start)
        shdrs.append(struct.pack(
            "<20sIIIIIBbHH", name16(sample.name), start, start + count,
            min(loop_start, start + count), min(loop_end, start + count),
            int(sample.sample_rate),
            max(0, min(127, int(sample.original_pitch or 0))),
            max(-128, min(127, int(sample.pitch_correction or 0))),
            int(sample.sample_link or 0), int(sample.sample_type or 1)))
    shdrs.append(struct.pack("<20sIIIIIBbHH", b"EOOP", len(smpl) // 2,
                             len(smpl) // 2, len(smpl) // 2,
                             len(smpl) // 2, 44100, 0, 0, 0, 0))
    sdta = list_chunk(b"sdta", chunk(b"smpl", smpl))

    # ---- pdta ----
    pgen = b""
    pmod = b""
    pbag = b""
    gen_count = mod_count = 0
    for bag in preset.bags:
        inst = bag.instrument
        extra = {41: inst_ids[id(inst)]} if inst is not None else None
        bag_gen_bytes = gens_bytes(bag, extra=extra)
        pgen += bag_gen_bytes
        pmod += mods_bytes(bag)
        pbag += struct.pack("<HH", gen_count, mod_count)
        gen_count += len(bag_gen_bytes) // 4
        mod_count += len(mods_bytes(bag)) // 10
    pgen += EOP_GEN
    pmod += EOP_MOD
    pbag += struct.pack("<HH", gen_count, mod_count)

    # One preset per file at program 0 so AVAudioUnitSampler can load it with
    # bankMSB 120 / program 0 for every kit.
    phdr = struct.pack("<20sHHHIII", name20(preset.name), 0, 128, 0, 0, 0, 0)
    eop_pbag = len(pbag) // 4 - 1
    phdr += struct.pack("<20sHHHIII", b"EOOP", 0, 0, eop_pbag, 0, 0, 0)

    igen = b""
    imod = b""
    ibag = b""
    inst_records = b""
    inst_gen_count = inst_mod_count = inst_bag_count = 0
    for inst in instruments:
        inst_records += struct.pack("<20sH", name20(inst.name), inst_bag_count)
        for ib in inst.bags:
            sample = ib.sample
            overrides = {}
            if sample is not None:
                overrides[53] = sample_ids[id(sample)]
            gen_bytes = gens_bytes(ib, overrides)
            mod_bytes = mods_bytes(ib)
            igen += gen_bytes
            imod += mod_bytes
            ibag += struct.pack("<HH", inst_gen_count, inst_mod_count)
            inst_gen_count += len(gen_bytes) // 4
            inst_mod_count += len(mod_bytes) // 10
            inst_bag_count += 1
    inst_records += struct.pack("<20sH", b"EOOP", inst_bag_count)
    igen += EOP_GEN
    imod += EOP_MOD
    ibag += struct.pack("<HH", inst_gen_count, inst_mod_count)

    pdta = (chunk(b"phdr", phdr) + chunk(b"pbag", pbag)
            + chunk(b"pmod", pmod) + chunk(b"pgen", pgen)
            + chunk(b"inst", inst_records) + chunk(b"ibag", ibag)
            + chunk(b"imod", imod) + chunk(b"igen", igen)
            + chunk(b"shdr", b"".join(shdrs)))

    info = (chunk(b"ifil", struct.pack("<HH", 2, 1))
            + chunk(b"isng", b"EMU8000\0")
            + chunk(b"INAM", (preset.name + "\0").encode("latin-1", "replace")))
    body = list_chunk(b"INFO", info) + sdta + list_chunk(b"pdta", pdta)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"sfbk" + body


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: make_drum_sf2.py /path/to/FluidR3_GM.sf2")
    source = sys.argv[1]
    lower = source.lower()
    if "generaluser" in lower:
        kits = KITS_GU
    elif "chaos" in lower:
        kits = KITS_CHAOS
    else:
        kits = KITS_FLUID
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(source, "rb") as handle:
        sf2 = Sf2File(handle)
        presets = {}
        for preset in sf2.presets:
            bank = getattr(preset, "bank", None)
            program = getattr(preset, "preset", None)
            if bank == 128 and program in kits:
                presets[program] = preset
        for program, (filename, _label) in sorted(kits.items()):
            preset = presets.get(program)
            if preset is None:
                print("missing preset", program)
                continue
            data = build(sf2, preset)
            path = os.path.join(OUT_DIR, filename)
            with open(path, "wb") as out:
                out.write(data)
            print("%-18s %7.1f KB" % (filename, len(data) / 1024.0))


if __name__ == "__main__":
    main()
