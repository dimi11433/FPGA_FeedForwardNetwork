# Why doesn't the UART work? (root-cause notes, Dec 7)

## 1. What the chip is supposed to do

Think of the chip as a calculator you talk to over one wire in and one wire out.

1. **Listen.** The RX pin (pins 4 and 9) carries bytes at 115200 baud. The **receiver** (`uart_rx`) turns
   the wiggles back into bytes. It needs the 10 MHz clock: 86 clock ticks = one bit.
2. **Collect.** The **packer** (`uart_wrapper`) counts bytes until it has 28, then sorts them into
   14 numbers: W1 (4), W2 (4), x (2), b1 (2), b2 (2). Each number is BF16 (2 bytes, low byte first).
3. **Compute.** The **math engine** (`top`: two MAC layers + GELU) works out
   `y = W2 · GELU(W1 · x + b1) + b2`, which gives 2 numbers. This takes a few dozen clock ticks.
4. **Answer.** The **sender** (`uart_tx_serializer` + `uart_tx`) sends 4 bytes back on TX (pins 1 and 3):
   y0 low, y0 high, y1 low, y1 high.
5. **Then go quiet** and wait for the next 28 bytes. **With nothing sent to it, a working chip is silent.**

On the side: JTAG (pins 24/25/26/32/33) is a "look inside" port, and SE (pin 43) switches the flip-flops into
scan-test mode. Neither is needed for the UART to work.

In simulation the taped-out design does all of this correctly: T2 in, `80 3f 00 c0` out (`sim/tb_rx_faults.sv`, MODE 0).

## 2. What the chip actually does

- It talks without being asked: `0A 00 00 00` about every 3.9 ms (~39,000 clocks), and it never stops.
- It never sends a right answer (0 of 130+ requests, three chips).
- Reset stops it and it starts again the same way. SE high stops it. The clock speed scales it.
  Core voltage and the state of the RX pins (high, floating, tied, split) don't change it.

## 3. New clues from the logs and simulations (Dec 7)

1. **The chip does hear us, a little.** In every paced test, the bursts that come back *while we are sending*
   change from `0A 00 00 00` to `02 00 00 00`. When we stop, they go back to `0A`. So something on the RX side
   reaches the logic, and the timing of the bursts doesn't change.
2. **A broken RX pin alone does not explain it.** I simulated the real design with six kinds of broken
   RX: stuck low, upside-down (inverted), and the chip's own TX leaking into RX in four ways. All six do make the
   design chatter on its own, but always as `00 00 00 00` every ~23,000-24,000 clocks.
   The chip says `0A 00 00 00` every ~39,000 clocks. So **the logic after the receiver is also not
   behaving like the design**: the byte counting, the math, or both.
3. **The burst spacing isn't perfectly fixed.** Across runs it ranges from 3.79 to 4.05 ms. A digital loop that is
   only "wired wrong" would repeat at exactly the same spacing every time. A small wobble points to something
   marginal (timing or a floating signal). The script measures this only roughly, so check it on the scope.

## 4. Most likely causes, ranked

| # | Cause, in plain words | Explains | Doesn't explain yet | How to check |
|---|---|---|---|---|
| 1 | **Hold-time failures after layout**: some signals arrive at flip-flops *too early*, so counters and state machines skip or repeat steps | Self-talking, wrong numbers, same at 5 and 10 MHz, same at 1.8 and 1.92 V, same on both chips | Nothing contradicts it | Cadence: post-route hold report; gate-level sim with the SDF delays |
| 2 | **RX path broken between the pins and the receiver** (open, inverted, or two pads fighting on `wire_uart_rxd`) | Self-talking, ignores our requests, RX pin state doesn't matter | Why `0A` and not `00`, why 39k and not 23k (needs #1 as well) | Bench: **RX-held-low test** below |
| 3 | **The final layout netlist isn't the design we checked** (equivalence was only run on the netlist *before* layout) | Anything | Hard to say without the file | Cadence: equivalence check of `final_chip_netlist.v` |

Ruled out: wrong RTL (it simulates correctly), setup timing / "clock too fast" (5 MHz acts the same),
power, one bad chip (three act the same), our board wiring to RX (the scope sees our bytes at pin 4).

## 5. The plan to get to the bottom of it

**Bench (about 20 minutes, we can do this next session)**

1. **RX-held-low test**, the one test we never ran (we tried high, floating, tied and split, never low):
   ```
   python3 tools/rx_low_test.py --note "chip 2, baseline"
   ```
   Phase 2 holds pins 4+9 at 0 V. Read the answer like this:
   - `00 00 00 00` every ~2.3 ms → the receiver reads the pin fine. The fault is deeper (cause 1 or 3).
   - Silent → the chip sees RX upside down.
   - No change → the receiver doesn't see the pin at all (cause 2).
2. **Lower core voltage** to 1.65 V and 1.62 V, run `idle` and the RX-low test at each. Hold problems
   often get better or worse with voltage, while wiring problems don't change.
