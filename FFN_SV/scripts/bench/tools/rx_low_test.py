#!/usr/bin/env python3
"""
Hold the chip's RX pins LOW and see what the chip does. One run, three phases:

  1. normal  : RX idle high (as always)           -> expect 0A 00 00 00 every ~3.9 ms
  2. rx LOW  : CP2102 sends a "break" (TXD held at 0 V on pins 4+9)
  3. normal  : back to idle high

What each answer means (from simulating the taped-out design):

  phase 2 shows 00 00 00 00 every ~2.3 ms -> the receiver reads the pin correctly; a low line
                                              looks like endless 0x00 bytes, exactly like the sim
  phase 2 goes silent                     -> the chip sees RX upside down (inverted)
  phase 2 is the same as phase 1          -> the receiver does not see the pin at all
  anything else                           -> write it down; it is new information

  python3 tools/rx_low_test.py --note "chip 2, baseline"
  python3 tools/rx_low_test.py --seconds 5 --baud 57600 --note "5 MHz"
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


def describe(name, data, secs):
    groups = Counter(data[i:i + 4].hex(" ") for i in range(0, len(data) - 3, 4))
    bursts = data.count(L.BACKGROUND)
    zeros = data.count(bytes(4))
    top = ", ".join(f"{g} x{n}" for g, n in groups.most_common(3)) or "nothing"
    print(f"{name:8s} {secs:.0f} s: {len(data):6d} bytes | 0A-bursts {bursts:5d} | "
          f"00000000 groups {zeros:5d} | most common: {top}")
    return {"phase": name, "seconds": secs, "bytes": len(data), "bursts_0a": bursts,
            "groups_00": zeros, "top": groups.most_common(5), "rx": data[:20000].hex()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=L.PORT)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=3.0, help="length of each phase")
    ap.add_argument("--note", default="")
    a = ap.parse_args()

    s = L.open_port(a.port, a.baud)
    s.reset_input_buffer()
    rec = [describe("normal", L.read_for(s, a.seconds), a.seconds)]

    s.break_condition = True          # CP2102 TXD -> 0 V, so pins 4 and 9 are held low
    time.sleep(0.05)
    rec.append(describe("rx LOW", L.read_for(s, a.seconds), a.seconds))
    s.break_condition = False
    time.sleep(0.05)

    rec.append(describe("normal", L.read_for(s, a.seconds), a.seconds))
    s.close()

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"uart-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    with open(path, "w") as f:
        f.write(json.dumps({"time": dt.datetime.now().isoformat(), "note": a.note, "mode": "rxlow"}) + "\n")
        for r in rec:
            f.write(json.dumps(r) + "\n")
    print("logged to", path)
    print("Tip: put scope CH1 on pin 4 to confirm it really sits at 0 V during phase 2.")


if __name__ == "__main__":
    main()
