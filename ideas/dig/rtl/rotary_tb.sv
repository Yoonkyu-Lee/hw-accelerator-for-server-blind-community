// Stream rotary_vec.py elements through rotary, one per cycle, and check outputs two cycles later. Output is in English.
module rotary_tb;
    localparam int CAP = 1 << 15;
    localparam int LATENCY = 2;
    logic [63:0]  head [0:1];
    logic [63:0]  mem  [0:CAP-1];
    logic         clk = 1'b0, neg;
    logic signed [15:0] v, w, sine, cosine, y_q;
    int           n;

    rotary dut (.clk(clk), .v(v), .w(w), .sine(sine), .cosine(cosine), .neg(neg), .y_q(y_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("rotary_head.hex", head);
        if (head[0] != dut.FRAC) $fatal(1, "FAIL ROPE_FRAC %0d differs from params.py %0d", dut.FRAC, head[0]);
        n = int'(head[1]);
        if (n < 1 || 6 * n > CAP) $fatal(1, "FAIL vector count %0d", n);
        $readmemh("rotary.hex", mem, 0, 6 * n - 1);
        for (int s = 0; s < n + LATENCY; s++) begin
            @(negedge clk);
            if (s >= LATENCY && y_q !== mem[6 * (s - LATENCY) + 5][15:0])
                $fatal(1, "FAIL element %0d: got %0d want %0d", s - LATENCY, y_q, $signed(mem[6 * (s - LATENCY) + 5][15:0]));
            if (s < n) begin
                v = mem[6 * s][15:0]; w = mem[6 * s + 1][15:0]; sine = mem[6 * s + 2][15:0]; cosine = mem[6 * s + 3][15:0];
                neg = mem[6 * s + 4][0];
            end
        end
        $display("PASS %0d elements, one per cycle, latency %0d cycles", n, LATENCY);
        $finish;
    end
endmodule
