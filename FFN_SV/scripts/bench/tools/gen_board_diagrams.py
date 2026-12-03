# Generates the QFN44 stick diagram and the equipment hookup diagram as inline SVG.
import html
L = {  # pin: (name, kind, tag)
 1:("uart_txd_2","open","open · same stream as pin 3"),
 2:("nc","nc",""),
 3:("uart_txd","out","→ CP2102 RXD · scope CH2"),
 4:("uart_rxd_2","drive","tied to pin 9 · scope CH1"),
 5:("VSS","gnd","GND"),
 6:("VSS_IO","gndio","GND"),
 7:("VDD","core","1.8 V core"),
 8:("VDD_IO","io","3.3 V I/O"),
 9:("uart_rxd","drive","← CP2102 TXD · 10k to 3.3 V"),
 10:("scan_out","open","open"),
 11:("nc","nc",""), 12:("nc","nc",""),
 13:("clk","drive","← function gen 10 MHz · 10k to GND"),
 14:("dft_sdi_1","open","open"),
 15:("VSS_IO","gndio","GND"), 16:("VSS","gnd","GND"),
 17:("VDD","core","1.8 V core"), 18:("nc","nc",""),
 19:("VDD_IO","io","3.3 V I/O"),
 20:("dft_sdi_2","open","open"), 21:("dft_sdo_1","open","open"), 22:("nc","nc",""),
 23:("nc","nc",""),
 24:("tck","flag","← Nano D2 (1k) · 10k to 3.3 V · CH3 · reads open"),
 25:("tdi","drive","← Nano D4 (1k) · 10k to 3.3 V"),
 26:("tdo","out","→ Nano A0 · 10k to 3.3 V · scope CH4"),
 27:("VDD_IO","io","3.3 V I/O"), 28:("VDD","core","1.8 V core"),
 29:("VSS","gnd","GND"), 30:("VSS_IO","gndio","GND"),
 31:("tdo_en","out","→ 10k to 3.3 V (held at 0.04 V)"),
 32:("tms","drive","← Nano D7 (1k) · 10k to 3.3 V"),
 33:("trst_n","drive","← Nano D5 (1k) · 10k to 3.3 V"),
 34:("nc","nc",""), 35:("nc","nc",""),
 36:("scan_in","open","open"),
 37:("rst_n","drive","← Nano D6 (1k) · 10k to 3.3 V · button"),
 38:("VSS","gnd","GND"), 39:("VSS_IO","gndio","GND"),
 40:("VDD_IO","io","3.3 V I/O"), 41:("VDD","core","1.8 V core"),
 42:("dft_sdo_2","open","open"), 43:("SE","gnd","GND (normal mode)"), 44:("nc","nc",""),
}
W, ROW, TOP = 1020, 28, 78
CX0, CX1 = 405, 625
H = TOP + 22*ROW + 30
e = html.escape
out = [f'<svg class="stick" viewBox="0 0 {W} {H}" role="img" aria-labelledby="stickTitle stickDesc" xmlns="http://www.w3.org/2000/svg">',
 '<title id="stickTitle">QFN44 pin connections</title>',
 '<desc id="stickDesc">Pins 1 to 22 down the left side and 44 to 23 down the right side, each with what it is wired to on the breadboard.</desc>',
 f'<text class="s-cap" x="{(CX0+CX1)/2}" y="26" text-anchor="middle">BF16 FFN chip · QFN44 · pin rows as on the socket adapter</text>',
 f'<rect class="s-chip" x="{CX0}" y="{TOP-18}" width="{CX1-CX0}" height="{22*ROW+8}" rx="6"/>',
 f'<circle class="s-dot" cx="{CX0+14}" cy="{TOP-6}" r="4"/>',
 f'<text class="s-chiptitle" x="{(CX0+CX1)/2}" y="{TOP+10*ROW+11}" text-anchor="middle">BF16 FFN</text>',
 f'<text class="s-chipsub" x="{(CX0+CX1)/2}" y="{TOP+21*ROW+10}" text-anchor="middle">TSMC · QFN44</text>']
