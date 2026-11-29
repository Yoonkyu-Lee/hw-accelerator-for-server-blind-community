// butterfly_gs의 시험대. butterfly_gs_vec.py가 쓴 정답(model/ntt.py의 butterfly_gs)을 한 클록에 하나씩 흘려 대조하고 지연을 센다.
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module butterfly_gs_tb;
    localparam int ROW = 6;           // 벡터 한 줄: 법 고르기 u v w 합 차
    localparam int CAP = 1 << 16;     // 읽을 수 있는 낱말 수의 상한
    localparam int MAX_LATENCY = 8;   // 이만큼 기다려도 정답이 안 나오면 출력이 오지 않는 것으로 본다

    // 32비트로 받는다: params.py의 법이 28비트를 넘게 바뀌면 잘리지 않고 법 대조에서 걸린다.
    logic [31:0] head [0:2];          // Q1 Q2 벡터 개수
    logic [31:0] mem [0:CAP-1];
    logic        clk = 1'b0;
    logic        sel;
    logic [27:0] u, v, w;
    logic [27:0] plus_q, minus_q;
    int          n, lat;

    butterfly_gs dut (.clk(clk), .sel(sel), .u(u), .v(v), .w(w), .plus_q(plus_q), .minus_q(minus_q));

    always #1 clk = ~clk;

    task automatic drive(int k);
        sel = mem[k * ROW + 0][0];
        u   = mem[k * ROW + 1][27:0];
        v   = mem[k * ROW + 2][27:0];
        w   = mem[k * ROW + 3][27:0];
    endtask

    function automatic bit ok(int k);
        return plus_q === mem[k * ROW + 4] && minus_q === mem[k * ROW + 5];
    endfunction

    initial begin
        $readmemh("butterfly_gs_head.hex", head);
        if (head[0] !== dut.Q1 || head[1] !== dut.Q2)
            $fatal(1, "FAIL moduli differ from params.py: module %0d %0d, params %0d %0d",
                   dut.Q1, dut.Q2, head[0], head[1]);
        n = head[2];
        if (n < 1 || n * ROW > CAP)
            $fatal(1, "FAIL vector count %0d is empty or exceeds the bench capacity", n);
        $readmemh("butterfly_gs.hex", mem, 0, n * ROW - 1);

        // 지연 세기: 첫 벡터를 넣고 출력이 정답이 되기까지 지나간 클록을 센다.
        @(negedge clk);
        drive(0);
        lat = 0;
        while (!ok(0)) begin
            @(negedge clk);
            lat++;
            if (lat > MAX_LATENCY) $fatal(1, "FAIL no correct output within %0d cycles", MAX_LATENCY);
        end

        // 흘려 넣기: 클록마다 벡터 하나를 넣고, 센 지연만큼 뒤의 출력을 대조한다.
        for (int s = 0; s < n + lat; s++) begin
            @(negedge clk);
            if (s >= lat && !ok(s - lat))
                $fatal(1, "FAIL vector %0d: got %h %h, want %h %h", s - lat,
                       plus_q, minus_q, mem[(s - lat) * ROW + 4], mem[(s - lat) * ROW + 5]);
            if (s < n) drive(s);
        end
        $display("PASS %0d latency %0d cycles", n, lat);
        $finish;
    end
endmodule
