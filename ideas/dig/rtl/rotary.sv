// 회전 위치(RoPE): 헤드의 앞 절반 원소 a와 뒤 절반 원소 b의 짝을 s16 Q14 sin/cos로 돌린다. 앞 절반은 a·cos − b·sin, 뒤 절반은 b·cos + a·sin.
// 정답 model/integer.py의 rotary(wide, W8A16의 model/precision.py가 부르는 꼴). 한 번 반올림해 s16으로 포화한다.
// 원소 하나씩: v는 이 원소, w는 짝 원소, neg는 앞 절반(뺀다). 클록마다 하나를 받고 두 클록 뒤에 낸다.
// 버린 안: 짝 둘을 한 클록에(곱셈기 넷). 앞의 사상이 출력 하나에 48클록이라 하나로 충분하다.
module rotary (
    input  logic               clk,
    input  logic signed [15:0] v,
    input  logic signed [15:0] w,
    input  logic signed [15:0] sine,        // s16 Q14
    input  logic signed [15:0] cosine,      // s16 Q14
    input  logic               neg,
    output logic signed [15:0] y_q
);
    localparam int FRAC = 14;               // ROPE_FRAC

    logic signed [32:0] t_q;                // |v·c| + |w·s| <= 2^31
    logic        [32:0] mag;
    logic        [18:0] rounded;            // (2^31 + 2^13) >> 14 < 2^18
    assign mag     = t_q[32] ? 33'(-t_q) : t_q;
    assign rounded = 19'((mag + (33'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        t_q <= neg ? 33'(v * cosine) - 33'(w * sine) : 33'(v * cosine) + 33'(w * sine);
        y_q <= !t_q[32] ? (rounded > 19'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 19'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
