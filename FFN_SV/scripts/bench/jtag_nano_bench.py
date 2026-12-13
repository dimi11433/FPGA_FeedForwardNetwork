#!/usr/bin/env python3
"""
Bench driver for the BF16 FFN chip's JTAG port, through the Arduino Nano
running ~/Documents/Arduino/ffn_jtag_nano (open-drain, never drives 5 V).

Every command, every Nano reply, and (optionally) every byte the chip sends
on its UART TX pin is logged with a timestamp to results/<session>.jsonl and
a readable results/<session>.log, so the run can go straight into the deck.

Examples
  python3 jtag_nano_bench.py run release tdo
  python3 jtag_nano_bench.py bringup --uart /dev/cu.usbserial-0001
  python3 jtag_nano_bench.py loop idcode --every 2 --count 30     # slow, for scope Single
  python3 jtag_nano_bench.py run "status 20" --note "after reset"

Ports default to the Nano on /dev/cu.usbserial-110. --uart opens the CP2102
read-only (DTR and RTS held off) and only listens to the chip's TX pin.
"""

import argparse
import datetime as dt
import json
import pathlib
import sys
import threading
import time

import serial

HERE = pathlib.Path(__file__).resolve().parent
NANO_PORT = "/dev/cu.usbserial-110"

# The standard first-contact sequence. trst 0/1 clears IR and CONTROL, which
# only TRST_N resets in jtag_tap.sv / jtag_debug_regs.sv.
BRINGUP = ["release", "tdo", "trst 0", "trst 1", "control 0",
           "idcode", "bypass", "status 5", "pipe", "in"]


class Log:
    def __init__(self, out_dir, note):
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.jsonl = open(out_dir / f"{stamp}.jsonl", "a")
        self.text = open(out_dir / f"{stamp}.log", "a")
        self.t0 = time.monotonic()
        self.lock = threading.Lock()
        print(f"Logging to {out_dir / stamp}.log/.jsonl")
        self.write("note", note or "")

    def write(self, kind, data):
        now = dt.datetime.now().isoformat(timespec="milliseconds")
        rel = time.monotonic() - self.t0
        with self.lock:
            self.jsonl.write(json.dumps({"time": now, "t": round(rel, 4), "kind": kind, "data": data}) + "\n")
            self.jsonl.flush()
            for line in str(data).splitlines() or [""]:
                msg = f"[{rel:9.3f}s] {kind:<6} {line}"
                self.text.write(msg + "\n")
                print(msg)
            self.text.flush()


class UartListener(threading.Thread):
    """Read-only logger for the chip's UART TX (CP2102 RXD on pin 3)."""

    def __init__(self, port, log):
        super().__init__(daemon=True)
        self.log = log
        self.stop = threading.Event()
        self.total = 0
        self.ser = serial.Serial()
        self.ser.port, self.ser.baudrate, self.ser.timeout = port, 115200, 0.05
        self.ser.dtr = False      # never pulse reset if DTR is wired to pin 37
        self.ser.rts = False
        self.ser.open()
        self.ser.reset_input_buffer()

    def run(self):
        buf, last = bytearray(), time.monotonic()
        while not self.stop.is_set():
            chunk = self.ser.read(256)
            now = time.monotonic()
            if chunk:
                buf += chunk
                self.total += len(chunk)
                last = now
            # flush a group after 2 ms of quiet (one 4-byte burst ~350 us)
            if buf and now - last > 0.002:
                self.log.write("uart", buf.hex(" "))
                buf.clear()
        if buf:
            self.log.write("uart", buf.hex(" "))
        self.ser.close()


class Nano:
    def __init__(self, port, log):
        self.log = log
        self.ser = serial.Serial(port, 115200, timeout=0.1)
        time.sleep(2.5)                       # opening the port resets the Nano
        banner = self.ser.read(1000).decode(errors="replace").strip()
        log.write("nano", banner or "(no banner)")
        if "FFN JTAG helper" not in banner:
            sys.exit("Nano did not answer with the ffn_jtag_nano banner; check the port and sketch.")

    def cmd(self, line, quiet_s=0.4, max_s=30):
        self.log.write("send", line)
        self.ser.write((line + "\n").encode())
        out, start, last = bytearray(), time.monotonic(), time.monotonic()
        while time.monotonic() - start < max_s:
            chunk = self.ser.read(512)
            if chunk:
                out += chunk
                last = time.monotonic()
            elif out and time.monotonic() - last > quiet_s:
                break
        text = out.decode(errors="replace").strip()
        self.log.write("nano", text or "(no reply)")
        return text

    def close(self):
        self.ser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nano", default=NANO_PORT)
    ap.add_argument("--uart", help="CP2102 port to log chip TX, e.g. /dev/cu.usbserial-0001")
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--note", default="", help="conditions: supply volts, clock, chip number")
    ap.add_argument("--gap", type=float, default=0.5, help="seconds between commands")
    ap.add_argument("--listen", type=float, default=0, help="extra seconds to keep logging UART at the end")
    sub = ap.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run", help="send the given commands once, in order")
    r.add_argument("cmds", nargs="+")
    sub.add_parser("bringup", help="release, tdo, trst, control 0, idcode, bypass, status, pipe, in")
    lp = sub.add_parser("loop", help="repeat one command slowly (scope Single captures)")
    lp.add_argument("cmd")
    lp.add_argument("--every", type=float, default=2.0)
    lp.add_argument("--count", type=int, default=30)
    a = ap.parse_args()

    log = Log(pathlib.Path(a.out), a.note)
    log.write("info", f"mode={a.mode} nano={a.nano} uart={a.uart}")
    uart = None
    if a.uart:
        uart = UartListener(a.uart, log)
        uart.start()
    nano = Nano(a.nano, log)
    try:
        if a.mode == "loop":
            for i in range(a.count):
                log.write("info", f"loop {i + 1}/{a.count}")
                nano.cmd(a.cmd)
                time.sleep(a.every)
        else:
            for c in (a.cmds if a.mode == "run" else BRINGUP):
                nano.cmd(c)
                time.sleep(a.gap)
        if a.listen:
            time.sleep(a.listen)
    except KeyboardInterrupt:
        log.write("info", "stopped by Ctrl-C")
    finally:
        nano.cmd("release")                   # always leave the lines to the pull-ups
        nano.close()
        if uart:
            uart.stop.set()
            uart.join(1)
            log.write("info", f"UART bytes received from chip: {uart.total}")


if __name__ == "__main__":
    main()
