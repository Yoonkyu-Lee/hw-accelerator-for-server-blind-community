// scan_lane의 시험대. 법마다 줄을 리셋하고 회전 인자를 채운 뒤 서재 바이트를 [다항식 자리][묶음][계수] 차례로 쉬지 않고 흘린다.
// 시험대가 칩 밖 질의 메모리 노릇을 한다(주소를 받은 다음 클록에 a, b 줄 값). 응답의 모든 칸을 scan_lane_vec.py가 쓴 정답
// (model/search.py의 scan_shelf)과 응답 배열 차례로 대조하고, 첫 바이트에서 첫 응답까지와 문서 하나당 클록을 센다.
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module scan_lane_tb;
    localparam int N = 2048;
    localparam int MODS = 2;
    localparam int DOCS_PER_POLY = 5;          // params.SEARCH_DOCS_PER_POLY: 문서 하나당 클록을 셀 때만 쓴다
    localparam int CAP = 1 << 19;              // 질의 메모리 낱말 수의 상한

    logic [31:0] head [0:4];                   // Q1 Q2 N 묶음 수 다항식 수
    logic [31:0] twv [0:MODS*N-1];
    logic [7:0]  lane_in [0:CAP-1];
    logic [31:0] qmem [0:CAP-1];
    logic [31:0] resp [0:CAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, tw_wr_en, resp_valid_q;
    logic [10:0] tw_wr_addr, q_slot;
    logic [5:0]  q_group;
    logic [27:0] tw_wr_data, q_a, q_b, resp_a_q, resp_b_q;
    logic [7:0]  x;
    int          groups, polys, total, k, o, lat, qbase;

    scan_lane dut (.clk(clk), .rst(rst), .sel(sel), .x(x), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                   .tw_wr_data(tw_wr_data), .q_group(q_group), .q_slot(q_slot), .q_a(q_a), .q_b(q_b),
                   .resp_a_q(resp_a_q), .resp_b_q(resp_b_q), .resp_valid_q(resp_valid_q));

    always #1 clk = ~clk;

    // 칩 밖 질의 메모리: 한 클록 늦게 읽힌다.
    always @(posedge clk) begin
        q_a <= qmem[qbase + (q_group * 2 + 0) * N + q_slot][27:0];
        q_b <= qmem[qbase + (q_group * 2 + 1) * N + q_slot][27:0];
    end

    initial begin
        $readmemh("scan_lane_head.hex", head);
        if (head[2] !== dut.N || head[3] !== dut.GROUPS)
            $fatal(1, "FAIL constants differ from params.py: module N %0d GROUPS %0d, params %0d %0d",
                   dut.N, dut.GROUPS, head[2], head[3]);
        groups = head[3];
        polys = head[4];
        total = polys * groups * N;
        if (polys < 1 || total > CAP || MODS * groups * 2 * N > CAP)
            $fatal(1, "FAIL shelf of %0d polynomials exceeds the bench capacity", polys);
        $readmemh("scan_lane_tw.hex", twv);
        $readmemh("scan_lane_in.hex", lane_in, 0, total - 1);
        $readmemh("scan_lane_q.hex", qmem, 0, MODS * groups * 2 * N - 1);
        $readmemh("scan_lane_resp.hex", resp, 0, polys * MODS * 2 * N - 1);

        for (int s = 0; s < MODS; s++) begin
            qbase = s * groups * 2 * N;
            @(negedge clk);
            rst = 1'b1; sel = s[0]; x = '0; tw_wr_en = 1'b0;
            for (int t = 1; t < N; t++) begin
                @(negedge clk);
                tw_wr_en = 1'b1; tw_wr_addr = 11'(t); tw_wr_data = twv[s * N + t][27:0];
            end
            @(negedge clk);
            tw_wr_en = 1'b0;
            rst = 1'b0;
            x = lane_in[0];
            k = 1; o = 0; lat = -1;
            while (o < polys * N) begin
                @(negedge clk);
                if (resp_valid_q) begin
                    if (lat < 0) lat = k - 1;
                    // 응답 배열 차례: [다항식 자리][법][줄][계수]
                    if (resp_a_q !== resp[(((o / N) * MODS + s) * 2 + 0) * N + o % N][27:0] ||
                        resp_b_q !== resp[(((o / N) * MODS + s) * 2 + 1) * N + o % N][27:0])
                        $fatal(1, "FAIL modulus %0d poly %0d slot %0d: got %h %h, want %h %h", s, o / N, o % N,
                               resp_a_q, resp_b_q, resp[(((o / N) * MODS + s) * 2 + 0) * N + o % N],
                               resp[(((o / N) * MODS + s) * 2 + 1) * N + o % N]);
                    o++;
                end
                if (k > total + 4 * N) $fatal(1, "FAIL modulus %0d: only %0d responses", s, o);
                x = k < total ? lane_in[k] : 8'd0;
                k++;
            end
        end
        // 줄은 클록마다 서재 바이트 하나를 받으므로 다항식 하나(문서 DOCS_PER_POLY개)에 N 클록이다.
        $display("PASS %0d moduli, %0d groups x %0d polynomial, cycles: first byte to first response %0d, per polynomial %0d (%0d documents)",
                 MODS, groups, polys, lat, N, DOCS_PER_POLY);
        $finish;
    end
endmodule
