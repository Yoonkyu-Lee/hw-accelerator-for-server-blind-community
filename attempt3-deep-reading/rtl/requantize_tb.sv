// Stream one requantize_vec.py vector per cycle through requantize, compare results, and count latency. English output because the gate uses system encoding.
module requantize_tb;
    localparam int CAP = 1 << 15;
    localparam int LATENCY = 3;

    logic [63:0]        head [0:1];     // MULT_FRAC and vector count.
    logic [63:0]        mem [0:CAP-1];
    logic               clk = 1'b0;
    logic signed [47:0] acc;
    logic        [39:0] mult;
    logic signed [15:0] y_q;
    int                 n;

    requantize dut (.clk(clk), .acc(acc), .mult(mult), .y_q(y_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("requantize_head.hex", head);
        if (head[0] != dut.MULT_FRAC) $fatal(1, "FAIL MULT_FRAC %0d differs from params.py %0d", dut.MULT_FRAC, head[0]);
        n = int'(head[1]);
        if (n < 1 || 3 * n > CAP) $fatal(1, "FAIL vector count %0d", n);
        $readmemh("requantize.hex", mem, 0, 3 * n - 1);
        for (int s = 0; s < n + LATENCY; s++) begin
            @(negedge clk);
            if (s >= LATENCY && y_q !== mem[3 * (s - LATENCY) + 2][15:0])
                $fatal(1, "FAIL vector %0d: acc %0d mult %0d got %0d want %0d", s - LATENCY,
                       $signed(mem[3 * (s - LATENCY)][47:0]), mem[3 * (s - LATENCY) + 1][39:0], y_q,
                       $signed(mem[3 * (s - LATENCY) + 2][15:0]));
            if (s < n) begin
                acc  = mem[3 * s][47:0];
                mult = mem[3 * s + 1][39:0];
            end
        end
        $display("PASS %0d latency %0d cycles, one per cycle", n, LATENCY);
        $finish;
    end
endmodule
