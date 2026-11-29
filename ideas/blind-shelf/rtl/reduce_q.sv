// 곱 하나(x < q^2)를 법 q로 완전히 줄인다. 나비와 곱하고 더하는 줄이 함께 쓴다.
// 정답 함수가 model/에 없다(model/은 %를 쓴다). 그래서 reduce_q_vec.py가 x % q를 바로 계산해 시험대가 대조한다.
// Q1 = 2^28 - 2^16 + 1: 2^28 ≡ 2^16 - 1이라 위 비트를 (H << 16) - H로 세 번 접고 한 번 뺀다(접은 값 < 2 Q1).
// Q2 = 119 * 2^21 + 1: 접기에 맞지 않아 Barrett(HAC 14.42, b = 2, k = 28)로 몫을 어림하고 두 번까지 뺀다(x < 2^56일 때 r < 3 Q2).
// 두 축약을 함께 두고 sel로 고른다. 법이 줄마다 고정되면(결정 36) 합성에서 쓰지 않는 쪽이 지워진다.
// 단: 출력 레지스터 하나. 앞에 곱셈의 레지스터가 있다고 보고, 축약 하나가 한 클록이다(접기 4.0 ns, Barrett 3.4 ns, 추정: Yosys, Nangate45, 배선 없음).
module reduce_q (
    input  logic        clk,
    input  logic        sel,      // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례)
    input  logic [55:0] x,        // x < q^2 이라고 믿는다 (법보다 작은 두 값의 곱)
    output logic [27:0] y_q       // x mod q
);
    // 시험대가 Q1, Q2를 params.py와 대조하고, MU는 vec이 params.Q2로 계산한 값과 대조한다.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;
    localparam logic [28:0] MU = 29'd288737296;   // floor(2^56 / Q2)

    // Q1: 접을 때마다 폭이 45, 34, 29비트로 준다(28 + 16 + 1, 28 + 5 + 1, 28 + 1. 어림).
    logic [44:0] f1;
    logic [33:0] f2;
    logic [28:0] f3;
    logic [27:0] y1;
    assign f1 = 45'(x[27:0]) + (45'(x[55:28]) << 16) - 45'(x[55:28]);
    assign f2 = 34'(f1[27:0]) + (34'(f1[44:28]) << 16) - 34'(f1[44:28]);
    assign f3 = 29'(f2[27:0]) + (29'(f2[33:28]) << 16) - 29'(f2[33:28]);
    assign y1 = f3 >= 29'(Q1) ? 28'(f3 - 29'(Q1)) : f3[27:0];

    // Q2: 몫 어림 q3 = ((x >> 27) * MU) >> 29. 나머지 r < 3 Q2 < 2^30이라 아래 30비트만 계산한다.
    logic [57:0] p;
    logic [29:0] r, r1;
    logic [27:0] y2;
    assign p  = 58'(x[55:27]) * 58'(MU);
    assign r  = 30'(x) - 30'(p[57:29] * 29'(Q2));
    assign r1 = r >= 30'(Q2) ? r - 30'(Q2) : r;
    assign y2 = r1 >= 30'(Q2) ? 28'(r1 - 30'(Q2)) : r1[27:0];

    always_ff @(posedge clk) y_q <= sel ? y2 : y1;
endmodule