3. **Warm it** with a hair dryer for 30 s, or cool it with freeze spray, and watch whether `0A` changes or the spacing moves.
   A change means timing.
4. **Scope the burst spacing** (CH2 on pin 3, 20 bursts). Is it exactly the same every time, or does it wobble?

**Cadence (the decisive checks; whoever has server access)**

1. `timeDesign -postRoute -hold` (or the saved report): any negative hold slack on clk paths would explain everything.
2. Gate-level simulation of `final_chip_netlist.v` with `final_chip_delays.sdf`, using the same T2 testbench.
   If it shows `0A 00 00 00` bursts, the root cause is visible in the waveform, down to the exact flip-flop.
3. Equivalence of the final netlist against the pre-layout netlist.
4. How `wire_uart_rxd` is driven by the two RX pads (pins 4 and 9).

## 6. Small things noticed in the RTL (not the cause)

- The receiver uses 87 clocks per bit, not 86 (`r_Clock_Count < CLKS_PER_BIT`). That's 1% slow, well inside UART tolerance.
- `jtag_force_start` is synchronized in `asic_top` but never used.
- `ffn_start` is held for 16 clocks, so `done` pulses 16 times. The sender only acts on the first pulse.

## 7. Bench results, Dec 7 (clean setup, Nano removed)

Logs: `results/uart-20261207-115253.jsonl` (idle), `-115309` (RX-low), `-115340` and `-115426` (streams).

| What we did | What the chip sent |
|---|---|
| Nothing (idle) | `0A 00 00 00` every 3.93 ms, same as before |
| Held RX low (CP2102 "break") | No change (not confirmed on the scope that the pin really went to 0 V) |
| Streamed 0x00 nonstop | `02 00 00 00` bursts, plus junk like `80 7f 80 ff` |
| Streamed 0xFF, 0x55, 0xAA, 0x0F, 0xF0 | **The same** `02 00 00 00` bursts and the same kind of junk |
| Stopped sending | Back to `0A 00 00 00` (once, briefly, `0A 00 08 00`) |

**What this means**

1. **The chip doesn't read our data.** In simulation, the design reacts completely differently to a stream of
   0x00 (a frame of zeros, answer `00 00 00 00`) and to a stream of 0xFF (a frame of 0xFF, a NaN answer). The chip reacts
   the same way to every byte value. It only "feels" that the RX line is wiggling, the way it would feel
   electrical noise. It doesn't decode the bytes.
2. **The receive path inside the chip is the broken link.** Either the connection from pins 4/9 into the logic or
   the receiver's timing is bad. This matches the chip talking by itself, which the design only does when it
   thinks bytes are arriving.
3. **Our own signal leaks onto the chip's TX wire.** The junk bytes appear only while we send. That's crosstalk
   on the board/socket (or between the pads). It doesn't explain the failure, but it corrupts readings, so keep
   the RX and TX wires short and apart, with a GND wire between them.

## 8. Full 44-pin diode scan, Dec 7 (meter diode mode, reference pin 38 = VSS, chip in socket)

| Reading | Pins |
|---|---|
| ~0 V (ground) | 5, 6, 15, 16, 29, 30, 39 (+38 itself) = 8 grounds, as expected |
| 0.54-0.58 V (connected) | 1, 3, 4, 7, 8, 9, 10, 13, 14, 17, 19, 20, 21, 25, 26, 27, 28, 31, 32, 33, 36, 37 |
| higher (connected) | 40 = 0.80, 42 = 0.864, 43 = 0.864, 41 = 1.5 V |
| OL (open) | 2, 11, 12, 18, 22, 23, **24**, 34, 35, 44 = 10 pins |

The die has 35 pads, so 9 package pins should be open. We measured 10. The one extra is **pin 24 (TCK)**. Every
other signal pin, including both RX pins (4, 9) and TX (1, 3), reads connected.
Pins 40-43 read higher than the same kind of pin on the other sides (41 is core VDD but reads 1.5 V, the other VDD pins ~0.54 V).
Recheck them with the board supplies unplugged: if they stay high, the socket contacts on that side are weak.

## 9. Pin 24 (TCK) root cause found, Dec 7: no bond wire

A microscope photo of the open package shows **no bond wire from the die's TCK pad to package pin 24**.
On our printed bonding diagram, "tck" was hand-labeled next to that pad, but no wire is drawn to it either.

- This matches the diode scan exactly: 35 pads, minus the unbonded TCK = 34 bonded pins, so 44 - 34 = **10 open pins** (we measured 10).
- **JTAG cannot work on these packaged chips** (every chip was packaged the same way). The socket, board and Nano are fine.
- **It doesn't cause the UART failure.** With TRST_N (pin 33) tied to GND, the JTAG block is held in reset, so the
  floating TCK can't reach the rest of the chip. The UART problem is separate.
- Only fix: add the missing bond wire with a wire bonder (packaging lab), if the package is open-cavity and the
  TCK pad on the die is reachable. Otherwise it goes on the list for the next tapeout/packaging run.
