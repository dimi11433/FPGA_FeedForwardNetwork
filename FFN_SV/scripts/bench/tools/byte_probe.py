#!/usr/bin/env python3
"""
Is the chip reading our bytes, or only feeling the wire move?

Sends ONE byte at a time, each right after one of the chip's bursts, and records the next 10 bursts.
Repeats for several byte values, 5 times each, and prints a table.

  If the chip READS bytes: different byte values give different answers.
  If it only FEELS the wire: every byte value gives the same answer.

  python3 tools/byte_probe.py --note "chip 2"
  python3 tools/byte_probe.py --values 00 ff 0a 55 --repeat 10
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import time
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import ffn_uart_ladder as L  # noqa: E402


def wait_burst(s, timeout=1.0):
    buf, end = bytearray(), time.monotonic() + timeout
    while time.monotonic() < end:
        n = s.in_waiting
        if n:
            buf += s.read(n)
            if buf.endswith(L.BACKGROUND):
                return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=L.PORT)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--values", nargs="+", default=["00", "ff", "55", "aa", "0a", "02", "80"])
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--note", default="")
    a = ap.parse_args()

    s = L.open_port(a.port, a.baud)
    s.reset_input_buffer()
    if not wait_burst(s):
        sys.exit("No 0A 00 00 00 bursts seen: is the chip powered, clocked and out of reset?")
    rows = []
    for v in a.values:
        seen = Counter()
        for _ in range(a.repeat):
            L.read_for(s, 0.1)                    # let it settle
            wait_burst(s)
            s.write(bytes.fromhex(v))
            s.flush()
            got = L.read_for(s, 0.045)            # ~10 bursts
            for i in range(0, len(got) - 3, 4):
                seen[got[i:i + 4].hex(" ")] += 1
        rows.append({"sent": v, "answers": seen.most_common(4)})
        top = ", ".join(f"{g} x{n}" for g, n in seen.most_common(3))
        print(f"sent {v}:  {top}")
    s.close()

    out = HERE / "results"
    path = out / f"uart-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    with open(path, "w") as f:
        f.write(json.dumps({"time": dt.datetime.now().isoformat(), "note": a.note, "mode": "byteprobe"}) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("logged to", path)


if __name__ == "__main__":
    main()