def row(i, pin, side):
    name, kind, tag = L[pin]
    y = TOP + i*ROW + 6
    faded = kind in ("nc",)
    if side == "L":
        out.append(f'<line class="s-pin k-{kind}" x1="{CX0-26}" y1="{y}" x2="{CX0}" y2="{y}"/>')
        out.append(f'<text class="s-num{" s-faded" if faded else ""}" x="{CX0+10}" y="{y+4}">{pin}</text>')
        out.append(f'<text class="s-name{" s-faded" if faded else ""}" x="{CX0+34}" y="{y+4}">{e(name)}</text>')
        if tag:
            out.append(f'<line class="s-wire k-{kind}" x1="{CX0-26}" y1="{y}" x2="{CX0-62}" y2="{y}"/>')
            out.append(f'<circle class="s-end k-{kind}" cx="{CX0-62}" cy="{y}" r="3"/>')
            out.append(f'<text class="s-tag k-{kind}t" x="{CX0-70}" y="{y+4}" text-anchor="end">{e(tag)}</text>')
    else:
        out.append(f'<line class="s-pin k-{kind}" x1="{CX1}" y1="{y}" x2="{CX1+26}" y2="{y}"/>')
        out.append(f'<text class="s-num{" s-faded" if faded else ""}" x="{CX1-10}" y="{y+4}" text-anchor="end">{pin}</text>')
        out.append(f'<text class="s-name{" s-faded" if faded else ""}" x="{CX1-34}" y="{y+4}" text-anchor="end">{e(name)}</text>')
        if tag:
            out.append(f'<line class="s-wire k-{kind}" x1="{CX1+26}" y1="{y}" x2="{CX1+62}" y2="{y}"/>')
            out.append(f'<circle class="s-end k-{kind}" cx="{CX1+62}" cy="{y}" r="3"/>')
            out.append(f'<text class="s-tag k-{kind}t" x="{CX1+70}" y="{y+4}">{e(tag)}</text>')
for i in range(22):
    row(i, i+1, "L")
    row(i, 44-i, "R")
out.append('</svg>')
open('./stick.svg','w').write('\n'.join(out))

# Equipment hookup
links = [
 ("Bench supply", "dual output, one ground", "core", "1.8 V → pins 7, 17, 28, 41 · 3.3 V → pins 8, 19, 27, 40 · GND → all 8 ground pins"),
 ("Function generator", "10 MHz square, 0–3.3 V", "drive", "clock → pin 13"),
 ("Arduino Nano", "USB · usbserial-110 · JTAG", "drive", "D2→24 · D7→32 · D4→25 · D5→33 · D6→37 · A0←26 · GND"),
 ("CP2102 adapter", "USB · usbserial-0001 · UART", "out", "TXD→pins 4+9 · RXD←pin 3 · GND"),
 ("Oscilloscope", "probes and channels on 10X", "open", "CH1 pin 4 · CH2 pin 3 · CH3 pin 24 · CH4 pin 26"),
]
BW, BH, GAP, T0 = 230, 52, 16, 20
EH = T0 + len(links)*(BH+GAP) + 4
eq = [f'<svg class="stick" viewBox="0 0 {W} {EH}" role="img" aria-labelledby="eqTitle" xmlns="http://www.w3.org/2000/svg">',
      '<title id="eqTitle">Bench equipment connected to the chip board</title>']
bx0, bx1 = 20, 20+BW
cx0, cx1 = 760, 980
eq.append(f'<rect class="s-chip" x="{cx0}" y="{T0}" width="{cx1-cx0}" height="{EH-T0-8}" rx="8"/>')
eq.append(f'<text class="s-chiptitle" x="{(cx0+cx1)/2}" y="{(T0+EH)/2-6}" text-anchor="middle">Breadboard</text>')
eq.append(f'<text class="s-chipsub" x="{(cx0+cx1)/2}" y="{(T0+EH)/2+12}" text-anchor="middle">QFN44 socket adapter</text>')
for i,(name,sub,kind,lab) in enumerate(links):
    y = T0 + i*(BH+GAP)
    cy = y + BH/2
    eq.append(f'<rect class="s-box" x="{bx0}" y="{y}" width="{BW}" height="{BH}" rx="6"/>')
    eq.append(f'<text class="s-boxt" x="{bx0+14}" y="{y+22}">{e(name)}</text>')
    eq.append(f'<text class="s-boxs" x="{bx0+14}" y="{y+40}">{e(sub)}</text>')
    eq.append(f'<line class="s-wire k-{kind}" x1="{bx1}" y1="{cy}" x2="{cx0}" y2="{cy}"/>')
    eq.append(f'<circle class="s-end k-{kind}" cx="{cx0}" cy="{cy}" r="3.5"/>')
    eq.append(f'<text class="s-lab" x="{(bx1+cx0)/2}" y="{cy-8}" text-anchor="middle">{e(lab)}</text>')
eq.append('</svg>')
open('./equip.svg','w').write('\n'.join(eq))
print("ok", H, EH)
