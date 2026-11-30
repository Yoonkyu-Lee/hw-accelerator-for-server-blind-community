// 표 찾기와 선형 보간: u16 주소 x의 위 자리로 이웃 두 칸을 읽고 아래 BITS자리로 그 사이를 잇는다. 정답 model/precision.py의 interpolated.
// 두 실체가 있다: 주의의 지수(4097칸, 간격 16 = WIDE_EXP_STEP, u16 값)와 GeGLU·머리의 GELU(1025칸, 간격 64 = WIDE_GELU_STEP, s16 값, 주소는 s16 입력 + 32768).
// 값은 둘을 함께 담는 s17로 둔다. 표는 층마다 다르므로(GELU는 배율을 담는다) 호스트가 칸마다 써 넣는다. 클록마다 하나를 찾고 두 클록 뒤에 낸다.
// 버린 안: 클록마다 여럿을 찾기. 앞의 사상이 출력 하나에 폭/16클록이라 하나로 충분하다.
module interp #(
    parameter int N = 4097,                 // 칸 수 = 2^16 / 간격 + 1
    parameter int BITS = 4                  // log2(간격)
) (
    input  logic                         clk,
    input  logic                         we,
    input  logic [$clog2(N)-1:0]         waddr,
    input  logic signed [16:0]           wdata,
    input  logic [15:0]                  x,
    output logic signed [16:0]           y_q
);
    localparam int AW = 16 - BITS;          // 칸 번호의 폭(마지막 칸은 그 이웃으로만 읽힌다)
    logic signed [16:0] table_q [N];
    logic signed [16:0] a_q, b_q;
    logic [BITS-1:0]    f_q;
    logic [AW-1:0]      i;
    assign i = x[15:BITS];

    // 2단: a + (b - a) x f / 2^BITS, 절반은 0에서 멀어지게
    logic signed [17+BITS:0] prod;          // |b - a| < 2^17, f < 2^BITS
    logic        [17+BITS:0] mag;
    logic        [17:0]      drop;
    assign prod = (18'(b_q) - 18'(a_q)) * $signed({1'b0, f_q});
    assign mag  = prod[17+BITS] ? (18+BITS)'(-prod) : prod;
    assign drop = 18'((mag + ((18+BITS)'(1) << (BITS - 1))) >> BITS);

    always_ff @(posedge clk) begin
        if (we) table_q[waddr] <= wdata;
        a_q <= table_q[i];
        b_q <= table_q[{1'b0, i} + 1'b1];
        f_q <= x[BITS-1:0];
        y_q <= 17'(prod[17+BITS] ? 18'(a_q) - drop : 18'(a_q) + drop);
    end
endmodule
