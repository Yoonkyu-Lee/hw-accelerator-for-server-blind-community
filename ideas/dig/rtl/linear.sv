// 내적과 되돌리기: 출력 채널 LANES개를 나란히 계산한다. 정답 model/integer.py의 linear (linear_acc 뒤 출력별 requantize).
// 클록마다 활성값 하나(x)와 채널마다의 가중치 하나(w)가 들어와 줄마다 곱해 쌓는다. start가 든 클록이 첫 원소이고 n클록 동안 받는다.
// 다 쌓이면 누산을 잡아 두고, 편향 더하기와 s32 포화와 되돌리기는 하나뿐인 길로 한 채널씩 흘린다(LANES클록).
// 되돌리기를 줄마다 두는 안은 버렸다: 32x31 곱셈기가 LANES개 들고, n >= LANES이면 하나로도 다음 내적과 겹쳐 시간이 같다.
// 그래서 n >= LANES이면 start를 연이어 줄 수 있고, n < LANES이면 done을 본 뒤에 준다.
// 편향과 배율은 흘리는 채널(ch)마다 같은 클록에 호스트의 계수 기억에서 읽어 준다(앞 내적의 계수다).
module linear #(
    localparam int LANES = 16              // 나란한 곱하고 더하는 줄 수
) (
    input  logic                  clk,
    input  logic                  rst,
    input  logic                  start,
    input  logic [15:0]           n,        // 내적의 폭, 1 이상
    input  logic signed [7:0]     x,
    input  logic [LANES*8-1:0]    w,        // 채널 j의 가중치는 w[8j+7:8j]
    output logic [3:0]            ch,       // 지금 계수가 필요한 채널
    input  logic signed [31:0]    bias_c,   // 채널 ch의 s32 편향
    input  logic        [30:0]    mult_c,   // 채널 ch의 u31 Q23 배율
    output logic [LANES*8-1:0]    y_q,      // s8
    output logic                  done_q
);
    localparam int ACC = 34;                // n < 2^16이면 |내적| < 2^30, 편향을 더해도 34비트에 든다
    localparam logic signed [ACC-1:0] S32_MAX = 34'sd2147483647;
    localparam logic signed [ACC-1:0] S32_MIN = -34'sd2147483648;

    // 받기
    logic [15:0] left_q;                    // 이번 클록 뒤에 남은 원소 수
    logic        take, last;
    assign take = start | (left_q != 0);
    assign last = start ? (n == 16'd1) : (left_q == 16'd1);
    always_ff @(posedge clk)
        if (rst) left_q <= 0;
        else if (start) left_q <= n - 16'd1;
        else if (left_q != 0) left_q <= left_q - 16'd1;

    // 곱(1단)과 누산(2단)
    logic signed [15:0]    prod_q [LANES];
    logic signed [ACC-1:0] acc_q  [LANES];
    logic                  v1_q, first1_q, last1_q, fin2_q;
    always_ff @(posedge clk) begin
        for (int j = 0; j < LANES; j++) begin
            prod_q[j] <= x * $signed(w[8*j +: 8]);
            if (v1_q) acc_q[j] <= (first1_q ? ACC'(0) : acc_q[j]) + ACC'(prod_q[j]);
        end
        first1_q <= start;
        last1_q  <= last;
    end
    always_ff @(posedge clk)
        if (rst) begin v1_q <= 0; fin2_q <= 0; end
        else begin v1_q <= take; fin2_q <= v1_q & last1_q; end

    // 잡아 두기와 한 채널씩 흘리기: 편향, s32 포화(3단), 되돌리기(4, 5단)
    logic signed [ACC-1:0] hold_q [LANES];
    logic [4:0]            drain_q;         // 0..LANES-1이면 흘리는 중, LANES면 쉼
    logic [3:0]            idx;
    logic signed [ACC-1:0] sum;
    logic signed [31:0]    s_q;
    logic        [30:0]    m3_q;
    logic                  v3_q, v4_q, v5_q;
    logic [3:0]            i3_q, i4_q, i5_q;
    logic signed [7:0]     r_q;
    assign idx = drain_q[3:0];
    assign ch  = idx;
    assign sum = hold_q[idx] + ACC'(bias_c);
    always_ff @(posedge clk) begin
        if (fin2_q) for (int j = 0; j < LANES; j++) hold_q[j] <= acc_q[j];
        s_q  <= sum > S32_MAX ? 32'(S32_MAX) : sum < S32_MIN ? 32'(S32_MIN) : 32'(sum);
        m3_q <= mult_c;
        i3_q <= idx; i4_q <= i3_q; i5_q <= i4_q;
        if (v5_q) y_q[8*i5_q +: 8] <= r_q;
    end
    always_ff @(posedge clk)
        if (rst) begin drain_q <= 5'(LANES); v3_q <= 0; v4_q <= 0; v5_q <= 0; done_q <= 0; end
        else begin
            drain_q <= fin2_q ? 5'd0 : drain_q == 5'(LANES) ? drain_q : drain_q + 5'd1;
            v3_q    <= drain_q != 5'(LANES);
            v4_q    <= v3_q;
            v5_q    <= v4_q;
            done_q  <= v5_q && i5_q == 4'(LANES - 1);
        end

    requantize rq (.clk(clk), .acc(s_q), .mult(m3_q), .y_q(r_q));
endmodule
