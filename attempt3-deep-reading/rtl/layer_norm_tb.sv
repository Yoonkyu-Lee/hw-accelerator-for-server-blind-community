// Test layer_norm. Stream each row, wait for ready, then stream it again with gamma and beta. Compare W outputs with layer_norm_vec.py.
// Count the first pass, statistics/root/reciprocal, second pass, and output cycles per row. Output is in English.
module layer_norm_tb;
    localparam int CAPW = 1 << 16;
    logic [63:0]  head [0:5];
    logic [63:0]  cs   [0:CAPW-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic [9:0]   n;
    logic [30:0]  eps;
    logic signed [15:0] x, y_q;
    logic signed [39:0] gamma, beta;
    logic         ready_q, yv_q, done_q;
    int           ncase, p, got, wait_cycles, longest_wait;

    layer_norm dut (.clk(clk), .rst(rst), .start(start), .n(n), .eps(eps), .x(x), .gamma(gamma), .beta(beta),
                    .ready_q(ready_q), .y_q(y_q), .yv_q(yv_q), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("layer_norm_head.hex", head);
        if (head[0] != dut.ROOT || head[1] != dut.VALUE || head[2] != dut.AFFINE || head[3] != dut.RECIP)
            $fatal(1, "FAIL constants differ from params.py");
        ncase = int'(head[4]);
        if (head[5] > CAPW || ncase < 1) $fatal(1, "FAIL vector sizes %0d %0d", ncase, head[5]);
        $readmemh("layer_norm.hex", cs, 0, int'(head[5]) - 1);
        p = 0; longest_wait = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < ncase; c++) begin
            int W, base;
            W = int'(cs[p]); eps = cs[p + 1][30:0]; base = p + 2;
            n = 10'(W);
            for (int k = 0; k < W; k++) begin
                start = k == 0; x = cs[base + 3 * k][15:0]; gamma = 40'hdeadbeef00; beta = 40'h0badcafe00;
                @(negedge clk);
            end
            start = 1'b0; x = 16'h5a5a;
            wait_cycles = 0;
            while (!ready_q) begin
                @(negedge clk); wait_cycles++;
                if (wait_cycles > 200) $fatal(1, "FAIL case %0d: ready never came", c);
            end
            if (wait_cycles > longest_wait) longest_wait = wait_cycles;
            got = 0;
            for (int k = 0; k < W + 8; k++) begin
                start = k == 0;
                if (k < W) begin x = cs[base + 3 * k][15:0]; gamma = cs[base + 3 * k + 1][39:0]; beta = cs[base + 3 * k + 2][39:0]; end
                else begin x = 16'h5a5a; gamma = 40'hdeadbeef00; beta = 40'h0badcafe00; end
                @(negedge clk);
                if (yv_q) begin
                    if (y_q !== cs[base + 3 * W + got][15:0])
                        $fatal(1, "FAIL case %0d (W %0d) element %0d: got %0d want %0d", c, W, got, y_q, $signed(cs[base + 3 * W + got][15:0]));
                    got++;
                    if (got == W && !done_q) $fatal(1, "FAIL case %0d: done did not come with the last element", c);
                end
                if (k == 0) start = 1'b0;
            end
            start = 1'b0;
            if (got != W) $fatal(1, "FAIL case %0d: %0d of %0d elements came out", c, got, W);
            p = base + 4 * W;
        end
        $display("PASS %0d rows, cycles per row = 2 x width + %0d (statistics, root, reciprocal) + 5", ncase, longest_wait);
        $finish;
    end
endmodule
