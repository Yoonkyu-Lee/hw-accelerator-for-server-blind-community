// Stream one residual_vec.py element per cycle through residual and check the output two cycles later. Output is in English.
module residual_tb;
    localparam int CAP = 1 << 15;
    localparam int LATENCY = 2;
    logic [63:0]  head [0:1];
    logic [63:0]  mem  [0:CAP-1];
    logic         clk = 1'b0;
    logic signed [15:0] a, b, y_q;
    logic [30:0]  ma, mb;
    int           n;

    residual dut (.clk(clk), .a(a), .b(b), .ma(ma), .mb(mb), .y_q(y_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("residual_head.hex", head);
        if (head[0] != dut.FRAC) $fatal(1, "FAIL MULT_FRAC %0d differs from params.py %0d", dut.FRAC, head[0]);
        n = int'(head[1]);
        if (n < 1 || 5 * n > CAP) $fatal(1, "FAIL vector count %0d", n);
        $readmemh("residual.hex", mem, 0, 5 * n - 1);
        for (int s = 0; s < n + LATENCY; s++) begin
            @(negedge clk);
            if (s >= LATENCY && y_q !== mem[5 * (s - LATENCY) + 4][15:0])
                $fatal(1, "FAIL element %0d: got %0d want %0d", s - LATENCY, y_q, $signed(mem[5 * (s - LATENCY) + 4][15:0]));
            if (s < n) begin a = mem[5 * s][15:0]; b = mem[5 * s + 1][15:0]; ma = mem[5 * s + 2][30:0]; mb = mem[5 * s + 3][30:0]; end
        end
        $display("PASS %0d elements, one per cycle, latency %0d cycles", n, LATENCY);
        $finish;
    end
endmodule
