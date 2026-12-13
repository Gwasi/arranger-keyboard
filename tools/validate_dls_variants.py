"""Validate that every melodic instrument in gs_instruments.dls can be loaded
via (program, bankMSB=121, bankLSB) with bankLSB = (insh.u32_4 >> 8) & 0xFF.

Prints a summary: total instruments, distinct (program, lsb) pairs, and any
load failures.  Also dumps the full table for registry curation.
"""

import struct
import sys

import AVFoundation as av
from Foundation import NSURL

PATH = ("/System/Library/Components/CoreAudio.component/Contents/"
        "Resources/gs_instruments.dls")

DRUM_FLAG = 0x80000000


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


def parse_table():
    instruments = []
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
                                            "utf-16-be", "replace").rstrip("\x00 ")
                                    else:
                                        name = raw.decode("latin1").rstrip("\x00 ")
                    if insh is None or len(insh) < 12:
                        continue
                    a, b, c = struct.unpack_from("<III", insh, 0)
                    instruments.append({
                        "group": a, "raw4": b, "program": c,
                        "name": name.strip(),
                        "drum": bool(b & DRUM_FLAG),
                        "lsb": (b >> 8) & 0xFF,
                    })
    return instruments


def main():
    global data
    with open(PATH, "rb") as fh:
        data = fh.read()
    instruments = parse_table()
    melodic = [i for i in instruments if not i["drum"]]
    drums = [i for i in instruments if i["drum"]]
    print("instruments: %d (melodic %d, drum kits %d)"
          % (len(instruments), len(melodic), len(drums)))

    # distinct (program, lsb) pairs among melodic
    pairs = {}
    for i in melodic:
        pairs.setdefault((i["program"], i["lsb"]), []).append(i["name"])
    dup = {k: v for k, v in pairs.items() if len(v) > 1}
    print("distinct melodic (program, lsb) pairs:", len(pairs))
    if dup:
        print("DUPLICATE pairs:", dup)

    # sanity: programs 0-127, lsb 0-255
    bad = [i for i in melodic if not (0 <= i["program"] <= 127)
           or not (0 <= i["lsb"] <= 255)]
    print("out-of-range entries:", len(bad), bad[:5])

    url = NSURL.fileURLWithPath_(PATH)
    sampler = av.AVAudioUnitSampler.alloc().init()
    fails = []
    for idx, (prog, lsb) in enumerate(sorted(pairs)):
        try:
            ok, err = sampler.loadSoundBankInstrumentAtURL_program_bankMSB_bankLSB_error_(
                url, prog, 121, lsb, None)
        except Exception as exc:
            ok, err = False, exc
        if not ok:
            fails.append((prog, lsb, str(err)[:80]))
        if (idx + 1) % 50 == 0:
            print("  checked %d/%d" % (idx + 1, len(pairs)), flush=True)
    print("load failures:", len(fails))
    for f in fails[:20]:
        print("   ", f)

    # dump the curated table for registry building
    with open("tools/dls_instruments.txt", "w", encoding="utf-8") as fh:
        for prog, lsb in sorted(pairs):
            names = ", ".join(pairs[(prog, lsb)])
            fh.write("%3d %3d  %s\n" % (prog, lsb, names))
    print("wrote tools/dls_instruments.txt")

    # per-program counts
    from collections import Counter
    cnt = Counter(i["program"] for i in melodic)
    print("programs with variants:")
    for prog in sorted(cnt):
        if cnt[prog] > 1:
            names = [i["name"] for i in melodic if i["program"] == prog]
            print("  %3d x%d: %s" % (prog, cnt[prog], " | ".join(names)))


if __name__ == "__main__":
    sys.exit(main())
