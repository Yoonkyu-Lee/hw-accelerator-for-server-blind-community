// 내적과 되돌리기: 한 출력 채널의 입력 원소 LANES개를 한 클록에 곱해 덧셈 나무로 모으고 누산기 하나에 쌓는다.
// 정답 model/integer.py의 linear (linear_acc 뒤 출력별 requantize). 합은 정수라 더하는 차례가 바뀌어도 같고, 정답은 편향을 더한 뒤 끝에서 한 번만 포화한다.
// 채널 하나는 묶음 n개(원소 16n개)를 n클록에 받고, start가 든 클록이 첫 묶음이다. 채널끼리는 쉬지 않고 이어 줄 수 있다.
// 편향과 배율은 그 채널의 마지막 묶음 다음 클록에 준다(계수 기억을 마지막 묶음에서 읽으면 한 클록 뒤에 나온다). done_q와 y_q는 마지막 묶음 뒤 5클록에 나온다.
// 버린 꼴: 줄마다 출력 채널 하나를 맡아 저마다 누산하는 꼴. 줄 하나의 에너지의 약 3/4이 곱 16비트, 누산 34비트, 잡아 두는 34비트 레지스터였다(추정, DC 계층별 전력).
// 알려진 한계: 같은 활성값 묶음을 출력 채널마다 다시 읽는다(폭 d의 사상 하나에 활성값 읽기가 출력 수만큼). 폭이 16의 배수가 아니면 호스트가 0으로 채운다(0의 곱은 합을 바꾸지 않는다). 폭은 2^16 원소 미만.
module linear #(
    parameter  int AW = 8,                  // 활성값 폭. 8(작은 모형의 정답)과 16(중간 모형, 정답 대조 전, 합성 숫자만)의 두 값
    localparam int LANES = 16               // 한 클록에 곱하는 원소 수
) (
    input  logic                  clk,
    input  logic                  rst,
    input  logic                  start,
    input  logic [11:0]           n,        // 이 채널의 묶음 수, 1 이상
    input  logic [LANES*AW-1:0]   x,        // 부호 있는 AW비트 활성값 LANES개
    input  logic [LANES*8-1:0]    w,        // s8 가중치 LANES개(같은 출력 채널)
    input  logic signed [31:0]    bias,     // 마지막 묶음 다음 클록에 준다
    input  logic        [30:0]    mult,     // u31 Q23, 마지막 묶음 다음 클록에 준다
    output logic signed [7:0]     y_q,
    output logic                  done_q
);
    localparam int PW = AW + 8;             // 곱의 폭
    localparam int TW = PW + 4;             // 곱 16개의 합(|합| <= 16 x 2^(PW-2))
    localparam int ACC = AW + 26;           // 원소 2^16 미만이면 |내적| < 2^(AW+22), 편향을 더해도 든다(AW 8이면 34)
    localparam logic signed [ACC-1:0] S32_MAX = ACC'(64'sd2147483647);
    localparam logic signed [ACC-1:0] S32_MIN = ACC'(-64'sd2147483648);

    // 받기
    logic [11:0] left_q;
    logic        take, last;
    assign take = start | (left_q != 0);
    assign last = start ? (n == 12'd1) : (left_q == 12'd1);
    always_ff @(posedge clk)
        if (rst) left_q <= 0;
        else if (start) left_q <= n - 12'd1;
        else if (left_q != 0) left_q <= left_q - 12'd1;

    // 1단: 곱 LANES개와 덧셈 나무
    logic signed [TW-1:0] prod [LANES];
    logic signed [TW-1:0] tree;
    for (genvar i = 0; i < LANES; i++) begin : g_mul
        assign prod[i] = TW'($signed(x[AW*i +: AW]) * $signed(w[8*i +: 8]));
    end
    assign tree = ((prod[0] + prod[1]) + (prod[2] + prod[3])) + ((prod[4] + prod[5]) + (prod[6] + prod[7]))
                + (((prod[8] + prod[9]) + (prod[10] + prod[11])) + ((prod[12] + prod[13]) + (prod[14] + prod[15])));
    logic signed [TW-1:0] sum_q;
    logic signed [31:0] bias_q;
    logic        [30:0] mult_q, m3_q;
    logic               v1_q, first1_q, last1_q, fin2_q, v3_q, v4_q;
    always_ff @(posedge clk) begin
        sum_q    <= tree;
        first1_q <= start;
        last1_q  <= last;
    end

    // 2단: 누산, 3단: 편향과 s32 포화, 4·5단: 되돌리기
    logic signed [ACC-1:0] acc_q, total;
    logic signed [31:0]    s_q;
    assign total = acc_q + ACC'(bias_q);
    always_ff @(posedge clk) begin
        if (v1_q) acc_q <= (first1_q ? ACC'(0) : acc_q) + ACC'(sum_q);
        bias_q <= bias;                       // 채널 끝 다음 클록의 값만 쓰인다(그 클록에 누산이 끝나 있다)
        mult_q <= mult;
        if (fin2_q) begin                   // 채널 끝에만 바꾼다: 매 클록 바꾸면 되돌리기의 곱셈기가 쉬지 않고 토글했다(실제 값 활동률로 4.7 mW, 추정)
            s_q  <= total > S32_MAX ? 32'(S32_MAX) : total < S32_MIN ? 32'(S32_MIN) : 32'(total);
            m3_q <= mult_q;
        end
    end
    always_ff @(posedge clk)
        if (rst) begin v1_q <= 0; fin2_q <= 0; v3_q <= 0; v4_q <= 0; done_q <= 0; end
        else begin
            v1_q   <= take;
            fin2_q <= v1_q & last1_q;
            v3_q   <= fin2_q;
            v4_q   <= v3_q;
            done_q <= v4_q;
        end

    requantize rq (.clk(clk), .acc(s_q), .mult(m3_q), .y_q(y_q));
endmodule
