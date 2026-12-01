// Test intt_stream. For each modulus, reset the lane, load twiddles, then stream consecutive polynomials.
// Compare every coefficient with intt_stream_vec.py (model/ntt.py inverse). Count first output latency and cycles per polynomial.
// English output because the gate decodes vvp with system encoding.
module intt_stream_tb;
    localparam int N = 2048;
    localparam int ROW = 2 * N;               // One polynomial record: N inputs and N outputs.
    localparam int CAP = 1 << 16;             // Maximum number of words to read.
    localparam int MAX_LATENCY = 4 * N;       // Fail if output has not started after this many cycles.

    logic [31:0] head [0:5];                  // Q1, Q2, N, polynomials per modulus, and two N^-1 values.
    logic [31:0] twv [0:2*N-1];
    logic [31:0] mem [0:CAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, tw_wr_en, y_valid_q;
    logic [10:0] tw_wr_addr;
    logic [27:0] x, tw_wr_data, y;
    int          polys, base, k, o, lat, gaps;

    intt_stream dut (.clk(clk), .rst(rst), .sel(sel), .x(x), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                    .tw_wr_data(tw_wr_data), .y_q(y), .y_valid_q(y_valid_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("intt_stream_head.hex", head);
        if (head[2] !== dut.N || head[4] !== dut.NINV1 || head[5] !== dut.NINV2)
            $fatal(1, "FAIL constants differ from params.py: module %0d %0d %0d, params %0d %0d %0d",
                   dut.N, dut.NINV1, dut.NINV2, head[2], head[4], head[5]);
        polys = head[3];
        if (polys < 1 || 2 * polys * ROW > CAP)
            $fatal(1, "FAIL polynomial count %0d is empty or exceeds the bench capacity", polys);
        $readmemh("intt_stream_tw.hex", twv);
        $readmemh("intt_stream.hex", mem, 0, 2 * polys * ROW - 1);

        for (int s = 0; s < 2; s++) begin
            base = s * polys * ROW;
            @(negedge clk);
            rst = 1'b1; sel = s[0]; x = '0; tw_wr_en = 1'b0;
            for (int t = 1; t < N; t++) begin
                @(negedge clk);
                tw_wr_en = 1'b1; tw_wr_addr = 11'(t); tw_wr_data = twv[s * N + t][27:0];
            end
            @(negedge clk);
            tw_wr_en = 1'b0;
            rst = 1'b0;
            x = mem[base][27:0];
            k = 1; o = 0; lat = -1; gaps = 0;
            while (o < polys * N) begin
                @(negedge clk);
                if (y_valid_q) begin
                    if (lat < 0) lat = k - 1;
                    if (y !== mem[base + (o / N) * ROW + N + o % N][27:0])
                        $fatal(1, "FAIL modulus %0d poly %0d slot %0d: got %h, want %h", s, o / N, o % N,
                               y, mem[base + (o / N) * ROW + N + o % N]);
                    o++;
                end else if (lat >= 0) begin
                    gaps++;                   // Valid dropping after assertion means a gap between polynomials.
                end
                if (k > MAX_LATENCY + polys * N) $fatal(1, "FAIL modulus %0d: only %0d outputs", s, o);
                x = k < polys * N ? mem[base + (k / N) * ROW + k % N][27:0] : 28'd0;
                k++;
            end
            if (gaps != 0) $fatal(1, "FAIL modulus %0d: %0d idle cycles between outputs", s, gaps);
        end
        $display("PASS %0d polynomials of %0d slots, cycles: first input to first output %0d, per polynomial %0d",
                 2 * polys, N, lat, N);
        $finish;
    end
endmodule
