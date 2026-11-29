// weighted_values의 시험대. 경우마다 점수를 두 번 흘리고(둘째에는 값 행과 함께) 나오는 D개를 weighted_values_vec.py의 정답과 대조한다.
// 칩 안의 지수 표를 tables.py와 대조하고, start에서 done까지의 클록을 센다. 찍는 글은 영문이다.
module weighted_values_tb;
    localparam int CAPW = 1 << 14;
    localparam int CAPV = 1 << 12;
    logic [63:0]  head [0:5];
    logic [7:0]   expt [0:112];
    logic [63:0]  cs   [0:CAPW-1];
    logic [511:0] vr   [0:CAPV-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0, valid = 1'b0;
    logic [9:0]   n;
    logic [30:0]  mult;
    logic signed [31:0] logit;
    logic [511:0] v;
    logic signed [7:0] y_q;
    logic         yv_q, done_q;
    int           ncase, nv, p, r, got, cycles, longest;

    weighted_values dut (.clk(clk), .rst(rst), .start(start), .n(n), .mult(mult), .logit(logit), .valid(valid), .v(v),
                         .y_q(y_q), .yv_q(yv_q), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("weighted_values_head.hex", head);
        if (head[0] != dut.D || head[1] != dut.RECIP || head[4] != 113)
            $fatal(1, "FAIL constants differ from params.py: D %0d RECIP %0d table %0d", head[0], head[1], head[4]);
        $readmemh("weighted_values_exp.hex", expt);
        for (int i = 0; i < 113; i++)
            if (dut.EXP[8*i +: 8] !== expt[i]) $fatal(1, "FAIL exp table entry %0d: chip %0d tables.py %0d", i, dut.EXP[8*i +: 8], expt[i]);
        ncase = int'(head[2]); nv = int'(head[3]);
        if (ncase < 1 || nv > CAPV) $fatal(1, "FAIL vector sizes %0d %0d", ncase, nv);
        if (head[5] > CAPW) $fatal(1, "FAIL case words %0d exceed capacity", head[5]);
        $readmemh("weighted_values_case.hex", cs, 0, int'(head[5]) - 1);
        $readmemh("weighted_values_v.hex", vr, 0, nv - 1);
        p = 0; r = 0; longest = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < ncase; c++) begin
            int L, base, vbase;
            L = int'(cs[p]); mult = cs[p + 1][30:0]; base = p + 2; vbase = r;
            if (base + 2 * L + 64 > CAPW) $fatal(1, "FAIL case words exceed capacity");
            n = 10'(L);
            for (int pass = 0; pass < 2; pass++)
                for (int k = 0; k < L + 2 * pass; k++) begin   // 둘째 흘림의 값 행은 점수보다 2클록 늦다
                    start = pass == 0 && k == 0;
                    logit = k < L ? cs[base + k][31:0] : 32'h7eadbeef;
                    valid = k < L ? cs[base + k][32] : 1'b1;
                    v = pass == 1 && k >= 2 ? vr[vbase + k - 2] : {8{64'hdead_beef_0bad_cafe}};
                    @(negedge clk);
                end
            start = 1'b0; valid = 1'b0;
            cycles = 2 * L + 2; got = 0;
            while (got < 64) begin
                if (yv_q) begin
                    if (y_q !== cs[base + L + got][7:0])
                        $fatal(1, "FAIL case %0d (L %0d) column %0d: got %0d want %0d", c, L, got, y_q, $signed(cs[base + L + got][7:0]));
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
        $display("PASS %0d rows, %0d keys, cycles per row = 2 x keys + %0d (reciprocal and %0d outputs)", ncase, nv, longest, 64);
        $finish;
    end
endmodule
