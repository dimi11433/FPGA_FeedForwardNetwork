// ffn_jtag_nano.ino
// JTAG helper for the BF16 FFN chip, running on an Arduino Nano (ATmega328P, 5 V).
//
// SAFETY: the Nano's pins are 5 V and the chip's pads are rated to 3.6 V.
// This sketch never drives a pin HIGH. It drives a line LOW, or lets go of it
// (input, no pull-up) so the board's 10 kOhm pull-up to 3.3 V makes the high.
// That is "open-drain" drive: 5 V never reaches the chip.
//
// Wiring (put a 1 kOhm resistor in series in each line if you have them):
//   Nano D2 -> chip pin 24 TCK     (its 10k must go to 3.3 V, not GND)
//   Nano D7 -> chip pin 32 TMS     (10k to 3.3 V; moved off D3, which did not pull low on Dec 2)
//   Nano D4 -> chip pin 25 TDI     (its 10k must go to 3.3 V, not GND)
//   Nano D5 -> chip pin 33 TRST_N  (10k to 3.3 V, as now)
//   Nano D6 -> chip pin 37 RST_N   (optional; 10k to 3.3 V + button, as now)
//   Nano A0 <- chip pin 26 TDO     (read only; 10k to GND, as now)
//   Nano GND -> board ground.  Nothing goes to the Nano's 5V, 3V3 or VIN pins.
//
// Every read command first sends a TAP reset (TMS high for 6 clocks). If the
// chip's repeating UART output stops after the first "tapreset", the JTAG
// block was starting the FFN: that is a finding on its own.
//
// Use the Serial Monitor at 115200 baud, "Newline" line ending. Type "help".
// From the test plan: IR is 4 bits, IR and DR shift LSB first, IDCODE = 0x1FF00001.

const uint8_t P_TCK = 2, P_TMS = 7, P_TDI = 4, P_TRST = 5, P_RST = 6;
const uint8_t P_TDO = A0;

uint16_t halfPeriodUs = 50;   // TCK half period; roughly 3 to 5 kHz with the ADC read
int tdoThreshold = 338;       // ADC counts for 1.65 V with a 5 V reference

const uint8_t IR_IDCODE = 0x1, IR_STATUS = 0x2, IR_FFN_IN = 0x3, IR_PIPE = 0x4,
              IR_CONTROL = 0x5, IR_BYPASS = 0xF;

// ---------- pin control: LOW or released, never HIGH ----------
void lineSet(uint8_t pin, bool level) {
  digitalWrite(pin, LOW);                 // output latch stays 0, so OUTPUT always means LOW
  pinMode(pin, level ? INPUT : OUTPUT);   // INPUT with latch 0 = high-Z, no internal pull-up
}

bool readTdo() { return analogRead(P_TDO) > tdoThreshold; }

// One TCK cycle. Sets TMS/TDI, samples TDO before the rising edge, then clocks.
bool clockBit(bool tms, bool tdi) {
  lineSet(P_TMS, tms);
  lineSet(P_TDI, tdi);
  delayMicroseconds(halfPeriodUs);
  bool out = readTdo();
  lineSet(P_TCK, 1);                      // rising edge: chip samples TMS and TDI
  delayMicroseconds(halfPeriodUs);
  lineSet(P_TCK, 0);                      // falling edge: chip updates TDO
  return out;
}

void releaseAll() {
  lineSet(P_TCK, 1); lineSet(P_TMS, 1); lineSet(P_TDI, 1);
  lineSet(P_TRST, 1); lineSet(P_RST, 1);
}

// ---------- TAP state machine ----------
void tapReset() {                         // 6 clocks with TMS high -> Test-Logic-Reset, then Run-Test/Idle
  lineSet(P_TCK, 0);
  for (uint8_t i = 0; i < 6; i++) clockBit(1, 0);
  clockBit(0, 0);
}

uint8_t shiftIR(uint8_t ir) {             // from Run-Test/Idle; returns the captured IR bits
  clockBit(1, 0); clockBit(1, 0);         // Select-DR, Select-IR
  clockBit(0, 0); clockBit(0, 0);         // Capture-IR, Shift-IR
  uint8_t cap = 0;
  for (uint8_t i = 0; i < 4; i++)
    if (clockBit(i == 3, (ir >> i) & 1)) cap |= (1 << i);
  clockBit(1, 0); clockBit(0, 0);         // Update-IR, Run-Test/Idle
  return cap;
}

void shiftDR(const uint8_t *in, uint8_t *out, uint16_t nbits) {
  clockBit(1, 0); clockBit(0, 0); clockBit(0, 0);   // Select-DR, Capture-DR, Shift-DR
  for (uint16_t i = 0; i < nbits; i++) {
    bool b = in ? ((in[i >> 3] >> (i & 7)) & 1) : 0;
    bool o = clockBit(i == nbits - 1, b);
    if (o) out[i >> 3] |= (1 << (i & 7)); else out[i >> 3] &= ~(1 << (i & 7));
  }
  clockBit(1, 0); clockBit(0, 0);         // Update-DR, Run-Test/Idle
}

