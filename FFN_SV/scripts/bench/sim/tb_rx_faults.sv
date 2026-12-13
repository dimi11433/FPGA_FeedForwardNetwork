// tb_rx_faults.sv: what the taped-out RTL does if the RX path is broken in different ways.
// MODE 0 normal, 1 RX inverted, 2 RX stuck low, 3-6 chip TX coupling into RX.
// Results (rechecked Dec 9): 0 -> T2 answered (80 3f 00 c0). 1,2,3,4,6 -> 00 00 00 00 bursts every
// 23,184-24,079 clocks (first at 23,212). 5 -> no self-talk; one wrong answer 00 00 00 80 to T2.
// None gives the chip's 0A 00 00 00 every ~39k clocks.
// Idle 12 ms, then send a T2 frame (b2 = 1, -2) as 7 chunks of 4 bytes, then idle.
`timescale 1ns/1ps
module tb_rx_faults;
    parameter int MODE = 0;
    logic clk = 0, rst_n = 0, line = 1;
    logic uart_txd, tdo, tdo_en, scan_out, rxd;
    always #50 clk = ~clk;
    wire busy = dut.u_ffn.tx_busy;
    logic seed = 1; initial begin #1000; repeat (2000) @(posedge clk); seed = 0; end
    assign rxd = (MODE == 1) ? ~line : (MODE == 2) ? 1'b0 :
                 (MODE == 3) ? (busy ? uart_txd : 1'b0) :
                 (MODE == 4) ? (busy ? ~uart_txd : 1'b0) :
                 (MODE == 5) ? (seed ? 1'b0 : (uart_txd & line)) :
                 (MODE == 6) ? (~uart_txd & line) : line;
    asic_top #(.N(2)) dut (.clk, .rst_n, .uart_rxd(rxd), .uart_txd,
        .tck(1'b1), .tms(1'b1), .trst_n(1'b1), .tdi(1'b1), .tdo, .tdo_en,
        .scan_in(1'b0), .scan_out, .scan_en(1'b0), .test_mode(1'b0));
    longint cyc = 0; always @(posedge clk) cyc++;
    task send_byte(input [7:0] b);
        line = 0; repeat (87) @(posedge clk);
        for (int i = 0; i < 8; i++) begin line = b[i]; repeat (87) @(posedge clk); end
        line = 1; repeat (87) @(posedge clk);
    endtask
    byte frame [28] = '{0,0,0,0,0,0,0,0, 0,0,0,0,0,0,0,0, 0,0,0,0, 0,0,0,0, 8'h80,8'h3f,8'h00,8'hc0};
    initial begin
        #1000 rst_n = 1;
        repeat (120_000) @(posedge clk);
        $display("---- %0d: start sending T2", cyc);
        for (int i = 0; i < 28; i++) begin
            send_byte(frame[i]);
            if (i % 4 == 3) repeat (3000) @(posedge clk);
        end
        $display("---- %0d: done sending", cyc);
        repeat (150_000) @(posedge clk);
        $finish;
    end
    // decode TX bursts: print one line per 4-byte burst
    initial begin
        logic [7:0] b; longint t0, last = 0; int n = 0; string s = "";
        forever begin
            @(negedge uart_txd); if (n == 0) t0 = cyc;
            repeat (43) @(posedge clk);
            for (int i = 0; i < 8; i++) begin repeat (86) @(posedge clk); b[i] = uart_txd; end
            repeat (86) @(posedge clk);
            s = {s, $sformatf("%02h ", b)}; n++;
            if (n == 4) begin
                $display("cycle %7d gap %6d  TX %s", t0, t0 - last, s);
                last = t0; n = 0; s = "";
            end
        end
    end
endmodule
