// Compare round_div at its three widths (attention 47/25, layer normalization 43/32, mean 46/10) with round_div_vec.py. Count cycles per division. Output is in English.
module round_div_tb;
    localparam int CAP = 1 << 13;
    logic [63:0] head [0:2];
    logic [63:0] mem  [0:3*CAP-1];
    logic        clk = 1'b0, rst = 1'b1, s_a = 1'b0, s_n = 1'b0, s_m = 1'b0;
    logic [46:0] num_a; logic [24:0] den_a; logic [47:0] q_a; logic done_a;
    logic [42:0] num_n; logic [31:0] den_n; logic [43:0] q_n; logic done_n;
    logic [45:0] num_m; logic [9:0]  den_m; logic [46:0] q_m; logic done_m;
    int          cnt [3], cycles [3], total, k;

    round_div #(.NW(47), .DW(25)) attn (.clk(clk), .rst(rst), .start(s_a), .num(num_a), .den(den_a), .q_q(q_a), .done_q(done_a));
    round_div #(.NW(43), .DW(32)) norm (.clk(clk), .rst(rst), .start(s_n), .num(num_n), .den(den_n), .q_q(q_n), .done_q(done_n));
    round_div #(.NW(46), .DW(10)) mean (.clk(clk), .rst(rst), .start(s_m), .num(num_m), .den(den_m), .q_q(q_m), .done_q(done_m));

    always #1 clk = ~clk;

    initial begin
        $readmemh("round_div_head.hex", head);
        total = 0;
        for (int u = 0; u < 3; u++) begin cnt[u] = int'(head[u]); total += cnt[u]; end
        if (cnt[0] < 1 || cnt[1] < 1 || cnt[2] < 1 || total > CAP) $fatal(1, "FAIL vector counts");
        $readmemh("round_div.hex", mem, 0, 3 * total - 1);
        @(negedge clk); rst = 1'b0;
        k = 0;
        for (int u = 0; u < 3; u++)
            for (int i = 0; i < cnt[u]; i++) begin
                int c;
                logic [47:0] got;
                case (u)
                    0: begin num_a = mem[3*k][46:0]; den_a = mem[3*k+1][24:0]; s_a = 1'b1; end
                    1: begin num_n = mem[3*k][42:0]; den_n = mem[3*k+1][31:0]; s_n = 1'b1; end
                    default: begin num_m = mem[3*k][45:0]; den_m = mem[3*k+1][9:0]; s_m = 1'b1; end
                endcase
                @(negedge clk); s_a = 1'b0; s_n = 1'b0; s_m = 1'b0;
                c = 1;
                while (!(u == 0 ? done_a : u == 1 ? done_n : done_m)) begin
                    @(negedge clk); c++;
                    if (c > 100) $fatal(1, "FAIL division %0d of kind %0d never finished", i, u);
                end
                cycles[u] = c;
                got = u == 0 ? q_a : u == 1 ? 48'(q_n) : 48'(q_m);
                if (got !== mem[3*k+2][47:0]) $fatal(1, "FAIL kind %0d case %0d: %0d / %0d got %0d want %0d", u, i, mem[3*k], mem[3*k+1], got, mem[3*k+2]);
                k++;
            end
        $display("PASS %0d divisions, %0d cycles (47/25), %0d cycles (43/32), %0d cycles (46/10)", total, cycles[0], cycles[1], cycles[2]);
        $finish;
    end
endmodule
