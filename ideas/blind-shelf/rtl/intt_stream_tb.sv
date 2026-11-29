// intt_stream의 시험대. 법마다 줄을 리셋하고 회전 인자를 채운 뒤, 그 법의 다항식들을 쉬지 않고 이어 흘려
// intt_stream_vec.py가 쓴 정답(model/ntt.py의 inverse)과 모든 칸을 대조한다. 첫 출력까지의 지연과 다항식 하나의 클록을 센다.
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module intt_stream_tb;
    localparam int N = 2048;
    localparam int ROW = 2 * N;               // 다항식 한 줄: 입력 N 출력 N
    localparam int CAP = 1 << 16;             // 읽을 수 있는 낱말 수의 상한
    localparam int MAX_LATENCY = 4 * N;       // 이만큼 흘려도 출력이 안 나오면 실패

    logic [31:0] head [0:5];                  // Q1 Q2 N 법마다 다항식 수 N^-1 두 개
    logic [31:0] twv [0:2*N-1];
    logic [31:0] mem [0:CAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, tw_wr_en, y_valid_q;
    logic [10:0] tw_wr_addr;
    logic [27:0] x, tw_wr_data, y;
    int          polys, base, k, o, lat, gaps;

    intt_stream dut (.clk(clk), .rst(rst), .sel(sel), .x(x), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                    .tw_wr_data(tw_wr_data), .y_q(y), .y_valid_q(y_valid_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("intt_stream_head.hex", head);
        if (head[2] !== dut.N || head[4] !== dut.NINV1 || head[5] !== dut.NINV2)
            $fatal(1, "FAIL constants differ from params.py: module %0d %0d %0d, params %0d %0d %0d",
                   dut.N, dut.NINV1, dut.NINV2, head[2], head[4], head[5]);
        polys = head[3];
        if (polys < 1 || 2 * polys * ROW > CAP)
            $fatal(1, "FAIL polynomial count %0d is empty or exceeds the bench capacity", polys);
        $readmemh("intt_stream_tw.hex", twv);
        $readmemh("intt_stream.hex", mem, 0, 2 * polys * ROW - 1);

        for (int s = 0; s < 2; s++) begin
            base = s * polys * ROW;
            @(negedge clk);
            rst = 1'b1; sel = s[0]; x = '0; tw_wr_en = 1'b0;
            for (int t = 1; t < N; t++) begin
                @(negedge clk);
                tw_wr_en = 1'b1; tw_wr_addr = 11'(t); tw_wr_data = twv[s * N + t][27:0];
            end
            @(negedge clk);
            tw_wr_en = 1'b0;
            rst = 1'b0;
            x = mem[base][27:0];
            k = 1; o = 0; lat = -1; gaps = 0;
            while (o < polys * N) begin
                @(negedge clk);
                if (y_valid_q) begin
                    if (lat < 0) lat = k - 1;
                    if (y !== mem[base + (o / N) * ROW + N + o % N][27:0])
                        $fatal(1, "FAIL modulus %0d poly %0d slot %0d: got %h, want %h", s, o / N, o % N,
                               y, mem[base + (o / N) * ROW + N + o % N]);
                    o++;
                end else if (lat >= 0) begin
                    gaps++;                   // 켜진 뒤 꺼지면 다항식 사이에 쉬는 클록이 있다는 뜻이다
                end
                if (k > MAX_LATENCY + polys * N) $fatal(1, "FAIL modulus %0d: only %0d outputs", s, o);
                x = k < polys * N ? mem[base + (k / N) * ROW + k % N][27:0] : 28'd0;
                k++;
            end
            if (gaps != 0) $fatal(1, "FAIL modulus %0d: %0d idle cycles between outputs", s, gaps);
        end
        $display("PASS %0d polynomials of %0d slots, cycles: first input to first output %0d, per polynomial %0d",
                 2 * polys, N, lat, N);
        $finish;
    end
endmodule
