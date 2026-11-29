// round_div의 시험대. 값 섞기 폭(55/17)과 층 정규화 폭(43/32)의 두 실체를 round_div_vec.py의 정답과 대조하고 나눗셈 한 번의 클록을 센다. 찍는 글은 영문이다.
module round_div_tb;
    localparam int CAP = 1 << 13;
    logic [63:0] head [0:1];
    logic [63:0] mem  [0:3*CAP-1];
    logic        clk = 1'b0, rst = 1'b1, s_a = 1'b0, s_n = 1'b0;
    logic [54:0] num_a; logic [16:0] den_a; logic [55:0] q_a; logic done_a;
    logic [42:0] num_n; logic [31:0] den_n; logic [43:0] q_n; logic done_n;
    int          na, nn, cycles_a, cycles_n;

    round_div #(.NW(55), .DW(17)) attn (.clk(clk), .rst(rst), .start(s_a), .num(num_a), .den(den_a), .q_q(q_a), .done_q(done_a));
    round_div #(.NW(43), .DW(32)) norm (.clk(clk), .rst(rst), .start(s_n), .num(num_n), .den(den_n), .q_q(q_n), .done_q(done_n));

    always #1 clk = ~clk;

    initial begin
        $readmemh("round_div_head.hex", head);
        na = int'(head[0]); nn = int'(head[1]);
        if (na < 1 || nn < 1 || na + nn > CAP) $fatal(1, "FAIL vector counts %0d %0d", na, nn);
        $readmemh("round_div.hex", mem, 0, 3 * (na + nn) - 1);
        @(negedge clk); rst = 1'b0;
        for (int i = 0; i < na + nn; i++) begin
            int c;
            if (i < na) begin num_a = mem[3*i][54:0]; den_a = mem[3*i+1][16:0]; s_a = 1'b1; end
            else begin num_n = mem[3*i][42:0]; den_n = mem[3*i+1][31:0]; s_n = 1'b1; end
            @(negedge clk); s_a = 1'b0; s_n = 1'b0;
            c = 1;
            while (!(i < na ? done_a : done_n)) begin
                @(negedge clk); c++;
                if (c > 100) $fatal(1, "FAIL division %0d never finished", i);
            end
            if (i < na) begin
                cycles_a = c;
                if (q_a !== mem[3*i+2][55:0]) $fatal(1, "FAIL attention %0d: %0d / %0d got %0d want %0d", i, mem[3*i], mem[3*i+1], q_a, mem[3*i+2]);
            end else begin
                cycles_n = c;
                if (q_n !== mem[3*i+2][43:0]) $fatal(1, "FAIL norm %0d: %0d / %0d got %0d want %0d", i, mem[3*i], mem[3*i+1], q_n, mem[3*i+2]);
            end
        end
        $display("PASS %0d divisions, %0d cycles (55/17), %0d cycles (43/32)", na + nn, cycles_a, cycles_n);
        $finish;
    end
endmodule
