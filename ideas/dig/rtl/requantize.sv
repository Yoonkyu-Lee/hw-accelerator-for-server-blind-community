// 되돌리기: s48 누산 x u40 Q30 배율 -> 30자리 밀며 절반은 0에서 멀어지게 반올림 -> s16 포화. 정답 model/precision.py의 linear16(배율이 있을 때의 끝).
// 세 단으로 흘린다(누산과 배율을 저마다 반으로 갈라 낸 부분곱 넷, 부분곱의 합, 반올림과 포화). 클록마다 하나를 받고 세 클록 뒤에 낸다.
// 곱 하나를 한 단에 두면 가장 긴 길이 4.36 ns(이 모듈만은 slack -0.34), 배율만 둘로 가르면 slack -0.80이었다(DC gscl45nm, 커밋 ca27375와 c4c70eb, 추정).
module requantize (
    input  logic               clk,
    input  logic signed [47:0] acc,
    input  logic        [39:0] mult,
    output logic signed [15:0] y_q
);
    localparam int MULT_FRAC = 30;      // WIDE_MULT_FRAC

    logic signed [45:0] ll_q, lh_q;     // 누산의 아래 24비트(부호 없음) x 배율의 아래·위 20비트
    logic signed [45:0] hl_q, hh_q;     // 누산의 위 24비트(부호 있음) x 배율의 아래·위 20비트
    logic signed [87:0] prod_q;         // |acc x mult| < 2^87
    logic               neg;
    logic        [87:0] mag;
    logic        [57:0] rounded;        // (|p| + 2^29) >> 30 < 2^58
    logic signed [15:0] y_d;

    always_ff @(posedge clk) begin
        ll_q   <= $signed({1'b0, acc[23:0]}) * $signed({1'b0, mult[19:0]});
        lh_q   <= $signed({1'b0, acc[23:0]}) * $signed({1'b0, mult[39:20]});
        hl_q   <= $signed(acc[47:24]) * $signed({1'b0, mult[19:0]});
        hh_q   <= $signed(acc[47:24]) * $signed({1'b0, mult[39:20]});
        prod_q <= (88'(hh_q) <<< 44) + (88'(hl_q) <<< 24) + (88'(lh_q) <<< 20) + 88'(ll_q);
    end

    assign neg     = prod_q < 0;
    assign mag     = neg ? 88'(-prod_q) : prod_q;
    assign rounded = 58'((mag + (88'd1 << (MULT_FRAC - 1))) >> MULT_FRAC);
    assign y_d     = !neg ? (rounded > 58'd32767 ? 16'sd32767 : 16'(rounded))
                          : (rounded > 58'd32768 ? -16'sd32768 : 16'(-rounded));

    always_ff @(posedge clk) y_q <= y_d;
endmodule
