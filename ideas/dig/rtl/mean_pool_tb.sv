// Test mean_pool. Pulse start with n, scale, and columns. Wait for ready, stream columns without gaps, and check each output.
// Count reciprocal wait and per-row cycles. Output is in English.
module mean_pool_tb;
    localparam int CAPW = 1 << 16;
    logic [63:0]  head [0:5];
    logic [63:0]  cs   [0:CAPW-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic [9:0]   n, cols;
    logic [30:0]  mult;
    logic signed [15:0] x, y_q;
    logic         ready_q, yv_q, done_q;
    int           ncase, p, got, waited, longest_wait;

    mean_pool dut (.clk(clk), .rst(rst), .start(start), .n(n), .cols(cols), .mult(mult), .x(x),
                   .ready_q(ready_q), .y_q(y_q), .yv_q(yv_q), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("mean_pool_head.hex", head);
        if (head[0] != dut.RECIP || head[0] + head[1] != dut.SHIFT) $fatal(1, "FAIL constants differ from params.py");
        if (head[4] > (1 << $bits(n)) - 1 || head[5] > (1 << $bits(cols)) - 1) $fatal(1, "FAIL ports too narrow for POSITIONS or MODERN_HIDDEN");
        ncase = int'(head[2]);
        if (head[3] > CAPW || ncase < 1) $fatal(1, "FAIL vector sizes %0d %0d", ncase, head[3]);
        $readmemh("mean_pool.hex", cs, 0, int'(head[3]) - 1);
        p = 0; longest_wait = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < ncase; c++) begin
            int N, C, base;
            N = int'(cs[p]); C = int'(cs[p + 1]); base = p + 3;
            n = 10'(N); cols = 10'(C); mult = cs[p + 2][30:0]; start = 1'b1;
            @(negedge clk);
            start = 1'b0; n = 10'h3ff; cols = 10'h3ff; mult = 31'h5a5a5a5a;
            waited = 1;
            while (!ready_q) begin
                @(negedge clk); waited++;
                if (waited > 100) $fatal(1, "FAIL case %0d: ready never came", c);
            end
            if (waited > longest_wait) longest_wait = waited;
            got = 0;
            for (int k = 0; k < N * C + 4; k++) begin
                start = k == 0;
                x = k < N * C ? cs[base + k][15:0] : 16'h5a5a;
                @(negedge clk);
                if (yv_q) begin
                    if (y_q !== cs[base + N * C + got][15:0])
                        $fatal(1, "FAIL case %0d (n %0d) column %0d: got %0d want %0d", c, N, got, y_q, $signed(cs[base + N * C + got][15:0]));
                    got++;
                    if ((got == C) != done_q) $fatal(1, "FAIL case %0d: done out of place at column %0d", c, got);
                end
            end
            start = 1'b0;
            if (got != C) $fatal(1, "FAIL case %0d: %0d of %0d columns came out", c, got, C);
            p = base + N * C + C;
        end
        $display("PASS %0d rows, cycles per row = %0d (reciprocal) + tokens x columns + 2", ncase, longest_wait);
        $finish;
    end
endmodule
