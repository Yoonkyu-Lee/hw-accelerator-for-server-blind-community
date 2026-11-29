// 되돌리기: s32 누산 x u31 Q23 배율 -> 23자리 밀며 절반은 0에서 멀어지게 반올림 -> s8 포화. 정답 model/integer.py의 requantize.
// 두 단으로 흘린다(곱, 반올림과 포화). 클록마다 하나를 받고 두 클록 뒤에 낸다.
module requantize (
    input  logic               clk,
    input  logic signed [31:0] acc,
    input  logic        [30:0] mult,
    output logic signed [7:0]  y_q
);
    localparam int MULT_FRAC = 23;

    logic signed [62:0] prod_q;          // |acc x mult| < 2^62
    logic               neg;
    logic        [62:0] mag;
    logic        [39:0] rounded;         // (|p| + 2^22) >> 23 < 2^40
    logic signed [7:0]  y_d;

    always_ff @(posedge clk) prod_q <= acc * $signed({1'b0, mult});

    assign neg     = prod_q < 0;
    assign mag     = neg ? 63'(-prod_q) : prod_q;
    assign rounded = 40'((mag + (63'd1 << (MULT_FRAC - 1))) >> MULT_FRAC);
    assign y_d     = !neg ? (rounded > 40'd127 ? 8'sd127 : 8'(rounded))
                          : (rounded > 40'd128 ? -8'sd128 : 8'(-rounded));

    always_ff @(posedge clk) y_q <= y_d;
endmodule
