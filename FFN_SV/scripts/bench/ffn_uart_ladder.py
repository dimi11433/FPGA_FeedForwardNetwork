#!/usr/bin/env python3
"""
UART test ladder (T1-T6) for the BF16 FFN chip, through the CP2102.

The chip answers each 28-byte frame (W1, W2, x, b1, b2; BF16, low byte first)
with 4 bytes (y0, y1). It also sends an unsolicited "0A 00 00 00" stream, so
this script does not assume the first 4 bytes back are the answer. It records
every byte received before and after each request, then:
  * counts the background "0A 00 00 00" groups,
  * searches the post-request bytes for the expected 4-byte answer,
  * lists every 4-byte group that is NOT background (anything new the chip said).
"00 00 00 00" (T1) cannot occur inside the background stream, so it is
detectable too.

Wiring: CP2102 TXD -> chip pins 4+9 (10k pull-up to 3.3 V stays), CP2102 RXD
<- chip pin 3, CP2102 GND -> board ground. DTR/RTS are held off.

  python3 ffn_uart_ladder.py vectors                      # print the frames
  python3 ffn_uart_ladder.py idle --seconds 10            # listen only
  python3 ffn_uart_ladder.py tests --note "chip1 10MHz"   # T1..T6, 3 s apart
  python3 ffn_uart_ladder.py tests --case T2 --repeat 20
"""

import argparse
import datetime as dt
import json
import pathlib
import struct
import time

HERE = pathlib.Path(__file__).resolve().parent
PORT = "/dev/cu.usbserial-0001"
BACKGROUND = bytes.fromhex("0a000000")

ONE, NEG2, HALF, THREE, NEG8 = 0x3F80, 0xC000, 0x3F00, 0x4040, 0xC100


def frame(w1=(0, 0, 0, 0), w2=(0, 0, 0, 0), x=(0, 0), b1=(0, 0), b2=(0, 0)):
    return struct.pack("<14H", *w1, *w2, *x, *b1, *b2)


# Expected bytes are the checked-RTL answers from the Dec 1 deck (Session 3).
CASES = {
    "T1": ("all zero",       frame(),                                                   "00000000"),
    "T2": ("bias only",      frame(b2=(ONE, NEG2)),                                     "803f00c0"),
    "T3": ("lane check",     frame(b2=(HALF, THREE)),                                   "003f4040"),
    "T4": ("GeLU(1)",        frame(w2=(ONE, 0, 0, 0), b1=(ONE, NEG8)),                  "563f0000"),
    "T5": ("negatives",      frame(w2=(ONE, 0, 0, ONE), b1=(NEG8, NEG8), b2=(HALF, THREE)), "003f4040"),
    "T6": ("full path",      frame(w1=(ONE, 0, 0, ONE), w2=(ONE, 0, 0, ONE), x=(ONE, NEG8)), "563f0000"),
}


def groups_not_background(data):
    """Split on the background pattern and return whatever else was received."""
    out, i = [], 0
    while i < len(data):
        if data[i:i + 4] == BACKGROUND:
            i += 4
            continue
        j = i
        while j < len(data) and data[j:j + 4] != BACKGROUND:
            j += 1
        out.append(data[i:j].hex(" "))
        i = j
    return out


def open_port(port, baud=115200):
    import serial
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, baud, 0.05
    s.dtr = False
    s.rts = False
    s.open()
    return s


def paced_send(s, data, chunk=4, timeout=2.0):
    """Send `data` in small chunks, each right after a background burst ends,
    so no request byte overlaps the chip's own TX (TX->RX coupling corrupts it).
    The chip's frame assembler only counts bytes, so gaps between chunks are fine.
    Returns the bytes received while sending."""
    seen, i, buf, end = bytearray(), 0, bytearray(), time.monotonic() + timeout
    while i < len(data) and time.monotonic() < end:
        n = s.in_waiting
        if n:
            got = s.read(n)
            seen += got
            buf += got
            if buf.endswith(BACKGROUND):          # a burst just finished: send now
                s.write(data[i:i + chunk])
                s.flush()
                i += chunk
                buf.clear()
    if i < len(data):
        raise RuntimeError(f"paced send timed out after {i} bytes (no background bursts seen?)")
    return bytes(seen)


