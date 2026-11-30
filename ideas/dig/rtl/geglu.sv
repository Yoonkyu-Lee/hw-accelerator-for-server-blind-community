// GeGLU: 앞 절반 원소 a를 GELU 표(1025칸, 보간)로 바꾼 g와 뒤 절반 원소 b의 곱에 u32 Q30 배율을 걸어 s16으로 되돌린다.
// 정답 model/precision.py의 geglu16(좁히지 않는 꼴). 표 주소는 a + 32768(정답 gelu16), 표는 층마다 호스트가 써 넣는다.
// 원소 하나씩: 클록마다 짝 (a, b)를 받고 다섯 클록 뒤에 낸다(표 찾기 둘, g x b, x 배율, 반올림과 포화). 배율은 층 안에서 바꾸지 않는다.
// 버린 안: 세 곱을 한 단에(65비트 곱 사슬이 한 클록에 든다).
module geglu (
    input  logic               clk,
    input  logic               we,
    input  logic [10:0]        waddr,
    input  logic signed [16:0] wdata,
    input  logic signed [15:0] a,
    input  logic signed [15:0] b,
    input  logic        [31:0] mult,        // u32 Q30 문 배율(gate_mul)
    output logic signed [15:0] y_q
);
    localparam int FRAC = 30;               // WIDE_MULT_FRAC

    logic signed [16:0] g;
    interp #(.N(1025), .BITS(6)) gelu (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .x({~a[15], a[14:0]}), .y_q(g));

    logic signed [15:0] b1_q, b2_q;         // 표 찾기 두 단 동안 b를 맞춰 둔다
    logic signed [31:0] gb_q;               // |g| <= 2^15 (표 값이 s16), |b| <= 2^15
    logic signed [63:0] t_q;                // 2^30 x 2^32
    logic        [63:0] mag;
    logic        [35:0] rounded;            // 2^62 / 2^30 < 2^36
    assign mag     = t_q[63] ? 64'(-t_q) : t_q;
    assign rounded = 36'((mag + (64'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        b1_q <= b;
        b2_q <= b1_q;
        gb_q <= g * b2_q;
        t_q  <= gb_q * $signed({1'b0, mult});
        y_q  <= !t_q[63] ? (rounded > 36'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 36'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
