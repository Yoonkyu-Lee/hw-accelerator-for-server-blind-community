// Stream each row into dyn_shift, wait for ready, and check the shift. Stream it again and compare all n s8 outputs with dyn_shift_vec.py. Output is in English.
module dyn_shift_tb;
    localparam int CAPW = 1 << 14;
    logic [63:0]  head [0:3];
    logic [63:0]  cs   [0:CAPW-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic [10:0]  n;
    logic signed [15:0] x;
    logic signed [7:0] y_q;
    logic [3:0]   shift_q;
    logic         ready_q, yv_q, done_q;
    int           p, got, waited;

    dyn_shift dut (.clk(clk), .rst(rst), .start(start), .n(n), .x(x), .ready_q(ready_q), .shift_q(shift_q), .y_q(y_q), .yv_q(yv_q), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("dyn_shift_head.hex", head);
        if (head[0] > 15 || head[2] > CAPW || head[3] > (1 << $bits(n)) - 1) $fatal(1, "FAIL vector sizes or port too narrow for MODERN_INTERMEDIATE");
        $readmemh("dyn_shift.hex", cs, 0, int'(head[2]) - 1);
        p = 0;
        @(negedge clk); rst = 1'b0;
        for (int r = 0; r < int'(head[1]); r++) begin
            int W;
            W = int'(cs[p]); n = 11'(W);
            for (int k = 0; k < W; k++) begin start = k == 0; x = cs[p + 1 + k][15:0]; @(negedge clk); end
            start = 1'b0; x = 16'h5a5a; waited = 0;
            while (!ready_q) begin @(negedge clk); waited++; if (waited > 10) $fatal(1, "FAIL row %0d: ready never came", r); end
            if (shift_q !== cs[p + 1 + W][3:0]) $fatal(1, "FAIL row %0d: shift got %0d want %0d", r, shift_q, cs[p + 1 + W]);
            got = 0;
            for (int k = 0; k < W + 3; k++) begin
                start = k == 0; x = k < W ? cs[p + 1 + k][15:0] : 16'h5a5a;
                @(negedge clk);
                if (yv_q) begin
                    if (y_q !== cs[p + 2 + W + got][7:0]) $fatal(1, "FAIL row %0d element %0d: got %0d want %0d", r, got, y_q, $signed(cs[p + 2 + W + got][7:0]));
                    got++;
                    if ((got == W) != done_q) $fatal(1, "FAIL row %0d: done out of place", r);
                end
            end
            start = 1'b0;
            if (got != W) $fatal(1, "FAIL row %0d: %0d of %0d came out", r, got, W);
            p += 2 + 2 * W;
        end
        $display("PASS %0d rows, cycles per row = 2 x width + %0d (shift) + 1", head[1], waited + 1);
        $finish;
    end
endmodule
