#!/usr/bin/env python3
"""
One line per UART run log, so you can see every result without reading JSON.

  python3 tools/summarize_logs.py                 # every uart-*.jsonl in results/
  python3 tools/summarize_logs.py --last 5        # only the 5 newest
  python3 tools/summarize_logs.py results/uart-20261203-181411.jsonl
"""
import argparse
import json
import pathlib
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent.parent
BG = bytes.fromhex("0a000000")


def summarize(path):
    lines = [json.loads(l) for l in open(path) if l.strip()]
    if not lines:
        return f"{path.name}: empty"
    head = lines[0]
    when = head.get("time", "")[:16].replace("T", " ")
    note = head.get("note", "")
    mode = head.get("mode", "?")
    if mode == "idle":
        rec = next((l for l in lines[1:] if "rx" in l), None)
        if not rec:
            return f"{when}  idle  (no data)  {note}"
        data = bytes.fromhex(rec["rx"])
        n = data.count(BG)
        per = f"one every {rec['idle_s'] / n * 1000:.2f} ms" if n else "no bursts"
        return f"{when}  idle {rec['idle_s']:.0f} s: {len(data)} bytes, {n} bursts ({per})  {note}"
    if mode in ("byteprobe", "stream"):
        return f"{when}  {mode}  ({len(lines) - 1} phases logged)  {note}"
    if mode == "rxlow":
        parts = [f"{p['phase']}: {p['bursts_0a']} 0A / {p['groups_00']} 00-groups" for p in lines[1:]]
        return f"{when}  RX-low test  " + " | ".join(parts) + f"  {note}"
    runs = [l for l in lines[1:] if "case" in l]
    if not runs:
        return f"{when}  {mode}  (no requests logged)  {note}"
    found = Counter(r["case"] for r in runs if r["found"])
    total = Counter(r["case"] for r in runs)
    cases = "  ".join(f"{c} {found[c]}/{total[c]}" for c in sorted(total))
    other = Counter(g for r in runs for g in r.get("other_after", []) for g in [g[:23]])
    extra = f"  other bytes seen: {', '.join(o for o, _ in other.most_common(3))}" if other else ""
    return f"{when}  answers found: {cases}{extra}  {note}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--last", type=int, default=0)
    a = ap.parse_args()
    files = [pathlib.Path(f) for f in a.files] or sorted((HERE / "results").glob("uart-*.jsonl"))
    if a.last:
        files = files[-a.last:]
    for f in files:
        try:
            print(summarize(f))
        except Exception as e:  # keep going past a broken log
            print(f"{f.name}: could not read ({e})")


if __name__ == "__main__":
    main()
