// mul_add의 시험대. mul_add_vec.py가 쓴 정답(model/scan.py의 mul_add를 DIM0번 접은 값)과 묶음마다 대조하고 사이클을 센다.
// 흘리는 차례: 쓰레기 쌍을 몇 개 넣은 뒤 clear와 함께 첫 묶음을 시작한다(clear가 앞의 누산을 버리는지).
// 짝수 묶음은 valid를 매 클록 넣고, 홀수 묶음은 쌍 사이에 가끔 빈 클록을 넣는다(valid가 낮을 때 쌍을 받지 않는지).
// 묶음 FLIP_GROUP은 첫 쌍 뒤에 sel을 가끔 뒤집어 넣는다. 정답은 그대로다(sel은 묶음의 첫 쌍에서만 읽는다).
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module mul_add_tb;
    localparam int ROW = 3;            // 벡터 한 줄: 법 고르기 a b
    localparam int CAP = 1 << 16;      // 읽을 수 있는 낱말 수의 상한
    localparam int GCAP = 64;          // 묶음 수의 상한
    localparam int JUNK = 37;          // clear 앞에 넣는 쓰레기 쌍의 수. 묶음 길이와 서로소라 clear를 무시하면 경계가 어긋난다
    localparam int MAX_LATENCY = 8;    // 마지막 쌍 뒤 이만큼 기다려도 done이 안 오면 실패
    localparam int FLIP_GROUP = 10;    // 묶음 도중 sel이 바뀌는 묶음: Q1의 첫 무작위 묶음(mul_add_vec.py의 차례)

    // 32비트로 받는다: params.py의 법이 28비트를 넘게 바뀌면 잘리지 않고 상수 대조에서 걸린다.
    logic [31:0] head [0:3];           // Q1 Q2 DIM0 묶음 수
    logic [31:0] mem [0:CAP-1];
    logic [31:0] want [0:GCAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, clear, valid;
    logic [27:0] a, b;
    logic [27:0] acc_q;
    logic        done_q;
    int          groups, got, cyc, start_cyc, first_done_cyc, wait_n;

    mul_add dut (.clk(clk), .rst(rst), .sel(sel), .clear(clear), .valid(valid), .a(a), .b(b),
                 .acc_q(acc_q), .done_q(done_q));

    always #1 clk = ~clk;

    // 사이클 세기와 정답 대조: done이 올 때마다 다음 묶음의 정답과 맞춘다.
    always @(posedge clk) begin
        cyc <= cyc + 1;
        if (!rst && done_q) begin
            if (got >= groups) $fatal(1, "FAIL extra done after %0d groups", groups);
            if (acc_q !== want[got][27:0])
                $fatal(1, "FAIL group %0d: got %h, want %h", got, acc_q, want[got]);
            if (got == 0) first_done_cyc <= cyc;
            got <= got + 1;
        end
    end

    task automatic pair(int k, logic clr, logic flip);
        @(negedge clk);
        sel   = mem[k * ROW + 0][0] ^ flip;
        a     = mem[k * ROW + 1][27:0];
        b     = mem[k * ROW + 2][27:0];
        clear = clr;
        valid = 1'b1;
    endtask

    task automatic idle();
        @(negedge clk);
        a     = '1;   // 받으면 합이 틀어지는 값
        b     = '1;
        clear = 1'b0;
        valid = 1'b0;
    endtask

    initial begin
        $readmemh("mul_add_head.hex", head);
        if (head[0] !== dut.Q1 || head[1] !== dut.Q2 || head[2] !== dut.DIM0)
            $fatal(1, "FAIL constants differ from params.py: module %0d %0d %0d, params %0d %0d %0d",
                   dut.Q1, dut.Q2, dut.DIM0, head[0], head[1], head[2]);
        groups = head[3];
        if (groups < 1 || groups > GCAP || groups * dut.DIM0 * ROW > CAP)
            $fatal(1, "FAIL group count %0d is empty or exceeds the bench capacity", groups);
        $readmemh("mul_add.hex", mem, 0, groups * dut.DIM0 * ROW - 1);
        $readmemh("mul_add_want.hex", want, 0, groups - 1);

        cyc = 0; got = 0;
        rst = 1'b1; clear = 1'b0; valid = 1'b0; sel = 1'b0; a = '0; b = '0;
        repeat (2) @(negedge clk);
        rst = 1'b0;
        for (int k = 0; k < JUNK; k++) pair((groups - 1) * dut.DIM0 + k, 1'b0, 1'b0);  // 마지막(무작위) 묶음의 쌍

        for (int g = 0; g < groups; g++)
            for (int j = 0; j < dut.DIM0; j++) begin
                if (g % 2 == 1 && j % 7 == 3) idle();
                pair(g * dut.DIM0 + j, g == 0 && j == 0, g == FLIP_GROUP && j % 5 == 2);
                if (g == 0 && j == 0) start_cyc = cyc;
            end
        idle();

        wait_n = 0;
        while (got < groups) begin
            @(negedge clk);
            wait_n++;
            if (wait_n > MAX_LATENCY) $fatal(1, "FAIL only %0d of %0d groups done", got, groups);
        end
        // 첫 묶음: 첫 쌍이 들어간 클록부터 done까지. 이어 흘리면 묶음 하나에 DIM0 클록이 든다.
        $display("PASS %0d groups of %0d pairs, %0d cycles from first pair to done", groups, dut.DIM0,
                 first_done_cyc - start_cyc);
        $finish;
    end
endmodule
