// 서재를 훑는 곱하고 더하는 줄 하나: (a, b) 쌍 DIM0개의 곱을 더해 법 q로 줄인 값을 낸다. 정답은 model/scan.py의 mul_add.
// 축약 위치: 곱을 줄이지 않고 65비트 누산기에 쌓고 DIM0개마다 한 번 줄인다. 쌍 하나의 일이 곱셈과 덧셈뿐이고 공개 구현과 같은 방식이다.
// 버린 대안: 더할 때마다 줄이기. 클록마다 곱셈 뒤에 나머지 회로가 이어 붙어 가장 긴 길이 된다.
// 단: 누산 한 단과 줄이기 한 단. 줄이기는 다 쌓인 누산기 레지스터를 읽으므로 곱셈과 한 길에 이어지지 않고,
// 그동안 누산기는 다음 묶음을 받는다(valid가 매 클록 와도 밀리지 않는다).
// 한계: *와 %를 그대로 썼다. 합성에서 무엇이 되는지는 아직 모른다(합성 미확인).
module mul_add (
    input  logic        clk,
    input  logic        rst,      // 동기 리셋
    input  logic        sel,      // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례). 묶음의 마지막 쌍에서 읽는다
    input  logic        clear,    // 묶음을 처음부터: 이 클록의 쌍이 있으면 그것이 첫 쌍이 된다
    input  logic        valid,    // 이 클록에 a, b가 있다
    input  logic [27:0] a,        // 둘 다 법보다 작다고 믿는다 (칩 안에서 도는 값)
    input  logic [27:0] b,
    output logic [27:0] acc_q,    // 마지막으로 끝난 묶음의 합 mod q
    output logic        done_q    // acc_q가 이 클록에 새로 나왔다 (한 클록)
);
    // 시험대가 세 상수를 params.py의 Q1, Q2, DIM0과 대조한다.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;
    localparam int          DIM0 = 512;

    logic [64:0] sum_q, sum_d, base;   // DIM0 * (2^28 - 1)^2 < 2^65
    logic [8:0]  cnt_q, cnt_d, cnt_base;
    logic        last_q, last_d, sel_q;
    logic [27:0] acc_d;

    assign cnt_base = clear ? 9'd0 : cnt_q;
    assign base     = cnt_base == 9'd0 ? 65'd0 : sum_q;  // 묶음의 첫 쌍은 0에서 시작한다
    assign sum_d    = valid ? base + 65'(a * b) : sum_q;
    assign cnt_d    = valid ? cnt_base + 9'd1 : cnt_base;  // DIM0 = 2^9라 마지막 쌍 뒤에 0으로 돈다
    assign last_d   = valid && cnt_base == 9'(DIM0 - 1);
    assign acc_d    = last_q ? 28'(sum_q % (sel_q ? Q2 : Q1)) : acc_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt_q  <= '0;
            last_q <= 1'b0;
            done_q <= 1'b0;
        end else begin
            cnt_q  <= cnt_d;
            last_q <= last_d;
            done_q <= last_q;
        end
        sum_q <= sum_d;
        if (last_d) sel_q <= sel;
        acc_q <= acc_d;
    end
endmodule