def read_for(s, seconds):
    end, buf = time.monotonic() + seconds, bytearray()
    while time.monotonic() < end:
        buf += s.read(4096)
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["vectors", "idle", "tests"])
    ap.add_argument("--port", default=PORT)
    ap.add_argument("--case", action="append", help="run only these cases (repeatable)")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--gap", type=float, default=3.0, help="seconds between requests")
    ap.add_argument("--pre", type=float, default=0.5, help="seconds recorded before each request")
    ap.add_argument("--post", type=float, default=1.0, help="seconds recorded after each request")
    ap.add_argument("--seconds", type=float, default=10.0, help="idle listen time")
    ap.add_argument("--paced", action="store_true",
                    help="send in chunks timed into the gaps between background bursts")
    ap.add_argument("--chunk", type=int, default=4, help="bytes per paced chunk")
    ap.add_argument("--baud", type=int, default=115200, help="host baud; chip baud = clock / 86")
    ap.add_argument("--note", default="")
    ap.add_argument("--out", default=str(HERE / "results"))
    a = ap.parse_args()

    names = a.case or list(CASES)
    if a.mode == "vectors":
        for n in names:
            desc, fr, exp = CASES[n]
            print(f"{n} {desc:<11} send {fr.hex(' ')}\n{'':15}expect {bytes.fromhex(exp).hex(' ')}")
        return

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    log = open(out / f"uart-{stamp}.jsonl", "w")
    print(f"Logging to {out / f'uart-{stamp}.jsonl'}")
    log.write(json.dumps({"time": dt.datetime.now().isoformat(), "note": a.note, "mode": a.mode}) + "\n")
    s = open_port(a.port, a.baud)

    if a.mode == "idle":
        data = read_for(s, a.seconds)
        other = groups_not_background(data)
        n_bg = data.count(BACKGROUND)
        period = f", one every {a.seconds / n_bg * 1000:.2f} ms" if n_bg else ""
        print(f"{len(data)} bytes in {a.seconds:.0f} s at {a.baud} baud, {n_bg} background groups{period}, "
              f"{len(other)} other chunks: {other[:10]}")
        log.write(json.dumps({"idle_s": a.seconds, "rx": data.hex()}) + "\n")
        return

    results = []
    for r in range(a.repeat):
        for n in names:
            desc, fr, exp = CASES[n]
            expect = bytes.fromhex(exp)
            s.reset_input_buffer()
            pre = read_for(s, a.pre)
            t_send = time.monotonic()
            during = b""
            if a.paced:
                during = paced_send(s, fr, chunk=a.chunk)
            else:
                s.write(fr)
                s.flush()
            post = during + read_for(s, a.post)
            found = expect in post
            offset = post.find(expect)
            other = groups_not_background(post)
            verdict = "FOUND" if found else "not seen"
            print(f"{n} {desc:<11} expect {expect.hex(' ')}  -> {verdict}"
                  f"{f' at byte {offset}' if found else ''};  new chunks after send: {other[:6]}"
                  f"  (bg before/after: {pre.count(BACKGROUND)}/{post.count(BACKGROUND)})")
            rec = {"run": r, "case": n, "during_len": len(during), "sent": fr.hex(), "expect": exp, "found": found, "offset": offset,
                   "pre": pre.hex(), "post": post.hex(), "other_after": other, "t_send": t_send}
            log.write(json.dumps(rec) + "\n")
            log.flush()
            results.append(rec)
            time.sleep(a.gap)
    s.close()

    print("\nSummary")
    for n in names:
        rs = [x for x in results if x["case"] == n]
        print(f"  {n}: expected answer seen in {sum(x['found'] for x in rs)}/{len(rs)} requests")


if __name__ == "__main__":
    main()