// ---------- printing ----------
void printHex(uint32_t v, uint8_t digits) {
  for (int8_t d = digits - 1; d >= 0; d--) Serial.print((v >> (4 * d)) & 0xF, HEX);
}
uint16_t wordAt(const uint8_t *buf, uint8_t k) { return buf[2 * k] | (uint16_t(buf[2 * k + 1]) << 8); }

void printWords(const char *label, const uint8_t *buf, uint8_t first, uint8_t count) {
  Serial.print(label);
  for (uint8_t k = first; k < first + count; k++) { Serial.print(" 0x"); printHex(wordAt(buf, k), 4); }
  Serial.println();
}

void checkIrCapture(uint8_t cap) {
  Serial.print("  IR capture: ");
  for (int8_t i = 3; i >= 0; i--) Serial.print((cap >> i) & 1);
  Serial.println((cap & 0x3) == 0x1 ? "  (ends in 01: TAP is responding)"
                                    : "  (should end in 01: check TDO wiring, TRST_N high, TCK pull-up)");
}

// ---------- commands ----------
void cmdIdcode() {
  tapReset();
  checkIrCapture(shiftIR(IR_IDCODE));
  uint8_t buf[4] = {0};
  shiftDR(NULL, buf, 32);
  uint32_t id = buf[0] | (uint32_t(buf[1]) << 8) | (uint32_t(buf[2]) << 16) | (uint32_t(buf[3]) << 24);
  Serial.print("IDCODE 0x"); printHex(id, 8);
  if (id == 0x1FF00001UL) Serial.println("  PASS (expected 0x1FF00001)");
  else if (id == 0) Serial.println("  FAIL: all zeros, TDO stuck low or not connected");
  else if (id == 0xFFFFFFFFUL) Serial.println("  FAIL: all ones, TDO stuck high");
  else Serial.println("  MISMATCH (expected 0x1FF00001)");
}

void cmdBypass() {
  tapReset();
  checkIrCapture(shiftIR(IR_BYPASS));
  const uint16_t pat = 0xA5C3;
  uint8_t in[2] = {uint8_t(pat & 0xFF), uint8_t(pat >> 8)}, out[2] = {0};
  shiftDR(in, out, 16);
  uint16_t got = out[0] | (uint16_t(out[1]) << 8), want = uint16_t(pat << 1);
  Serial.print("BYPASS sent 0x"); printHex(pat, 4);
  Serial.print(", got 0x"); printHex(got, 4);
  Serial.println(got == want ? "  PASS (1-bit delay)" : "  FAIL (expected input shifted by one bit)");
}

void cmdStatus(bool quiet) {
  tapReset();                             // start every read from a known TAP state
  shiftIR(IR_STATUS);
  uint8_t buf[2] = {0};
  shiftDR(NULL, buf, 16);
  uint16_t s = buf[0] | (uint16_t(buf[1]) << 8);
  Serial.print("STATUS 0x"); printHex(s, 4);
  Serial.print("  ready="); Serial.print(s & 1);
  Serial.print(" done="); Serial.print((s >> 1) & 1);
  Serial.print(" ffn_start="); Serial.print((s >> 2) & 1);
  Serial.print(" rx_dv="); Serial.print((s >> 3) & 1);
  Serial.print(" tx_dv="); Serial.print((s >> 4) & 1);
  Serial.print(" tx_busy="); Serial.print((s >> 5) & 1);
  Serial.print(" state="); Serial.println((s >> 6) & 7);
  (void)quiet;
}

void cmdControl(uint8_t value) {          // shifting DR replaces it: this WRITES value and prints the old one
  tapReset();                             // start every read from a known TAP state
  shiftIR(IR_CONTROL);
  uint8_t in[1] = {uint8_t(value & 3)}, out[1] = {0};
  shiftDR(in, out, 2);
  Serial.print("CONTROL was ");
  Serial.print("force_start="); Serial.print(out[0] & 1);
  Serial.print(" force_reset="); Serial.print((out[0] >> 1) & 1);
  Serial.print("   now written: "); Serial.println(value & 3);
}

void cmdPipe() {
  tapReset();                             // start every read from a known TAP state
  shiftIR(IR_PIPE);
  uint8_t buf[16] = {0};
  shiftDR(NULL, buf, 128);
  printWords("mac_out   :", buf, 0, 2);
  printWords("gelu_out  :", buf, 2, 2);
  printWords("mac_out_2 :", buf, 4, 2);
  printWords("y         :", buf, 6, 2);
  Serial.print("y as UART bytes (low byte first): ");
  for (uint8_t i = 12; i < 16; i++) { if (buf[i] < 16) Serial.print('0'); Serial.print(buf[i], HEX); Serial.print(' '); }
  Serial.println();
}

void cmdFfnIn() {
  tapReset();                             // start every read from a known TAP state
  shiftIR(IR_FFN_IN);
  uint8_t buf[28] = {0};
  shiftDR(NULL, buf, 224);
  printWords("W1 :", buf, 0, 4);
  printWords("W2 :", buf, 4, 4);
  printWords("x  :", buf, 8, 2);
  printWords("b1 :", buf, 10, 2);
  printWords("b2 :", buf, 12, 2);
}

