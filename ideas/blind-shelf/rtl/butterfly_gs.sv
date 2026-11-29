// 뒤 변환의 나비 하나(Gentleman-Sande): (u + v) mod q와 (u - v) * w mod q를 입력 세 클록 뒤에 낸다.
// 정답은 model/ntt.py의 butterfly_gs. 시험은 옆의 butterfly_gs_tb.sv이고, intt_stream의 시험대가 inverse 전체로 한 번 더 덮는다.
// 단 셋, 단마다 끊는 길: 더하기·빼기와 한 번 빼기 | 곱셈 | 축약(reduce_q). butterfly(앞 변환)와 지연이 같아 ntt_stage가 함께 쓴다.
module butterfly_gs (
    input  logic        clk,
    input  logic        sel,      // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례)
    input  logic [27:0] u,        // 셋 다 법보다 작다고 믿는다 (변환 안에서 도는 값)
    input  logic [27:0] v,
    input  logic [27:0] w,
    output logic [27:0] plus_q,   // (u + v) mod q
    output logic [27:0] minus_q   // (u - v) * w mod q
);
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [27:0] q, s1_q, d1_q, w1_q, s2_q;
    logic [28:0] sum, dif;
    logic [55:0] prod_q;
    logic        sel1_q, sel2_q;

    assign q   = sel ? Q2 : Q1;
    assign sum = u + v;               // < 2q
    assign dif = u + q - v;           // (0, 2q)
    always_ff @(posedge clk) begin
        s1_q   <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
        d1_q   <= dif >= 29'(q) ? 28'(dif - 29'(q)) : dif[27:0];
        w1_q   <= w;
        sel1_q <= sel;
        sel2_q <= sel1_q;
        prod_q <= d1_q * w1_q;
        s2_q   <= s1_q;
        plus_q <= s2_q;
    end

    reduce_q red (.clk(clk), .sel(sel2_q), .x(prod_q), .y_q(minus_q));
endmodule
