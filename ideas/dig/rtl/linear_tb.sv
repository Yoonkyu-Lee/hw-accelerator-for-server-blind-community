// linear의 시험대. linear_vec.py의 경우들을 차례로 흘린다. 두 폭이 모두 LANES 이상이면 start를 쉬지 않고 잇고, 아니면 done을 기다린다.
// 흘리는 채널의 편향과 배율은 아직 done이 안 난 가장 오래된 경우의 것을 준다. 경우마다 start에서 done까지의 클록을 센다. 찍는 글은 영문이다.
module linear_tb;
    localparam int CAP_CASE = 1 << 12;
    localparam int CAP_ELEM = 1 << 15;
    localparam int WORDS = 1 + 3 * 16;      // n, 편향, 배율, 정답

    logic [63:0]  head [0:3];               // LANES MULT_FRAC 경우 수 원소 줄 수
    logic [63:0]  cs   [0:CAP_CASE-1];
    logic [135:0] el   [0:CAP_ELEM-1];
    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic [15:0]  n;
    logic signed [7:0] x;
    logic [127:0] w;
    logic [3:0]   ch;
    logic signed [31:0] bias_c;
    logic [30:0]  mult_c;
    logic [127:0] y_q;
    logic         done_q;
    int           ncase, nelem, done_count = 0, fin_count = 0, start_cycle [0:CAP_CASE/WORDS], cycle = 0;

    linear dut (.clk(clk), .rst(rst), .start(start), .n(n), .x(x), .w(w), .ch(ch), .bias_c(bias_c),
                .mult_c(mult_c), .y_q(y_q), .done_q(done_q));

    always #1 clk = ~clk;
    always @(posedge clk) cycle <= cycle + 1;

    function automatic int width(int c);
        return int'(cs[c * WORDS][15:0]);
    endfunction

    // 누산이 끝난 경우마다 흘리기가 시작되므로, 계수는 마지막으로 누산이 끝난 경우의 것이다
    always @(posedge clk) if (dut.fin2_q) fin_count <= fin_count + 1;
    assign bias_c = cs[(fin_count - 1) * WORDS + 1 + ch][31:0];
    assign mult_c = cs[(fin_count - 1) * WORDS + 17 + ch][30:0];

    always @(posedge clk) if (done_q) begin
        for (int j = 0; j < 16; j++)
            if (y_q[8 * j +: 8] !== cs[done_count * WORDS + 33 + j][7:0])
                $fatal(1, "FAIL case %0d (n %0d) channel %0d: got %0d want %0d", done_count, width(done_count), j,
                       $signed(y_q[8 * j +: 8]), $signed(cs[done_count * WORDS + 33 + j][7:0]));
        $display("case %0d n %0d cycles start to done %0d", done_count, width(done_count), cycle - start_cycle[done_count]);
        done_count <= done_count + 1;
    end

    initial begin
        int e;
        $readmemh("linear_head.hex", head);
        if (head[0] != dut.LANES || head[1] != dut.rq.MULT_FRAC)
            $fatal(1, "FAIL constants differ from params.py: LANES %0d MULT_FRAC %0d", head[0], head[1]);
        ncase = int'(head[2]); nelem = int'(head[3]);
        if (ncase < 1 || ncase * WORDS > CAP_CASE || nelem > CAP_ELEM) $fatal(1, "FAIL vector sizes %0d %0d", ncase, nelem);
        $readmemh("linear_case.hex", cs, 0, ncase * WORDS - 1);
        $readmemh("linear_elem.hex", el, 0, nelem - 1);
        e = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < ncase; c++) begin
            if (c > 0 && (width(c - 1) < 16 || width(c) < 16))
                while (done_count < c) begin
                    @(negedge clk);
                    if (cycle - start_cycle[c - 1] > width(c - 1) + 100) $fatal(1, "FAIL case %0d never finished", c - 1);
                end
            for (int k = 0; k < width(c); k++) begin
                start = k == 0;
                n = 16'(width(c));
                x = el[e][7:0];
                w = el[e][135:8];
                if (k == 0) start_cycle[c] = cycle;
                e++;
                @(negedge clk);
            end
            start = 1'b0;
        end
        while (done_count < ncase) begin
            @(negedge clk);
            if (cycle - start_cycle[ncase - 1] > width(ncase - 1) + 100) $fatal(1, "FAIL done never came");
        end
        $display("PASS %0d cases, %0d elements, one element per cycle", ncase, nelem);
        $finish;
    end
endmodule