void cmdTdoLevel() {
  long sum = 0;
  for (uint8_t i = 0; i < 16; i++) sum += analogRead(P_TDO);
  float v = (sum / 16.0) * 5.0 / 1023.0;
  Serial.print("TDO at the pin: "); Serial.print(v, 2); Serial.println(" V");
}

bool pinByName(const String &n, uint8_t &pin) {
  if (n == "tck") pin = P_TCK; else if (n == "tms") pin = P_TMS; else if (n == "tdi") pin = P_TDI;
  else if (n == "trst") pin = P_TRST; else if (n == "rst") pin = P_RST; else return false;
  return true;
}

void help() {
  Serial.println(F("Commands (type one, press Enter):"));
  Serial.println(F("  line <tck|tms|tdi|trst|rst> <0|1>  hold a line low (0) or release it (1), for meter checks"));
  Serial.println(F("  release        let go of every line (board pull-ups take over)"));
  Serial.println(F("  tapreset       6 TCK clocks with TMS high: TAP to reset, then idle"));
  Serial.println(F("  trst <0|1>     hold TRST_N low (0) or release it (1)"));
  Serial.println(F("  chipreset      pulse RST_N low for 100 ms (needs D6 wired to pin 37)"));
  Serial.println(F("  tdo            measure the TDO voltage"));
  Serial.println(F("  idcode         read IDCODE, expect 0x1FF00001"));
  Serial.println(F("  bypass         check the 1-bit BYPASS register"));
  Serial.println(F("  status [n]     read DBG_STATUS n times (default 1), 100 ms apart"));
  Serial.println(F("  control [v]    WRITE DBG_CONTROL = v (default 0) and print the old value"));
  Serial.println(F("  pipe           read DBG_FFN_PIPE (mac, gelu, mac2, y)"));
  Serial.println(F("  in             read DBG_FFN_IN (what the chip received)"));
  Serial.println(F("  all            idcode, bypass, status x3, pipe, in (does not write CONTROL)"));
  Serial.println(F("  speed <us>     TCK half period in microseconds (default 50)"));
}

void setup() {
  releaseAll();                           // touch nothing until told to
  Serial.begin(115200);
  Serial.println(F("FFN JTAG helper ready. All lines released. Type help."));
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim(); line.toLowerCase();
  if (line.length() == 0) return;
  String cmd = line, arg = "", arg2 = "";
  int sp = line.indexOf(' ');
  if (sp > 0) { cmd = line.substring(0, sp); arg = line.substring(sp + 1); arg.trim(); }
  int sp2 = arg.indexOf(' ');
  if (sp2 > 0) { arg2 = arg.substring(sp2 + 1); arg2.trim(); arg = arg.substring(0, sp2); }

  Serial.print("> "); Serial.println(line);
  if (cmd == "help") help();
  else if (cmd == "release") { releaseAll(); Serial.println("All lines released."); }
  else if (cmd == "line") {
    uint8_t pin;
    if (!pinByName(arg, pin) || (arg2 != "0" && arg2 != "1")) Serial.println("Usage: line tck 0");
    else { lineSet(pin, arg2 == "1"); Serial.println(arg2 == "1" ? "Released (expect ~3.3 V)." : "Held low (expect < 0.4 V)."); }
  }
  else if (cmd == "tapreset") { tapReset(); Serial.println("TAP reset sent; TAP now in Run-Test/Idle, TCK held low."); }
  else if (cmd == "trst") {
    if (arg == "0") { lineSet(P_TRST, 0); Serial.println("TRST_N held LOW (TAP in reset)."); }
    else { lineSet(P_TRST, 1); Serial.println("TRST_N released (high)."); }
  }
  else if (cmd == "chipreset") { lineSet(P_RST, 0); delay(100); lineSet(P_RST, 1); Serial.println("RST_N pulsed low for 100 ms."); }
  else if (cmd == "tdo") cmdTdoLevel();
  else if (cmd == "idcode") cmdIdcode();
  else if (cmd == "bypass") cmdBypass();
  else if (cmd == "status") { int n = arg.length() ? arg.toInt() : 1; if (n < 1) n = 1; if (n > 200) n = 200; for (int i = 0; i < n; i++) { cmdStatus(false); if (i < n - 1) delay(100); } }
  else if (cmd == "control") cmdControl(arg.length() ? arg.toInt() : 0);
  else if (cmd == "pipe") cmdPipe();
  else if (cmd == "in") cmdFfnIn();
  else if (cmd == "all") { cmdIdcode(); cmdBypass(); for (int i = 0; i < 3; i++) { cmdStatus(false); delay(100); } cmdPipe(); cmdFfnIn(); }
  else if (cmd == "speed") { halfPeriodUs = constrain(arg.toInt(), 5, 5000); Serial.print("TCK half period "); Serial.print(halfPeriodUs); Serial.println(" us"); }
  else Serial.println("Unknown command. Type help.");
}