// 앞 변환의 나비 하나: (u + v*w) mod q와 (u - v*w) mod q를 입력 다음 클록에 낸다. 정답은 model/ntt.py의 butterfly.
// 한계: 곱셈과 나머지를 *와 %로 그대로 써서 합성하면 느리고 클 수 있다. 더 싼 나머지 회로는 합성 결과를 본 뒤에 고른다.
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
    // 폭 28비트는 두 법이 2^28보다 작아서다. 시험대가 두 상수를 params.py의 값과 대조한다.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [27:0] q;
    logic [55:0] prod;
    logic [27:0] t;
    logic [28:0] sum;   // u + t < 2q라 한 비트 더 든다
    logic [28:0] dif;   // u + q - t: 음수를 피하려고 q를 더한다
    logic [27:0] plus_d, minus_d;

    assign q       = sel ? Q2 : Q1;
    assign prod    = v * w;
    assign t       = prod % q;
    assign sum     = u + t;
    assign dif     = u + q - t;
    assign plus_d  = sum % q;
    assign minus_d = dif % q;

    always_ff @(posedge clk) begin
        plus_q  <= plus_d;
        minus_q <= minus_d;
    end
endmodule
