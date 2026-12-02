// tb_nano_jtag.sv
// Replays the Arduino Nano sketch (ffn_jtag_nano.ino) bit for bit against
// asic_top, to check that the bench JTAG method itself is correct.
//   clockBit(): set TMS/TDI, wait half period, SAMPLE TDO, raise TCK,
//               wait half period, lower TCK.
//   tapReset(): TCK low, 6 x clockBit(1,0), clockBit(0,0)
//   shiftIR():  1,1,0,0 then 4 bits (TMS=1 on last), then 1,0
//   shiftDR():  1,0,0 then n bits (TMS=1 on last), then 1,0
// Pins idle the way the board holds them: TMS/TRST_N/TCK/TDI pulled high.
`timescale 1ns/1ps

module tb_nano_jtag;
    localparam int HALF_NS = 5000;          // 5 us half period (Nano uses ~50 us; TAP is TCK-only)

    logic clk = 0, rst_n = 0, uart_rxd = 1;
    logic tck = 1, tms = 1, trst_n = 1, tdi = 1;
    logic tdo, tdo_en, uart_txd, scan_out;

    always #50 clk = ~clk;                   // 10 MHz

    asic_top #(.N(2)) dut (
        .clk, .rst_n, .uart_rxd, .uart_txd,
        .tck, .tms, .trst_n, .tdi, .tdo, .tdo_en,
        .scan_in(1'b0), .scan_out, .scan_en(1'b0), .test_mode(1'b0)
    );

    int tdo_en_pulses = 0;
    always @(posedge tdo_en) tdo_en_pulses++;

    task automatic clock_bit(input bit m, input bit d, output bit sampled);
        tms = m; tdi = d;
        #(HALF_NS);
        sampled = tdo;                       // Nano samples TDO before the rising edge
        tck = 1;
        #(HALF_NS);
        tck = 0;
    endtask

    task automatic tap_reset();
        bit s;
        tck = 0;
        repeat (6) clock_bit(1, 0, s);
        clock_bit(0, 0, s);
    endtask

    task automatic shift_ir(input logic [3:0] ir, output logic [3:0] cap);
        bit s;
        clock_bit(1, 0, s); clock_bit(1, 0, s);
        clock_bit(0, 0, s); clock_bit(0, 0, s);
        cap = '0;
        for (int i = 0; i < 4; i++) begin
            clock_bit(i == 3, ir[i], s);
            cap[i] = s;
        end
        clock_bit(1, 0, s); clock_bit(0, 0, s);
    endtask

    task automatic shift_dr(input int n, input logic [255:0] din, output logic [255:0] dout);
        bit s;
        clock_bit(1, 0, s); clock_bit(0, 0, s); clock_bit(0, 0, s);
        dout = '0;
        for (int i = 0; i < n; i++) begin
            clock_bit(i == n - 1, din[i], s);
            dout[i] = s;
        end
        clock_bit(1, 0, s); clock_bit(0, 0, s);
    endtask

    logic [3:0]   cap;
    logic [255:0] dout;
    int fails = 0;

    initial begin
        #1000 rst_n = 1;
        #10000;

        // Nano "trst 0" / "trst 1" (it also leaves TCK where it was)
        trst_n = 0; #(10 * HALF_NS); trst_n = 1; #(4 * HALF_NS);

        // Nano "idcode"
        tap_reset();
        shift_ir(4'h1, cap);
        shift_dr(32, '0, dout);
        $display("IDCODE: IR capture = %b (Nano expects ..01)  IDCODE = 0x%08h (expect 0x1ff00001)",
                 cap, dout[31:0]);
        if (cap[1:0] !== 2'b01) begin $display("  [NOTE] IR capture does not end in 01"); end
        if (dout[31:0] !== 32'h1FF0_0001) begin $display("  [FAIL] IDCODE"); fails++; end
        else $display("  [PASS] IDCODE");

        // Nano "bypass": shift 0xA5C3, expect it back shifted by one bit
        tap_reset();
        shift_ir(4'hF, cap);
        shift_dr(16, 256'hA5C3, dout);
        $display("BYPASS: IR capture = %b  sent 0xa5c3 got 0x%04h (expect 0x%04h)",
                 cap, dout[15:0], 16'(16'hA5C3 << 1));
        if (dout[15:0] !== 16'(16'hA5C3 << 1)) begin $display("  [FAIL] BYPASS"); fails++; end
        else $display("  [PASS] BYPASS");

        // Nano "status"
        tap_reset();
        shift_ir(4'h2, cap);
        shift_dr(16, '0, dout);
        $display("STATUS: 0x%04h (after reset, idle: expect 0x0000)", dout[15:0]);

        $display("TDO_EN rising edges seen: %0d (expect > 0)", tdo_en_pulses);
        if (fails == 0) $display("RESULT: Nano JTAG method works against the RTL");
        else            $display("RESULT: Nano JTAG method FAILS against the RTL");
        $finish;
    end
endmodule
