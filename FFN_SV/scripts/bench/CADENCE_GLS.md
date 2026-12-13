# Cadence checks that can name the exact cause

For whoever has access to the Cadence server. All of these only **read** the tapeout files; none of them
change anything. Run them from the top of the Cadence project folder. Paths are the ones we found on Dec 3:
adjust them if `ls` shows something different.

Copy `sim/tb_gls.sv` to the server first. On the RTL it prints one line, `TX 80 3f 00 c0` (checked Dec 7).

## Step 1. Hold-timing report (5 minutes)

Look for a saved report first:

```
grep -ilE 'hold' physical_design/*.rpt physical_design/*/*.rpt 2>/dev/null
grep -iE 'hold|WNS|TNS|Violating' physical_design/innovus.log* | tail -40
```

If there's no hold report, make one (read-only, it doesn't save the design):

```
innovus -no_gui
  restoreDesign <saved .enc.dat folder> asic_top      ;# or the chip top name
  timeDesign -postRoute -hold -outDir hold_check
  report_timing -early -max_paths 30 > hold_check/worst_hold.rpt
  exit
```

**Reading it:** a negative `WNS` for hold ("slack -0.xx") means some flip-flops get new data too early.
Note which flip-flops are in the worst paths. If they are in `uart_rx`, `uart_wrapper` or the reset synchronizer, that
matches the bench exactly.

## Step 2. Zero-delay simulation of the final netlist (15 minutes)

This tells us whether the netlist *logic* is right, with timing left out.

```
grep -n '^ *module ' physical_design/final_chip_netlist.v | head      # find the top name (asic_top?)
find / -path '*tcbn*' -name '*.v' 2>/dev/null | head                 # TSMC standard-cell models
find / -path '*tpd*'  -name '*.v' 2>/dev/null | head                 # TSMC pad-cell models

xrun -sv -timescale 1ns/1ps +access+r -notimingchecks \
     -v <stdcell_model.v> -v <pad_model.v> \
     physical_design/final_chip_netlist.v tb_gls.sv \
     +define+DUT=asic_top  -l gls_zero.log
```

- Prints `TX 80 3f 00 c0` → the logic is fine, so go to step 3 (timing).
- Prints `TX 0a 00 00 00` bursts → **the netlist itself is wrong** (the layout changed the logic). Run an
  equivalence check of `final_chip_netlist.v` against the synthesized netlist to find where.

If the top module is the pad-ring chip (port names like `PAD_uart_rxd`), change the port names on the
`` `DUT dut (...) `` line of `tb_gls.sv` to match.

## Step 3. Simulation with the real delays (the decisive one)

```
xrun -sv -timescale 1ns/1ps +access+r +neg_tchk \
     -v <stdcell_model.v> -v <pad_model.v> \
     physical_design/final_chip_netlist.v tb_gls.sv \
     +define+DUT=asic_top \
     +define+SDF_FILE=\"Synthesis/outputs/final_chip_delays.sdf\" \
     +define+SDF_CORNER=\"MINIMUM\" -l gls_min.log
```

Then repeat with `MAXIMUM`.

- Check `sdf_annotate.log` first: lots of "not annotated" warnings mean the SDF doesn't match the netlist.
  If so, look for an SDF written by Innovus after routing (`find . -name '*.sdf*'`) and use that one.
- `grep -iE 'hold|setup|timing violation' gls_min.log | head -30` lists every flip-flop where data arrived too early or too
  late, **with its name and the time**. The first one after reset is the root cause.
- If the output shows `TX 0a 00 00 00` bursts, the simulation has reproduced the chip. Open `gls.vcd` in SimVision
  and look at `uart_rx` (`r_SM_Main`, `r_Rx_DV`) and `uart_wrapper` (`curr_state`) right after reset.

## What each result means

| Step 2 (no delays) | Step 3 (with delays) | Meaning |
|---|---|---|
| answers T2 | answers T2 | The design and the layout are fine. The fault is in fabrication, packaging or the pads/bonding |
| answers T2 | `0a` bursts or timing errors | **Timing (hold) problem from layout**: the leading theory |
| `0a` bursts | `0a` bursts | The final netlist has different logic from the design |

## Extra checks added Dec 7 (things the earlier Cadence checks did not cover)

The equivalence check passed **with test_mode = 0 and SE = 0 forced**. On the real chip, test_mode has no pad.
If nothing ties it to 0 inside the chip, it floats, and the check never tested that case.

```
N=physical_design/final_chip_netlist.v
grep -n 'test_mode' $N | head -40                 # what does test_mode drive? is it tied (TIEL / 1'b0)?
grep -nE 'TIE[LH]|1.b0|1.b1' $N | grep -i test_mode
grep -n -i 'define_test_mode\|define_shift_enable\|test_mode\|scan_en' Synthesis/*.tcl
grep -n 'uart_rxd' $N | head                      # is the RX pad output really wired to uart_rx?
grep -n 'wire_uart_rxd' chip/chip/functional/verilog.v
```

- If test_mode drives reset or clock muxes (common for DFT) and isn't tied, **a floating test_mode can make
  the core reset or clock behave randomly**. That would match the chip's run-to-run wobble and its sensitivity to
  nearby wires switching.
- **LVS report** (Pegasus): look for "CORRECT" or "MATCH". A mismatch on the RX net or on the pad-to-core
  connections would explain RX "feeling" activity without decoding it.
- **Bonding**: the TCK wire was left out because the bonding diagram was hand-labeled. Compare every bond wire in
  the microscope photo with the pad names in the layout (GDS), not just with the paper diagram.
