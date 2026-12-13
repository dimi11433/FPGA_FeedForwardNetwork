#!/usr/bin/env python3
"""
Send your own request to the chip and see what comes back.

Give the numbers in plain decimal (they are converted to BF16 for you), or
give the 28 raw bytes in hex. Anything you leave out is 0.

  python3 tools/send_frame.py --b2 1 -2                         # same as T2
  python3 tools/send_frame.py --w1 1 0 0 1 --w2 1 0 0 1 --x 1 -8 # same as T6
  python3 tools/send_frame.py --hex "00 00 ... 80 3f 00 c0"      # 28 bytes
  python3 tools/send_frame.py --b2 1 -2 --dry                    # only print the bytes

It sends in 4-byte chunks between the chip's own 0A 00 00 00 bursts (paced),
listens for 1 s, and prints every 4-byte group that is not a background burst.
Each run is logged to results/uart-<time>.jsonl like the ladder script.
"""
import argparse
import datetime as dt
import json
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import ffn_uart_ladder as L  # noqa: E402


def bf16(v):
    """float -> BF16 bit pattern, round to nearest even."""
    u = struct.unpack("<I", struct.pack("<f", float(v)))[0]
    return ((u + 0x7FFF + ((u >> 16) & 1)) >> 16) & 0xFFFF


def bf16_to_float(h):
    return struct.unpack("<f", struct.pack("<I", h << 16))[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--w1", nargs=4, type=float, default=[0] * 4, metavar="N")
    ap.add_argument("--w2", nargs=4, type=float, default=[0] * 4, metavar="N")
    ap.add_argument("--x", nargs=2, type=float, default=[0] * 2, metavar="N")
    ap.add_argument("--b1", nargs=2, type=float, default=[0] * 2, metavar="N")
    ap.add_argument("--b2", nargs=2, type=float, default=[0] * 2, metavar="N")
    ap.add_argument("--hex", help="28 raw bytes instead of the numbers above")
    ap.add_argument("--expect", help="4 bytes you expect back, in hex (optional)")
    ap.add_argument("--port", default=L.PORT)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--listen", type=float, default=1.0, help="seconds to listen after sending")
    ap.add_argument("--unpaced", action="store_true", help="send all 28 bytes at once")
    ap.add_argument("--dry", action="store_true", help="print the bytes and stop")
    ap.add_argument("--note", default="")
    a = ap.parse_args()

    if a.hex:
        fr = bytes.fromhex(a.hex.replace(" ", ""))
        if len(fr) != 28:
            sys.exit(f"--hex needs 28 bytes, got {len(fr)}")
    else:
        vals = [*a.w1, *a.w2, *a.x, *a.b1, *a.b2]
        fr = struct.pack("<14H", *(bf16(v) for v in vals))
    print("send  ", fr.hex(" "))
    if a.expect:
        print("expect", bytes.fromhex(a.expect.replace(" ", "")).hex(" "))
    if a.dry:
        return

    s = L.open_port(a.port, a.baud)
    s.reset_input_buffer()
    pre = L.read_for(s, 0.3)
    if a.unpaced:
        s.write(fr)
        s.flush()
        during = b""
    else:
        during = L.paced_send(s, fr)
    post = during + L.read_for(s, a.listen)
    s.close()

    other = L.groups_not_background(post)
    print(f"bursts before/after: {pre.count(L.BACKGROUND)}/{post.count(L.BACKGROUND)}")
    print("not background:", other if other else "nothing")
    found = None
    if a.expect:
        found = bytes.fromhex(a.expect.replace(" ", "")) in post
        print("expected answer:", "FOUND" if found else "not seen")
    for g in other:
        b = bytes.fromhex(g.replace(" ", ""))
        if len(b) == 4:
            y0, y1 = struct.unpack("<2H", b)
            print(f"  {g}  as BF16: y0 = {bf16_to_float(y0):g}, y1 = {bf16_to_float(y1):g}")

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"uart-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    with open(path, "w") as f:
        f.write(json.dumps({"time": dt.datetime.now().isoformat(), "note": a.note, "mode": "tests"}) + "\n")
        f.write(json.dumps({"run": 0, "case": "custom", "during_len": len(during), "sent": fr.hex(),
                            "expect": a.expect or "", "found": bool(found), "offset": -1,
                            "pre": pre.hex(), "post": post.hex(), "other_after": other}) + "\n")
    print("logged to", path)


if __name__ == "__main__":
    main()
