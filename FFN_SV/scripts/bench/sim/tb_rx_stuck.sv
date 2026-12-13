// tb_rx_stuck.sv
// What does the taped-out RTL do if the chip's UART RX input is stuck at a
// constant value inside the chip (for example an input pad that never passes
// the pin through)? Holds uart_rxd at RX_LEVEL forever, decodes uart_txd at
// 115200 baud (86 clocks/bit at 10 MHz) and prints every byte with its time.
`timescale 1ns/1ps
module tb_rx_stuck;
    parameter bit RX_LEVEL = 1'b0;
    logic clk = 0, rst_n = 0;
    logic uart_txd, tdo, tdo_en, scan_out;
    always #50 clk = ~clk;                         // 10 MHz

    asic_top #(.N(2)) dut (
        .clk, .rst_n, .uart_rxd(RX_LEVEL), .uart_txd,
        .tck(1'b1), .tms(1'b1), .trst_n(1'b1), .tdi(1'b1), .tdo, .tdo_en,
        .scan_in(1'b0), .scan_out, .scan_en(1'b0), .test_mode(1'b0)
    );

    longint cyc = 0;
    always @(posedge clk) cyc++;

    // UART decoder on uart_txd
    initial begin
        logic [7:0] b; longint t0, last = 0; int n = 0;
        #1000 rst_n = 1;
        forever begin
            @(negedge uart_txd);
            t0 = cyc;
            repeat (43) @(posedge clk);            // middle of start bit
            for (int i = 0; i < 8; i++) begin
                repeat (86) @(posedge clk);
                b[i] = uart_txd;
            end
            repeat (86) @(posedge clk);            // stop bit
            $display("cycle %8d (%7.3f ms)  gap %6d cycles  byte %02h", t0, t0/10000.0, t0 - last, b);
            last = t0; n++;
        end
    end
    initial begin #(200_000 * 100); $display("done"); $finish; end   // 200k cycles = 20 ms
endmodule
