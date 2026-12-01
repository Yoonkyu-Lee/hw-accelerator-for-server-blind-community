// Test weighted_values. Load each 4097-entry exponent table. Stream scores twice per case, with values 5 cycles late on the second pass. Check all D outputs.
// Count cycles from start to done. Output is in English.
module weighted_values_tb;
    localparam int CAPW = 1 << 14;
    localparam int CAPV = 1 << 12;
    localparam int VDELAY = 5;
    logic [63:0]   head [0:8];
    logic [63:0]   expt [0:2*4097-1];
    logic [63:0]   cs   [0:CAPW-1];
    logic [1023:0] vr   [0:CAPV-1];
    logic          clk = 1'b0, rst = 1'b1, start = 1'b0, we = 1'b0;
    logic [9:0]    n;
    logic [24:0]   gain;
    logic signed [47:0] score;
    logic [1023:0] v;
    logic [12:0]   waddr;
    logic signed [16:0] wdata;
    logic signed [15:0] y_q;
    logic          yv_q, done_q;
    int            ncase, nv, p, r, got, cycles, longest, loaded;

    weighted_values dut (.clk(clk), .rst(rst), .start(start), .n(n), .gain(gain), .score(score), .v(v),
                         .we(we), .waddr(waddr), .wdata(wdata), .y_q(y_q), .yv_q(yv_q), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("weighted_values_head.hex", head);
        if (head[0] != dut.D || head[1] != dut.LOGIT || head[2] != dut.RECIP || head[3] != 1 << dut.expo.BITS || head[4] != 2)
            $fatal(1, "FAIL constants differ from params.py");
        if (head[8] > (1 << $bits(n)) - 1) $fatal(1, "FAIL key count port too narrow for POSITIONS %0d", head[8]);
        ncase = int'(head[5]); nv = int'(head[7]);
        if (ncase < 1 || nv > CAPV || head[6] > CAPW) $fatal(1, "FAIL vector sizes %0d %0d %0d", ncase, head[6], nv);
        $readmemh("weighted_values_exp.hex", expt);
        $readmemh("weighted_values_case.hex", cs, 0, int'(head[6]) - 1);
        $readmemh("weighted_values_v.hex", vr, 0, nv - 1);
        p = 0; r = 0; longest = 0; loaded = -1;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < ncase; c++) begin
            int L, base, vbase, t;
            t = int'(cs[p]); L = int'(cs[p + 1]); gain = cs[p + 2][24:0]; base = p + 3; vbase = r;
            if (t != loaded) begin
                for (int a = 0; a < 4097; a++) begin
                    we = 1'b1; waddr = 13'(a); wdata = expt[4097 * t + a][16:0];
                    @(negedge clk);
                end
                we = 1'b0; loaded = t;
            end
            n = 10'(L);
            for (int pass = 0; pass < 2; pass++)
                for (int k = 0; k < L + VDELAY * pass; k++) begin
                    start = pass == 0 && k == 0;
                    score = k < L ? cs[base + k][47:0] : 48'h7eadbeef0bad;
                    v = pass == 1 && k >= VDELAY ? vr[vbase + k - VDELAY] : {16{64'hdead_beef_0bad_cafe}};
                    @(negedge clk);
                end
            start = 1'b0;
            cycles = 2 * L + VDELAY; got = 0;
            while (got < 64) begin
                if (yv_q) begin
                    if (y_q !== cs[base + L + got][15:0])
                        $fatal(1, "FAIL case %0d (L %0d) column %0d: got %0d want %0d", c, L, got, y_q, $signed(cs[base + L + got][15:0]));
                    got++;
                    if (got == 64 && !done_q) $fatal(1, "FAIL case %0d: done did not come with the last column", c);
                end
                if (got < 64) begin
                    @(negedge clk); cycles++;
                    if (cycles > 2 * L + 400) $fatal(1, "FAIL case %0d never finished", c);
                end
            end
            if (cycles - 2 * L > longest) longest = cycles - 2 * L;
            @(negedge clk);
            p = base + L + 64; r = vbase + L;
        end
        $display("PASS %0d rows, %0d keys, cycles per row = 2 x keys + %0d (pipeline, reciprocal and %0d outputs), table load 4097 cycles",
                 ncase, nv, longest, 64);
        $finish;
    end
endmodule
