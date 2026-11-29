// 서재를 훑는 곱하고 더하는 줄 하나: (a, b) 쌍 DIM0개의 곱을 법 q로 줄여 더한 값을 낸다. 정답은 model/scan.py의 mul_add.
// 축약 위치: 곱마다 reduce_q로 완전히 줄이고 누산기에 법 덧셈(한 번 빼기)으로 더한다. 누산값이 쌍마다 정답과 같다.
// 버린 대안: 곱을 넓은 누산기에 쌓고 끝에 한 번 줄이기(첫 판). 끝의 65비트 나머지가 가장 긴 길(21.9 ns)이었다.
//   축약을 단으로 떼어 놓으면 곱마다 줄여도 길이 늘지 않고, 누산기가 28비트로 줄고 끝의 나머지가 없어진다.
// 단 셋, 단마다 끊는 길: 곱셈(2.4 ns) | 축약(접기 4.0 ns / Barrett 3.4 ns) | 법 덧셈과 누산기 되먹임.
// 숫자는 조각 합성의 값이다(추정: Yosys, Nangate45, 배선 없음).
// 모듈 전체 합성: 가장 긴 길 3.69 ns, 면적 9847 um^2(첫 판은 23.2 ns, 14261 um^2. 같은 추정, tools/synth.py).
// 묶음의 첫 쌍과 마지막 쌍은 들어올 때 세고, 그 표시가 곱과 함께 단을 따라간다. valid가 매 클록 와도 밀리지 않는다.
module mul_add (
    input  logic        clk,
    input  logic        rst,      // 동기 리셋
    input  logic        sel,      // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례). 묶음의 첫 쌍에서 읽고 묶음 동안 지킨다
    input  logic        clear,    // 묶음을 처음부터: 이 클록의 쌍이 있으면 그것이 첫 쌍이 된다
    input  logic        valid,    // 이 클록에 a, b가 있다
    input  logic [27:0] a,        // 둘 다 법보다 작다고 믿는다 (칩 안에서 도는 값)
    input  logic [27:0] b,
    output logic [27:0] acc_q,    // 마지막으로 끝난 묶음의 합 mod q
    output logic        done_q    // acc_q가 이 클록에 새로 나왔다 (한 클록)
);
    // 시험대가 세 상수를 params.py의 Q1, Q2, DIM0과 대조한다.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;
    localparam int          DIM0 = 512;

    logic [8:0]  cnt_q, cnt_base;
    logic        sel_g_q, sel_in;
    logic [55:0] prod_q;
    logic        v1_q, v2_q, first1_q, first2_q, last1_q, last2_q, sel1_q, sel2_q;
    logic [27:0] t, run_q, base, q;
    logic [28:0] sum;

    // 들어오는 단: 묶음 안의 차례를 센다.
    assign cnt_base = clear ? 9'd0 : cnt_q;
    assign sel_in   = cnt_base == 9'd0 ? sel : sel_g_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt_q  <= '0;
            v1_q   <= 1'b0;
            v2_q   <= 1'b0;
            done_q <= 1'b0;
        end else begin
            cnt_q  <= valid ? cnt_base + 9'd1 : cnt_base;   // DIM0 = 2^9라 마지막 쌍 뒤에 0으로 돈다
            v1_q   <= valid;
            v2_q   <= v1_q;
            done_q <= v2_q && last2_q;
        end
        if (valid && cnt_base == 9'd0) sel_g_q <= sel;
        prod_q   <= a * b;
        first1_q <= cnt_base == 9'd0;
        last1_q  <= cnt_base == 9'(DIM0 - 1);
        sel1_q   <= sel_in;
        first2_q <= first1_q;
        last2_q  <= last1_q;
        sel2_q   <= sel1_q;
    end

    reduce_q red (.clk(clk), .sel(sel1_q), .x(prod_q), .y_q(t));

    // 누산하는 단: run_q + t < 2q라 한 번 빼면 된다.
    assign q    = sel2_q ? Q2 : Q1;
    assign base = first2_q ? 28'd0 : run_q;
    assign sum  = base + t;

    always_ff @(posedge clk) begin
        if (v2_q) run_q <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
        if (v2_q && last2_q) acc_q <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
    end
endmodule
