// scan_lane의 시험대. 구성(묶음 수, 다항식 수)마다, 법마다 줄을 리셋하고 묶음 수를 주고 회전 인자를 채운 뒤 서재 바이트를
// [다항식 자리][묶음][계수] 차례로 쉬지 않고 흘린다. 시험대가 칩 밖 질의 메모리 노릇을 한다(주소를 받은 다음 클록에 a, b 줄 값).
// 응답의 모든 칸을 scan_lane_vec.py가 쓴 정답(model/search.py의 scan_shelf)과 응답 배열 차례로 대조하고, resp_valid가 켜지는
// 클록이 "마지막 묶음이 지나는 때"와 정확히 맞는지(다항식 사이의 꺼진 구간 포함) 본다. 첫 바이트에서 첫 응답까지 클록을 센다.
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module scan_lane_tb;
    localparam int N = 2048;
    localparam int MODS = 2;
    localparam int DOCS_PER_POLY = 5;          // params.SEARCH_DOCS_PER_POLY와 대조한다. 문서 하나당 클록을 셀 때만 쓴다
    localparam int CAP = 1 << 20;              // 읽을 수 있는 낱말 수의 상한
    localparam int HCAP = 16;                  // scan_lane_vec.py의 HEAD_WORDS

    logic [31:0] head [0:HCAP-1];              // Q1 Q2 N 다항식당 문서 수 구성 수, 구성마다 묶음 수 다항식 수
    logic [31:0] twv [0:MODS*N-1];
    logic [7:0]  lane_in [0:CAP-1];
    logic [31:0] qmem [0:CAP-1];
    logic [31:0] resp [0:CAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, tw_wr_en, resp_valid_q;
    logic [9:0]  n_groups;
    logic [10:0] tw_wr_addr, q_slot;
    logic [8:0]  q_group;
    logic [27:0] tw_wr_data, q_a, q_b, resp_a_q, resp_b_q;
    logic [7:0]  x;
    int          configs, groups, polys, total, k, o, lat, first_lat, in_base, q_base, r_base, qbase, want_k;
    int          n_in, n_q, n_resp, done_k;

    scan_lane dut (.clk(clk), .rst(rst), .sel(sel), .x(x), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                   .tw_wr_data(tw_wr_data), .n_groups(n_groups), .q_group(q_group), .q_slot(q_slot), .q_a(q_a),
                   .q_b(q_b), .resp_a_q(resp_a_q), .resp_b_q(resp_b_q), .resp_valid_q(resp_valid_q));

    always #1 clk = ~clk;

    // 칩 밖 질의 메모리: 한 클록 늦게 읽힌다.
    always @(posedge clk) begin
        q_a <= qmem[qbase + (q_group * 2 + 0) * N + q_slot][27:0];
        q_b <= qmem[qbase + (q_group * 2 + 1) * N + q_slot][27:0];
    end

    initial begin
        $readmemh("scan_lane_head.hex", head);
        if (head[0] !== dut.red_a.Q1 || head[1] !== dut.red_a.Q2 || head[2] !== dut.N || head[3] !== DOCS_PER_POLY)
            $fatal(1, "FAIL constants differ from params.py: module %0d %0d %0d %0d, params %0d %0d %0d %0d",
                   dut.red_a.Q1, dut.red_a.Q2, dut.N, DOCS_PER_POLY, head[0], head[1], head[2], head[3]);
        configs = head[4];
        if (configs < 1 || 5 + 2 * configs > HCAP) $fatal(1, "FAIL config count %0d", configs);
        n_in = 0; n_q = 0; n_resp = 0;
        for (int c = 0; c < configs; c++) begin
            n_in += head[6 + 2 * c] * head[5 + 2 * c] * N;
            n_q += MODS * head[5 + 2 * c] * 2 * N;
            n_resp += head[6 + 2 * c] * MODS * 2 * N;
        end
        if (n_in > CAP || n_q > CAP || n_resp > CAP) $fatal(1, "FAIL vectors exceed the bench capacity");
        $readmemh("scan_lane_tw.hex", twv);
        $readmemh("scan_lane_in.hex", lane_in, 0, n_in - 1);
        $readmemh("scan_lane_q.hex", qmem, 0, n_q - 1);
        $readmemh("scan_lane_resp.hex", resp, 0, n_resp - 1);

        in_base = 0; q_base = 0; r_base = 0; first_lat = -1;
        for (int c = 0; c < configs; c++) begin
            groups = head[5 + 2 * c];
            polys = head[6 + 2 * c];
            total = polys * groups * N;
            if (groups < 2 || groups > 512 || polys < 1) $fatal(1, "FAIL config %0d: %0d groups, %0d polys", c, groups, polys);
            for (int s = 0; s < MODS; s++) begin
                qbase = q_base + s * groups * 2 * N;
                @(negedge clk);
                rst = 1'b1; sel = s[0]; x = '0; tw_wr_en = 1'b0; n_groups = 10'(groups);
                for (int t = 1; t < N; t++) begin
                    @(negedge clk);
                    tw_wr_en = 1'b1; tw_wr_addr = 11'(t); tw_wr_data = twv[s * N + t][27:0];
                end
                @(negedge clk);
                tw_wr_en = 1'b0;
                rst = 1'b0;
                x = lane_in[in_base];
                // 마지막 정답 응답 뒤 N 클록까지 본다. 그 뒤에 흘린 0은 다음 다항식으로 읽혀 묶음 수 x N 클록 뒤에 응답이 나오므로
                // (묶음 수가 2 이상이면) 이 창 안에서 켜지는 resp_valid는 모두 잘못이다.
                k = 1; o = 0; lat = -1; done_k = -1;
                while (done_k < 0 ? k <= total + 4 * N : k <= done_k + N) begin
                    @(negedge clk);
                    if (resp_valid_q) begin
                        if (lat < 0) lat = k - 1;
                        // 다항식 p의 자리 z는 그 다항식의 마지막 묶음이 지날 때 나온다: 첫 응답에서 p * groups * N + z 클록 뒤.
                        want_k = lat + (o / N) * groups * N + o % N;
                        if (o >= polys * N || k - 1 != want_k)
                            $fatal(1, "FAIL config %0d modulus %0d: response %0d at cycle %0d, want cycle %0d", c, s, o, k - 1, want_k);
                        // 응답 배열 차례: [다항식 자리][법][줄][계수]
                        if (resp_a_q !== resp[r_base + (((o / N) * MODS + s) * 2 + 0) * N + o % N][27:0] ||
                            resp_b_q !== resp[r_base + (((o / N) * MODS + s) * 2 + 1) * N + o % N][27:0])
                            $fatal(1, "FAIL config %0d modulus %0d poly %0d slot %0d: got %h %h, want %h %h", c, s,
                                   o / N, o % N, resp_a_q, resp_b_q,
                                   resp[r_base + (((o / N) * MODS + s) * 2 + 0) * N + o % N],
                                   resp[r_base + (((o / N) * MODS + s) * 2 + 1) * N + o % N]);
                        o++;
                        if (o == polys * N) done_k = k;
                    end
                    x = k < total ? lane_in[in_base + k] : 8'd0;
                    k++;
                end
                if (o != polys * N) $fatal(1, "FAIL config %0d modulus %0d: %0d responses, want %0d", c, s, o, polys * N);
                if (first_lat < 0) first_lat = lat;
            end
            in_base += total;
            q_base += MODS * groups * 2 * N;
            r_base += polys * MODS * 2 * N;
        end
        // 줄은 클록마다 서재 바이트 하나를 받으므로 다항식 하나(문서 DOCS_PER_POLY개)에 N 클록이다.
        $display("PASS %0d configs x %0d moduli, cycles: first byte to first response %0d (config 0), per polynomial %0d (%0d documents)",
                 configs, MODS, first_lat, N, DOCS_PER_POLY);
        $finish;
    end
endmodule
