// 남김 더하기: s16 남김 a와 s16 가지 b를 저마다 u31 Q23 배율로 같은 단위에 맞춰 더하고 23자리 반올림해 s16으로 포화한다. 정답 model/precision.py의 wide_residual.
// 원소 하나씩: 클록마다 하나를 받고 두 클록 뒤에 낸다. 두 배율은 층 안에서 바꾸지 않는다.
module residual (
    input  logic               clk,
    input  logic signed [15:0] a,
    input  logic signed [15:0] b,
    input  logic        [30:0] ma,
    input  logic        [30:0] mb,
    output logic signed [15:0] y_q
);
    localparam int FRAC = 23;               // MULT_FRAC

    logic signed [47:0] t_q;                // 2 x 2^15 x 2^31 = 2^47
    logic        [47:0] mag;
    logic        [24:0] rounded;            // 2^47 / 2^23 = 2^24
    assign mag     = t_q[47] ? 48'(-t_q) : t_q;
    assign rounded = 25'((mag + (48'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        t_q <= 48'(a * $signed({1'b0, ma})) + 48'(b * $signed({1'b0, mb}));
        y_q <= !t_q[47] ? (rounded > 25'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 25'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
