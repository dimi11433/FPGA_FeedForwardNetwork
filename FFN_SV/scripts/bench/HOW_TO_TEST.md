# How to run the chip tests yourself

Everything lives in `FFN_SV/scripts/bench/` in the repo. Open Terminal and go there first:

```
cd ~/GITHUB/FPGA_FeedForwardNetwork/FFN_SV/scripts/bench
```

## 1. What is where

| File | What it does |
|---|---|
| `ffn_uart_ladder.py` | Sends T1 to T6 over UART and checks for the right answer. Also listens to the idle chip. |
| `tools/send_frame.py` | Sends **your own** numbers to the chip and shows what comes back. |
| `tools/summarize_logs.py` | One readable line per saved run (what was sent, what was found). |
| `uart_frames.txt` | The exact T1 to T6 bytes and the expected answers, written out. |
| `jtag_nano_bench.py` | Drives JTAG through the Arduino Nano and logs everything. |
| `ffn_jtag_nano/ffn_jtag_nano.ino` | The Arduino sketch that runs on the Nano. |
| `results/` | Every run we did: `uart-*.jsonl` (UART) and `2026*.jsonl` / `.log` (JTAG). 102 files so far. |
| `FINDINGS.md` | What all the tests mean. |

## 2. One-time setup

1. Install the serial library: `pip3 install pyserial`
2. Plug in the CP2102, then find its port: `ls /dev/cu.usbserial*`
   - The scripts expect the CP2102 at `/dev/cu.usbserial-0001` and the Nano at `/dev/cu.usbserial-110`.
   - If yours shows a different name, add `--port /dev/cu.usbserial-XXXX` (UART) or `--nano /dev/cu.usbserial-XXXX` (JTAG).
3. Only one program can use a port at a time. Close the Arduino Serial Monitor or any terminal app first.

## 3. Before every run

1. Board wired as the baseline (see `FINDINGS.md`, section 5): 1.8 V and 3.3 V on, 10 MHz clock on pin 13,
   pins 9 + 4 tied to CP2102 TXD, pin 3 to CP2102 RXD, TRST_N (33) to GND, SE (43) open.
2. Press and release reset (pin 37).
3. Scope CH1 on pin 4 (what we send), CH2 on pin 3 (what the chip sends).
4. Always add `--note` describing the setup (chip number, voltage, wiring). It goes into the log.

## 4. UART tests with the script

```
python3 ffn_uart_ladder.py vectors                         # print T1-T6 bytes (no hardware needed)
python3 ffn_uart_ladder.py idle --seconds 3 --note "chip 2, baseline"
python3 ffn_uart_ladder.py tests --paced --note "chip 2, 1.8 V, baseline"
python3 ffn_uart_ladder.py tests --paced --case T2 --repeat 5 --note "T2 x5"
```

- `idle` only listens. A working setup shows about **one burst every 4 ms** (`0A 00 00 00`).
  If it shows **0 bytes**, the chip is held in reset or SE is high: check pin 37 and pin 43.
- `tests --paced` sends each request in 4-byte pieces between the chip's bursts, so they do not collide.
  Always use `--paced`. Without it, the chip's own bursts corrupt our bytes.
