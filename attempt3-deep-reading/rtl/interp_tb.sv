// Test interp. Load each table (4097 exp or 1025 GELU entries) at one entry per cycle, then stream addresses and compare outputs two cycles later.
// Print table load cycles and lookup latency in English.
module interp_tb;
    localparam int CAP = 1 << 15;
    localparam int LATENCY = 2;
    logic [63:0]  head [0:3];
    logic [63:0]  mem  [0:CAP-1];
    logic         clk = 1'b0, we_e = 1'b0, we_g = 1'b0;
    logic [12:0]  wa_e;
    logic [10:0]  wa_g;
    logic signed [16:0] wdata, y_e, y_g;
    logic [15:0]  x;
    int           p, kind, k, n, lookups = 0;

    interp #(.N(4097), .BITS(4)) expo (.clk(clk), .we(we_e), .waddr(wa_e), .wdata(wdata), .x(x), .y_q(y_e));
    interp #(.N(1025), .BITS(6)) gelu (.clk(clk), .we(we_g), .waddr(wa_g), .wdata(wdata), .x(x), .y_q(y_g));

    always #1 clk = ~clk;

    initial begin
        $readmemh("interp_head.hex", head);
        if (head[0] != 1 << expo.BITS || head[1] != 1 << gelu.BITS) $fatal(1, "FAIL steps differ from params.py");
        if (head[3] > CAP) $fatal(1, "FAIL vector size %0d", head[3]);
        $readmemh("interp.hex", mem, 0, int'(head[3]) - 1);
        p = 0;
        for (int t = 0; t < int'(head[2]); t++) begin
            kind = int'(mem[p]); k = int'(mem[p + 1]); p += 2;
            n = kind == 0 ? 4097 : 1025;
            for (int a = 0; a < n; a++) begin
                @(negedge clk);
                we_e = kind == 0; we_g = kind == 1; wa_e = 13'(a); wa_g = 11'(a); wdata = mem[p + a][16:0];
            end
            p += n;
            @(negedge clk);
            we_e = 1'b0; we_g = 1'b0;
            for (int s = 0; s < k + LATENCY; s++) begin
                if (s >= LATENCY && (kind == 0 ? y_e : y_g) !== mem[p + 2 * (s - LATENCY) + 1][16:0])
                    $fatal(1, "FAIL table %0d lookup %0d: x %0d got %0d want %0d", t, s - LATENCY, mem[p + 2 * (s - LATENCY)],
                           kind == 0 ? y_e : y_g, $signed(mem[p + 2 * (s - LATENCY) + 1][16:0]));
                if (s < k) x = mem[p + 2 * s][15:0];
                @(negedge clk);
            end
            lookups += k;
            p += 2 * k;
        end
        $display("PASS %0d lookups in %0d tables, one per cycle, latency %0d cycles, table load 4097 / 1025 cycles", lookups, head[2], LATENCY);
        $finish;
    end
endmodule
