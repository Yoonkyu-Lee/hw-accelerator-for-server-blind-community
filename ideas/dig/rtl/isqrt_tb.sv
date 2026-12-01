// Compare isqrt with math.isqrt vectors from isqrt_vec.py and count cycles per root. Output is in English.
module isqrt_tb;
    localparam int CAP = 1 << 12;
    logic [63:0] head [0:0];
    logic [63:0] mem  [0:2*CAP-1];
    logic        clk = 1'b0, rst = 1'b1, start = 1'b0, done_q;
    logic [63:0] x;
    logic [31:0] root;
    int          n, cycles;

    isqrt dut (.clk(clk), .rst(rst), .start(start), .x(x), .root(root), .done_q(done_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("isqrt_head.hex", head);
        n = int'(head[0]);
        if (n < 1 || n > CAP) $fatal(1, "FAIL vector count %0d", n);
        $readmemh("isqrt.hex", mem, 0, 2 * n - 1);
        @(negedge clk); rst = 1'b0;
        for (int i = 0; i < n; i++) begin
            x = mem[2*i]; start = 1'b1;
            @(negedge clk); start = 1'b0;
            cycles = 1;
            while (!done_q) begin
                @(negedge clk); cycles++;
                if (cycles > 100) $fatal(1, "FAIL root %0d never finished", i);
            end
            if (root !== mem[2*i+1][31:0]) $fatal(1, "FAIL isqrt(%0d) got %0d want %0d", mem[2*i], root, mem[2*i+1]);
        end
        $display("PASS %0d roots, %0d cycles each", n, cycles);
        $finish;
    end
endmodule
