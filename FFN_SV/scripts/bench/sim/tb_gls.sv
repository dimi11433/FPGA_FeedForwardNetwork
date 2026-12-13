// tb_gls.sv: gate-level simulation of the FINAL (post-route) netlist with real delays.
// Same test as the bench: idle 12 ms, then send T2 in 7 chunks of 4 bytes, then idle.
// A working netlist prints one line: "TX 80 3f 00 c0". The chip prints "TX 0a 00 00 00" over and over.
// If the netlist does that too, the waveform shows which flip-flop goes wrong first.
//
// +define+SDF_FILE=\"path/final_chip_delays.sdf\"  annotate delays (leave out for a zero-delay run)
// +define+SDF_CORNER=\"MINIMUM\"                   MINIMUM / TYPICAL / MAXIMUM (hold problems show at MINIMUM)
// +define+DUT=asic_top                             top module name in the final netlist
`timescale 1ns/1ps
`ifndef DUT
 `define DUT asic_top
`endif
`ifndef SDF_CORNER
 `define SDF_CORNER "MINIMUM"
`endif
module tb_gls;
    logic clk = 0, rst_n = 0, line = 1;
    wire  uart_txd, tdo, tdo_en, scan_out;
    always #50 clk = ~clk;                                     // 10 MHz

    `DUT dut (.clk(clk), .rst_n(rst_n), .uart_rxd(line), .uart_txd(uart_txd),
              .tck(1'b1), .tms(1'b1), .trst_n(1'b0), .tdi(1'b1), .tdo(tdo), .tdo_en(tdo_en),
              .scan_in(1'b0), .scan_out(scan_out), .scan_en(1'b0), .test_mode(1'b0));

`ifdef SDF_FILE
    initial $sdf_annotate(`SDF_FILE, dut, , "sdf_annotate.log", `SDF_CORNER);
`endif

    longint cyc = 0; always @(posedge clk) cyc++;

    task send_byte(input [7:0] b);
        line = 0; repeat (87) @(posedge clk);
        for (int i = 0; i < 8; i++) begin line = b[i]; repeat (87) @(posedge clk); end
        line = 1; repeat (87) @(posedge clk);
    endtask

    byte frame [28] = '{0,0,0,0,0,0,0,0, 0,0,0,0,0,0,0,0, 0,0,0,0, 0,0,0,0, 8'h80,8'h3f,8'h00,8'hc0};

    initial begin
        $dumpfile("gls.vcd"); $dumpvars(0, tb_gls);
        repeat (20) @(posedge clk); rst_n = 1;
        repeat (120_000) @(posedge clk);
        $display("---- cycle %0d: start sending T2", cyc);
        for (int i = 0; i < 28; i++) begin
            send_byte(frame[i]);
            if (i % 4 == 3) repeat (3000) @(posedge clk);
        end
        $display("---- cycle %0d: done sending", cyc);
        repeat (100_000) @(posedge clk);
        $display("---- end");
        $finish;
    end

    // decode TX: one line per 4-byte group
    initial begin
        logic [7:0] b; longint t0, last = 0; int n = 0; string s = "";
        forever begin
            @(negedge uart_txd); if (n == 0) t0 = cyc;
            repeat (43) @(posedge clk);
            for (int i = 0; i < 8; i++) begin repeat (86) @(posedge clk); b[i] = uart_txd; end
            repeat (86) @(posedge clk);
            s = {s, $sformatf("%02h ", b)}; n++;
            if (n == 4) begin $display("cycle %7d gap %6d  TX %s", t0, t0 - last, s); last = t0; n = 0; s = ""; end
        end
    end
endmodule