- The last lines print `T2: expected answer seen in 0/5 requests`. Anything above 0 means the chip answered.
- Clock at 5 MHz instead of 10? Add `--baud 57600` (the chip's baud is the clock divided by 86).

## 5. Your own numbers

`tools/send_frame.py` builds the 28-byte request from ordinary numbers. Leave anything out and it is 0.

```
python3 tools/send_frame.py --b2 1 -2 --expect "80 3f 00 c0" --note "my T2"
python3 tools/send_frame.py --w1 1 0 0 1 --w2 1 0 0 1 --x 1 -8 --note "same as T6"
python3 tools/send_frame.py --b2 0.5 3 --dry               # only print the bytes, do not send
python3 tools/send_frame.py --hex "00 00 ... 80 3f 00 c0"  # 28 raw bytes, if you have them
```

The order is W1 (4 numbers), W2 (4), x (2), b1 (2), b2 (2); the chip should return
`y = W2 · GELU(W1 · x + b1) + b2`. Any 4-byte group that is not a background burst is printed, and also
decoded as two numbers, so you can see if the chip said anything.

## 6. Reading the results

```
python3 tools/summarize_logs.py --last 10
```

Example line:

```
2026-12-03 18:14  answers found: T1 0/2  T2 0/2 ...  other bytes seen: 02 00 00 00  chip 2 full ladder paced
```

- `T2 0/2` = the right answer was seen in 0 of 2 tries.
- `other bytes seen` = anything the chip sent that was not `0A 00 00 00`. On Dec 3 the chip sent
  `02 00 00 00` groups after our requests; that is worth a closer look.
- The full data for each run (every byte before and after) is in the matching `results/uart-*.jsonl` file.

## 7. Without any script (by hand)

Any serial terminal app that can send hex works (for example **CoolTerm**, free):

1. Port = the CP2102, **115200 baud, 8 data bits, no parity, 1 stop bit**, DTR and RTS off.
2. Turn on hex view. You should see `0A 00 00 00` repeating.
3. Use "Send String" in hex mode and paste a frame from `uart_frames.txt`.
4. Look for the expected 4 bytes in what comes back.

Sending all 28 bytes at once can collide with the chip's bursts, so the scripts are more reliable.
Hand-sending is good for a quick look and for checking on the scope that bytes leave the adapter.

## 8. JTAG through the Nano

By hand: open the Arduino IDE, Serial Monitor at **115200 baud** with line ending **Newline**, and type:

```
release      tdo      trst 0      trst 1      idcode      bypass      help
```

`idcode` should print `0x1FF00001` on a working chip (ours read `0x00000000` because pin 24 is open).
`help` lists every command. With the script (logs everything):

```
python3 jtag_nano_bench.py bringup --note "chip 2"
python3 jtag_nano_bench.py run release tdo idcode --note "after reseat"
```

Safety: the Nano is a 5 V board. Never connect its 5V, 3V3 or VIN pins to the chip board; the sketch only
pulls lines low, and the 10 kΩ pull-ups to 3.3 V make the high.

## 9. Clean UART-only setup (use this for the root-cause tests)

Nothing else on the board. **Unplug the Nano** (its D6 is wired to RST_N and can hold the chip in reset).

| Chip pin(s) | Connect to |
|---|---|
| 7, 17, 28, 41 (VDD core) | 1.8 V supply, current limit ~50 mA; 0.1 µF from 17 to 16 |
| 8, 19, 27, 40 (VDD_IO) | 3.3 V supply |
| 5, 6, 15, 16, 29, 30, 38, 39 (VSS / VSS_IO) | GND, all 8 |
| 13 (CLK) | function generator: 10 MHz square, 0 to 3.3 V (high level 3.3, low 0), 10 kΩ to GND |
| 37 (RST_N) | 10 kΩ to 3.3 V, push button to GND |
| 4 and 9 (RX) | tied together, to CP2102 **TXD** |
| 3 (TX) | CP2102 **RXD** |
| 33 (TRST_N) | GND |
| 32 (TMS), 25 (TDI) | 10 kΩ to 3.3 V each |
| 43 (SE) | open (normal mode) |
| everything else | open |
| CP2102 GND | board GND (**required**) |

Power-up order: GND, then 3.3 V, then 1.8 V, then clock, then press and release reset.
Check before testing: `python3 ffn_uart_ladder.py idle --seconds 3` shows about 750 bursts.
Then: `python3 tools/rx_low_test.py --note "clean setup"`.

## 10. PuTTY, baud rate, and swapping parts

**PuTTY works, but it's a poor fit for this chip.** It shows text, and the chip sends raw numbers:
`0A` is the "new line" character and `00` is invisible. So in PuTTY you only see the screen scroll down by itself.
That scrolling *is* the `0A 00 00 00` bursts. PuTTY also can't easily send exact hex bytes.
Use **RealTerm** (Windows) or **CoolTerm** (Mac/Windows) with hex display instead.

If you use PuTTY anyway: Connection type **Serial**. Serial line = the COM port that Windows Device Manager → Ports
lists as "Silicon Labs CP210x" (for example `COM5`). Speed **115200**. Under Connection → Serial:
8 data bits, 1 stop bit, parity None, flow control **None**.

**Does the baud rate matter?** Yes for *reading*, no for the *chip*.
- The chip's speed is fixed by its clock: clock ÷ 86. With 10 MHz that's 116,279 baud on TX, and it reads RX at
  10 MHz ÷ 87 = 114,943. Both are within about 1% of 115200, which is fine (UART tolerates ~3-4%).
- The terminal setting only changes how *your computer* reads and sends. A wrong setting shows garbage
  instead of `0A 00 00 00`. It can't break or fix the chip.
- We already get clean `0A 00 00 00` at 115200, which proves the baud rate is right.
- If you change the clock, change the baud with it: 5 MHz → 57600.

**Swapping the USB-UART adapter or the chip**
- The CP2102 passed a full loopback test (2,000 random bytes, all correct), so it's very unlikely to be the problem.
  Swapping it is still a cheap check.
- Any adapter must use **3.3 V signals**. Many FTDI/CP2102 boards have a 5 V / 3.3 V jumper: set it to 3.3 V.
- Only connect TXD, RXD and GND. Never connect the adapter's 5V or 3V3 pin to the chip board.
- A different chip from the same batch will very likely act the same way (two already have), but it's worth one
  `idle` run plus one `tools/byte_probe.py` run to have the data.

**Single-byte probe** (is the chip reading our bytes, or only feeling the wire move?):
```
python3 tools/byte_probe.py --note "chip 2"
```
Different answers for different byte values = it reads bytes. The same answer for every value = it only feels activity.
