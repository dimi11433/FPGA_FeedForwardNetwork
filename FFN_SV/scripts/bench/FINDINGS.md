# BF16 FFN chip bring-up: findings so far

Team Transformers, EECE-482. Updated Dec 3, 2026 (Sessions 1-5).
Logs for every run are in `results/`. Slides: `slides/Sessions_4-5_add-on.pptx`.

## 1. What has been verified against the tapeout files (Cadence, Dec 3)

| Check | Result | Evidence |
|---|---|---|
| RTL on the server vs GitHub `main` | Same (16 files; only an extra trailing newline) | md5 of every file in `files_design.f` |
| Synthesized netlist vs RTL | Equivalent, 2,104 / 2,104 points | `equivalence/ffn_lec.log` (SE = 0, test_mode = 0) |
| Pad settings (PDDW1216CDG) | Correct: inputs IE=1 OEN=1, outputs OEN=0 IE=0 | `chip/chip/functional/verilog.v` |
| Pad order around the die vs our 44-pin map | Matches on all 4 sides | `physical_design/final_chip_pins_locations.io` |
| test_mode / scan_en | Not connected inside the chip | chip netlist |

Not yet checked: equivalence of the **post-route** netlist, **post-route hold timing**, LVS report, the scan-chain definitions, and the bonding diagram.

## 2. What the bench shows (two different chips, same socket)

| Observation | Chip 1 | Chip 2 |
|---|---|---|
| Clock reaches the chip (current rises with clock; burst period follows clock) | Yes | Yes |
| Reset works (holding it stops TX, release restarts the same pattern) | Yes | Yes |
| Sends `0A 00 00 00` on its own | Every ~3.9 ms (~39,000 clocks) | Every 3.8-4.05 ms |
| Period changes with clock (10 MHz -> 5 MHz doubles it) | Yes | not re-tested |
| Core 1.8 V -> 1.92 V changes anything | - | No |
| Answers T1-T6 requests (paced, between bursts) | 0 of 100+ | 0 of 30+ |
| Pins 4/9 tied, split, held high, floating | Bursts in every case | Bursts in every case |
| JTAG pin 24 (TCK) diode test | OL (open) | OL (open) |
| Other signal pins diode test | ~0.27-0.55 V (connected) | same |
| SE (pin 43) high vs low | - | **Changes behavior**: SE = 1 makes TX go silent |
| Scan test pin 14 -> pins 21/42/10 (SE = 1) | - | No output change; outputs sit at 0 V |

## 3. What we can deduce

1. **The design files are right.** Code, synthesis, pad setup and pin order match. The chip is not
   built from a different design.
2. **It is not one bad chip.** Two chips behave the same way, with the same burst period.
3. **Power, clock, reset, output pads and at least one input pad (SE) work.** The chip reacts to SE,
   resets on rst_n, follows the clock and drives TX, TDO and TDO_EN.
4. **The logic runs, but not the way the RTL says.** The RTL stays silent until it receives 28 bytes.
   The chips transmit on their own, ignore every request, and the pattern does not change with core
   voltage or with what we put on the RX pins.
5. **The behavior is deterministic, frequency-independent (in clock cycles) and voltage-insensitive.**
   That rules out a simple "too slow" (setup) problem. It is the signature of **hold-time
   violations** (data changing before the clock arrives at the next flop, usually from clock-tree
   skew), or of a **difference between the post-route netlist and the RTL**. Hold failures also break
   scan-chain shifting, which matches the scan test so far.
6. **JTAG is blocked by pin 24 reading open on both chips.** Because both chips used the same
   socket/adapter, the socket path for pin 24 is still a suspect alongside the package bond.

**Leading explanation:** a timing (hold) or post-route netlist problem inside the core, with a
separate open on TCK (pin 24). Neither can be fixed on the bench; both can be confirmed in Cadence.

## 4. What to do next

**Cadence (most informative)**
1. Post-route hold timing: `grep -iE 'hold|WNS|Violating' physical_design/innovus.log1[0-2]` and look
   for `timeDesign -postRoute -hold` results. Negative hold slack would explain everything above.
2. Scan wiring: `grep -n 'wire_dft_sdi_1\|wire_dft_sdo_1\|wire_scan_in\|wire_scan_out' chip/chip/functional/verilog.v`
   and the `define_scan_chain` lines in `Synthesis/*.tcl` (which pins feed which chain, and chain lengths).
3. Equivalence of `physical_design/final_chip_netlist.v` against the synthesized netlist.
4. Gate-level simulation of the final netlist with `Synthesis/outputs/final_chip_delays.sdf` and the
   TSMC cell models: if it produces `0A 00 00 00` bursts, the cause is visible in the waveform.
5. LVS summary from the Pegasus run, and the bonding diagram for pin 24.

**Bench**
1. Scan test on `scan_in` (pin 36) -> `scan_out` (pin 10), and pin 20 -> pin 42, with a meter (3 s per level).
2. Pin 24: continuity from the socket's pin 24 contact (chip out) to the header, to separate socket from package.
3. Lower core voltage (1.62-1.7 V) once: hold problems can change with voltage in a different way than setup problems.

## 5. Board setup used on Dec 3 (normal mode)

VDD 1.8 V on 7/17/28/41 (0.1 uF on 17-16), VDD_IO 3.3 V on 8/19/27/40, all VSS/VSS_IO to GND,
clock 10 MHz 0-3.3 V on 13 (10 kOhm pull-down), rst_n 37 with 10 kOhm to 3.3 V, pins 9+4 tied to
CP2102 TX, pin 3 to CP2102 RX, TRST_N 33 to GND, TMS 32 and TDI 25 with 10 kOhm to 3.3 V,
SE 43 open (internal pull-down) for normal mode or 10 kOhm to 3.3 V for scan mode, Nano removed.
