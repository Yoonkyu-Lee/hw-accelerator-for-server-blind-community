// Test geglu: load 1025 entries and set the scale per table. Stream one (a, b) per cycle and check the output five cycles later. Output is in English.
module geglu_tb;
    localparam int CAP = 1 << 15;
    localparam int LATENCY = 5;
    logic [63:0]  head [0:3];
    logic [63:0]  mem  [0:CAP-1];
    logic         clk = 1'b0, we = 1'b0;
    logic [10:0]  waddr;
    logic signed [16:0] wdata;
    logic signed [15:0] a, b, y_q;
    logic [31:0]  mult;
    int           p, k, lookups = 0;

    geglu dut (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .a(a), .b(b), .mult(mult), .y_q(y_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("geglu_head.hex", head);
        if (head[0] != 1 << dut.gelu.BITS || head[1] != dut.FRAC) $fatal(1, "FAIL constants differ from params.py");
        if (head[3] > CAP) $fatal(1, "FAIL vector size %0d", head[3]);
        $readmemh("geglu.hex", mem, 0, int'(head[3]) - 1);
        p = 0;
        for (int t = 0; t < int'(head[2]); t++) begin
            mult = mem[p][31:0]; k = int'(mem[p + 1]); p += 2;
            for (int i = 0; i < 1025; i++) begin
                @(negedge clk);
                we = 1'b1; waddr = 11'(i); wdata = mem[p + i][16:0];
            end
            p += 1025;
            @(negedge clk);
            we = 1'b0;
            for (int s = 0; s < k + LATENCY; s++) begin
                if (s >= LATENCY && y_q !== mem[p + 3 * (s - LATENCY) + 2][15:0])
                    $fatal(1, "FAIL table %0d pair %0d: a %0d b %0d got %0d want %0d", t, s - LATENCY, $signed(mem[p + 3 * (s - LATENCY)][15:0]),
                           $signed(mem[p + 3 * (s - LATENCY) + 1][15:0]), y_q, $signed(mem[p + 3 * (s - LATENCY) + 2][15:0]));
                if (s < k) begin a = mem[p + 3 * s][15:0]; b = mem[p + 3 * s + 1][15:0]; end
                @(negedge clk);
            end
            lookups += k;
            p += 3 * k;
        end
        $display("PASS %0d pairs in %0d tables, one per cycle, latency %0d cycles, table load 1025 cycles", lookups, head[2], LATENCY);
        $finish;
    end
endmodule
