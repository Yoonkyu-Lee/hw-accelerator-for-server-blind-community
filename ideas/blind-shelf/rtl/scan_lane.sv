// 법 하나의 흘림 줄: 서재 바이트를 흘려 넣으면 숨긴 검색의 응답 계수가 나온다. 정답은 model/search.py의 scan_shelf(법 하나의 몫).
// 길: 부호 바꾸기(search.byte_residue) -> 흘림 변환(ntt_stream) -> 질의의 a 줄, b 줄과 곱하기 -> 축약(reduce_q) -> 자리마다 누산.
// 흘리는 차례(호스트의 약속): 서재를 [다항식 자리 p][묶음 c][자연 순서 계수]로 흘린다. 모델의 서재 배열은 [c][p][계수]다.
//   이 차례면 누산기가 다항식 하나 크기(자리 N개 x 줄 2)로 족하다. 묶음 c = 0에서 누산을 새로 시작하고,
//   마지막 묶음 c = n_groups - 1이 지날 때 누산값을 바로 응답으로 낸다(끝에 비우는 단계가 없다).
// 묶음 수는 호스트가 주는 입력이다: 실제 값이 둘이다(찾기는 params.SEARCH_GROUPS, 받기는 2^nu_2 = 512).
// 응답: 클록마다 자리 하나의 (a 줄, b 줄) 값. 다항식 자리 p 차례, 그 안은 forward의 출력 차례(응답 배열의 계수 차례)다.
// 질의 값은 칩 밖 메모리에서 읽는다: 주소 (c, 자리)를 내면 다음 클록에 a, b 줄 값이 온다(줄은 두 데이터 길로 함께 읽는다).
// 단: 변환 출력 | 질의 읽기 기다림 | 곱셈 | 축약 | 법 덧셈과 누산기. 곱셈과 축약을 떼는 까닭은 butterfly와 같다.
// 한계: 입력은 리셋 뒤 끊김 없이 들어온다고 믿는다(ntt_stream과 같다). 누산기와 변환의 메모리는 플립플롭으로 풀릴 수 있다(합성 미확인).
module scan_lane (
    input  logic        clk,
    input  logic        rst,          // 동기 리셋. 내린 다음 클록의 x가 p = 0, c = 0의 계수 0이다
    input  logic        sel,          // 법 고르기: 0이면 Q1, 1이면 Q2. 줄을 켤 때 정해지는 값으로 본다
    input  logic [7:0]  x,            // 서재 바이트(부호 있는 값의 아래 8비트)
    input  logic        tw_wr_en,     // 회전 인자 넣기: ntt_stream과 같다
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    input  logic [9:0]  n_groups,     // 묶음 수 1..512. 줄을 켤 때 정해지는 값으로 본다
    output logic [8:0]  q_group,      // 질의 메모리 주소: 묶음
    output logic [10:0] q_slot,       // 질의 메모리 주소: 자리(forward의 출력 차례)
    input  logic [27:0] q_a,          // 한 클록 전 주소의 a 줄 값
    input  logic [27:0] q_b,          // 한 클록 전 주소의 b 줄 값
    output logic [27:0] resp_a_q,     // 응답의 a 줄 계수
    output logic [27:0] resp_b_q,     // 응답의 b 줄 계수
    output logic        resp_valid_q
);
    // 시험대가 N과 두 법을 params.py와 대조한다. 묶음 수의 상한은 q_group의 폭(9비트, 받기의 512)이 정한다.
    localparam int N = 2048;
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [27:0] q, xr, y, t1_q, ra, rb;
    logic        y_valid;
    logic [10:0] slot_q;              // 변환 출력의 자리
    logic [8:0]  grp_q;               // 변환 출력의 묶음
    logic [55:0] pa_q, pb_q;
    logic        v_q [0:2];           // 단마다: 값이 있는가, 묶음의 처음인가, 마지막인가, 자리
    logic        first_q [0:2];
    logic        last_q [0:2];
    logic [10:0] slot_p [0:2];
    logic [27:0] acc_a [0:N-1];
    logic [27:0] acc_b [0:N-1];
    logic [28:0] sa, sb;

    assign q  = sel ? Q2 : Q1;
    // search.byte_residue: 128까지는 양수, 129부터는 음수(q - (256 - x)).
    assign xr = x <= 8'd128 ? 28'(x) : q - 28'(9'd256 - 9'(x));

    ntt_stream ns (.clk(clk), .rst(rst), .sel(sel), .x(xr), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                   .tw_wr_data(tw_wr_data), .y(y), .y_valid_q(y_valid));

    assign q_group = grp_q;
    assign q_slot  = slot_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            slot_q <= '0;
            grp_q  <= '0;
            for (int k = 0; k < 3; k++) v_q[k] <= 1'b0;
            resp_valid_q <= 1'b0;
        end else begin
            if (y_valid) begin
                slot_q <= slot_q + 11'd1;
                if (slot_q == 11'(N - 1)) grp_q <= 10'(grp_q) == n_groups - 10'd1 ? 9'd0 : grp_q + 9'd1;
            end
            v_q[0] <= y_valid;
            for (int k = 1; k < 3; k++) v_q[k] <= v_q[k - 1];
            resp_valid_q <= v_q[2] && last_q[2];
        end
        // 단 1: 질의 주소를 낸 클록의 변환 값을 붙잡는다.
        t1_q       <= y;
        first_q[0] <= grp_q == 9'd0;
        last_q[0]  <= 10'(grp_q) == n_groups - 10'd1;
        slot_p[0]  <= slot_q;
        for (int k = 1; k < 3; k++) begin
            first_q[k] <= first_q[k - 1];
            last_q[k]  <= last_q[k - 1];
            slot_p[k]  <= slot_p[k - 1];
        end
        // 단 2: 곱셈.
        pa_q <= q_a * t1_q;
        pb_q <= q_b * t1_q;
    end

    // 단 3: 축약.
    reduce_q red_a (.clk(clk), .sel(sel), .x(pa_q), .y_q(ra));
    reduce_q red_b (.clk(clk), .sel(sel), .x(pb_q), .y_q(rb));

    // 단 4: 묶음의 처음이면 0에서, 아니면 누산값에 법 덧셈(합 < 2q라 한 번 빼면 된다).
    assign sa = (first_q[2] ? 29'd0 : 29'(acc_a[slot_p[2]])) + 29'(ra);
    assign sb = (first_q[2] ? 29'd0 : 29'(acc_b[slot_p[2]])) + 29'(rb);

    always_ff @(posedge clk) begin
        if (v_q[2]) begin
            acc_a[slot_p[2]] <= sa >= 29'(q) ? 28'(sa - 29'(q)) : sa[27:0];
            acc_b[slot_p[2]] <= sb >= 29'(q) ? 28'(sb - 29'(q)) : sb[27:0];
        end
        resp_a_q <= sa >= 29'(q) ? 28'(sa - 29'(q)) : sa[27:0];
        resp_b_q <= sb >= 29'(q) ? 28'(sb - 29'(q)) : sb[27:0];
    end
endmodule
