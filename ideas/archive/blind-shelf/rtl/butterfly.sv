// 앞 변환의 나비 하나: (u + v*w) mod q와 (u - v*w) mod q를 입력 세 클록 뒤에 낸다. 정답은 model/ntt.py의 butterfly.
// 단 셋, 단마다 끊는 길: 곱셈(2.4 ns) | 축약(reduce_q, 접기 4.0 ns / Barrett 3.4 ns) | 더하기·빼기와 한 번 빼기.
// 숫자는 조각 합성의 값이다(추정: Yosys, Nangate45, 배선 없음). 셋을 한 길에 두면 약 22 ns였다(같은 추정, `%`를 그대로 쓴 첫 판).
// 모듈 전체 합성: 가장 긴 길 3.47 ns, 면적 10286 um^2(`%` 첫 판은 22.0 ns, 12239 um^2. 같은 추정, tools/synth.py).
// 단을 더 나누지 않는다: 가장 긴 길이 곱셈 한 단(2.4 ns)과 같은 자릿수다.
// 클록마다 입력을 받는다. sel과 u는 곱과 함께 단을 따라간다.
module butterfly (
    input  logic        clk,
    input  logic        sel,      // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례)
    input  logic [27:0] u,        // 셋 다 법보다 작다고 믿는다 (변환 안에서 도는 값)
    input  logic [27:0] v,
    input  logic [27:0] w,
    output logic [27:0] plus_q,   // (u + v*w) mod q
    output logic [27:0] minus_q   // (u - v*w) mod q
);
    // 리셋은 두지 않는다: 고정 지연 데이터 경로라 리셋 뒤의 값이 뜻을 갖지 않는다.
    // 시험대가 두 법을 params.py와 대조한다(reduce_q의 시험대도 같은 값을 대조한다).
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [55:0] prod_q;
    logic [27:0] u1_q, u2_q, t;
    logic        sel1_q, sel2_q;
    logic [27:0] q;
    logic [28:0] sum, dif;

    always_ff @(posedge clk) begin
        prod_q <= v * w;
        u1_q   <= u;
        sel1_q <= sel;
        u2_q   <= u1_q;
        sel2_q <= sel1_q;
    end

    reduce_q red (.clk(clk), .sel(sel1_q), .x(prod_q), .y_q(t));

    assign q   = sel2_q ? Q2 : Q1;
    assign sum = u2_q + t;            // < 2q
    assign dif = u2_q + q - t;        // (0, 2q): 음수를 피하려고 q를 더한다
    always_ff @(posedge clk) begin
        plus_q  <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
        minus_q <= dif >= 29'(q) ? 28'(dif - 29'(q)) : dif[27:0];
    end
endmodule
