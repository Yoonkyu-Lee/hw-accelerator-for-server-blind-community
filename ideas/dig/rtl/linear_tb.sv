// linear의 시험대. linear_vec.py의 출력 채널들을 쉬지 않고 이어 흘리고, 몇 곳에서는 일부러 쉰다. done마다 차례대로 정답과 대조한다.
// 누산(acc_q)은 accv_q에서, 되돌린 값(y_q)은 done_q에서 대조한다. 편향과 배율은 채널의 마지막 묶음 다음 클록에(계수 기억의 한 클록 지연을 흉내 낸다), 그 밖의 클록에는 쓰레기 값을 준다. 채널마다 start에서 done까지의 클록을 센다. 찍는 글은 영문이다.
module linear_tb;
    localparam int CAP_JOB = 1 << 13;
    localparam int CAP_ELEM = 1 << 17;
    localparam int WORDS = 5;               // 묶음 수, 편향, 배율, y 정답, 누산 정답

    logic [63:0]  head [0:3];               // LANES WIDE_MULT_FRAC 채널 수 묶음 줄 수
    logic [63:0]  js   [0:CAP_JOB*WORDS-1];
    logic [511:0] el   [0:CAP_ELEM-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic [11:0]  n;
    logic [255:0] x, w;
    logic signed [47:0] bias, bias_now;
    logic [39:0]  mult, mult_now;
    logic signed [15:0] y_q;
    logic signed [47:0] acc_q;
    logic         done_q, accv_q;
    int           njob, nelem, done_count = 0, acc_count = 0, cycle = 0, start_cycle [0:CAP_JOB-1], first_latency = -1;

    linear dut (.clk(clk), .rst(rst), .start(start), .n(n), .x(x), .w(w), .bias(bias), .mult(mult),
                .acc_q(acc_q), .accv_q(accv_q), .y_q(y_q), .done_q(done_q));

    always #1 clk = ~clk;
    always @(posedge clk) begin cycle <= cycle + 1; bias <= bias_now; mult <= mult_now; end

    function automatic int groups(int c);
        return int'(js[c * WORDS][11:0]);
    endfunction

    always @(posedge clk) if (accv_q) begin
        if (acc_q !== js[acc_count * WORDS + 4][47:0])
            $fatal(1, "FAIL channel %0d (groups %0d) acc: got %0d want %0d", acc_count, groups(acc_count), acc_q,
                   $signed(js[acc_count * WORDS + 4][47:0]));
        acc_count <= acc_count + 1;
    end
    always @(posedge clk) if (done_q) begin
        if (y_q !== js[done_count * WORDS + 3][15:0])
            $fatal(1, "FAIL channel %0d (groups %0d): got %0d want %0d", done_count, groups(done_count), y_q,
                   $signed(js[done_count * WORDS + 3][15:0]));
        if (first_latency < 0) first_latency = cycle - start_cycle[done_count];
        done_count <= done_count + 1;
    end

    initial begin
        int e;
        $readmemh("linear_head.hex", head);
        if (head[0] != dut.LANES || head[1] != dut.rq.MULT_FRAC)
            $fatal(1, "FAIL constants differ from params.py: LANES %0d MULT_FRAC %0d", head[0], head[1]);
        njob = int'(head[2]); nelem = int'(head[3]);
        if (njob < 1 || njob > CAP_JOB || nelem > CAP_ELEM) $fatal(1, "FAIL vector sizes %0d %0d", njob, nelem);
        $readmemh("linear_case.hex", js, 0, njob * WORDS - 1);
        $readmemh("linear_elem.hex", el, 0, nelem - 1);
        e = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < njob; c++) begin
            if (c % 37 == 5) repeat (3) @(negedge clk);   // 가끔 쉬어 채널 사이가 비는 경우도 본다
            for (int k = 0; k < groups(c); k++) begin
                start = k == 0;
                n = 12'(groups(c));
                x = el[e][255:0];
                w = el[e][511:256];
                bias_now = k == groups(c) - 1 ? js[c * WORDS + 1][47:0] : 48'hdeadbeef0bad;
                mult_now = k == groups(c) - 1 ? js[c * WORDS + 2][39:0] : 40'h5a5a5a5a5a;
                if (k == 0) start_cycle[c] = cycle;
                e++;
                @(negedge clk);
            end
            start = 1'b0;
            bias_now = 48'hdeadbeef0bad; mult_now = 40'h5a5a5a5a5a;
        end
        repeat (8) @(negedge clk);
        if (done_count != njob || acc_count != njob) $fatal(1, "FAIL %0d / %0d of %0d channels finished", acc_count, done_count, njob);
        $display("PASS %0d channels, %0d groups, 16 s16 x s16 products per cycle, first channel (%0d groups) start to done %0d cycles",
                 njob, nelem, groups(0), first_latency);
        $finish;
    end
endmodule
