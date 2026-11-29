// 내적과 되돌리기: 한 출력 채널의 입력 원소 LANES개를 한 클록에 곱해 덧셈 나무로 모으고 누산기 하나에 쌓는다.
// 정답 model/precision.py의 linear16(s48 누산 뒤 출력별 u40 Q30 되돌리기, 배율이 없으면 s48 그대로)과 attention16의 점수 내적(질의 x 키).
// AW는 활성값과 가중치의 폭이다. 16이면 곱은 s16 x s16이라 같은 줄이 사상(가중치 s8을 부호 확장)과 주의 점수(키 s16)를 함께 맡는다.
// 8이면 s8 x s8 사상만 맡고(정답 projected의 좁힌 입력), 내적을 채널마다 받은 shift자리 왼쪽으로 밀어 s16 격자의 단위에 맞춘 뒤 편향을 더한다(input_shift:
// 고정 좁히기는 8, 토큰마다 밀기는 그 토큰의 0~9). AW 16에서는 0을 준다.
// 버린 안: s16 x s8 사상 줄을 따로 두기(곱셈기가 절반이나 주의 점수에 줄이 하나 더 든다).
// 합은 정수라 더하는 차례가 바뀌어도 같고, 정답은 편향을 더한 뒤 끝에서 한 번만 s48로 포화한다.
// 채널 하나는 묶음 n개(원소 16n개)를 n클록에 받고, start가 든 클록이 첫 묶음이다. 채널끼리는 쉬지 않고 이어 줄 수 있다.
// 편향과 배율은 그 채널의 마지막 묶음 다음 클록에 준다(계수 기억을 마지막 묶음에서 읽으면 한 클록 뒤에 나온다).
// acc_q(s48)는 마지막 묶음 뒤 3클록에 accv_q와 함께 서고, y_q(s16)는 6클록에 done_q와 함께 선다.
// 버린 꼴: 줄마다 출력 채널 하나를 맡아 저마다 누산하는 꼴(누산과 잡아 두는 레지스터가 에너지의 약 3/4, 추정, DC 계층별 전력).
// 알려진 한계: 같은 활성값 묶음을 출력 채널마다 다시 읽는다. 폭이 16의 배수가 아니면 호스트가 0으로 채운다(0의 곱은 합을 바꾸지 않는다). 폭은 2^16 원소 미만.
module linear #(
    parameter  int AW = 16,                 // 활성값·가중치 폭. 16(W8A16 정답)과 8(좁힌 입력의 정답)의 두 값
    localparam int LANES = 16               // 한 클록에 곱하는 원소 수
) (
    input  logic                  clk,
    input  logic                  rst,
    input  logic                  start,
    input  logic [11:0]           n,        // 이 채널의 묶음 수, 1 이상
    input  logic [LANES*AW-1:0]   x,        // 부호 있는 AW비트 활성값 LANES개
    input  logic [3:0]            shift,    // 내적을 미는 자리 수, start와 함께
    input  logic [LANES*AW-1:0]   w,        // 부호 있는 AW비트 가중치(AW 16의 사상은 s8을 부호 확장) 또는 키 LANES개, 같은 출력 채널
    input  logic signed [47:0]    bias,     // s48, 마지막 묶음 다음 클록에 준다
    input  logic        [39:0]    mult,     // u40 Q30, 마지막 묶음 다음 클록에 준다
    output logic signed [47:0]    acc_q,
    output logic                  accv_q,
    output logic signed [15:0]    y_q,
    output logic                  done_q
);
    localparam int TW = 2 * AW + 4;         // 곱 16개의 합, |합| <= 16 x 2^(2AW-2)
    localparam int DOT = 2 * AW + 15;       // 원소 2^16 미만이면 |내적| < 2^(2AW+14)
    localparam int ACC = 50;                // 민 내적 < 2^46(AW 16은 밀지 않고 AW 8은 9자리까지)에 s48 편향을 더해도 든다
    localparam logic signed [ACC-1:0] S48_MAX = ACC'(64'sd140737488355327);
    localparam logic signed [ACC-1:0] S48_MIN = ACC'(-64'sd140737488355328);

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
        assign prod[i] = TW'($signed(x[AW*i +: AW]) * $signed(w[AW*i +: AW]));
    end
    assign tree = ((prod[0] + prod[1]) + (prod[2] + prod[3])) + ((prod[4] + prod[5]) + (prod[6] + prod[7]))
                + (((prod[8] + prod[9]) + (prod[10] + prod[11])) + ((prod[12] + prod[13]) + (prod[14] + prod[15])));
    logic signed [TW-1:0] sum_q;
    logic [3:0] s0_q, sh1_q, sh2_q;          // 채널의 밀기: 받은 채널, 1단에 든 묶음의 채널, 누산이 끝난 채널
    logic signed [47:0] bias_q;
    logic        [39:0] mult_q, m3_q;
    logic               v1_q, first1_q, last1_q, fin2_q, v4_q, v5_q;
    always_ff @(posedge clk) begin
        sum_q    <= tree;
        first1_q <= start;
        if (start) s0_q <= shift;
        sh1_q    <= start ? shift : s0_q;
        if (v1_q & last1_q) sh2_q <= sh1_q;
        last1_q  <= last;
    end

    // 2단: 누산, 3단: 편향과 s48 포화, 4~6단: 되돌리기
    logic signed [DOT-1:0] sum2_q;
    logic signed [ACC-1:0] total;
    assign total = (ACC'(sum2_q) <<< sh2_q) + ACC'(bias_q);
    always_ff @(posedge clk) begin
        if (v1_q) sum2_q <= (first1_q ? DOT'(0) : sum2_q) + DOT'(sum_q);
        bias_q <= bias;                       // 채널 끝 다음 클록의 값만 쓰인다(그 클록에 누산이 끝나 있다)
        mult_q <= mult;
        if (fin2_q) begin                   // 채널 끝에만 바꾼다: 매 클록 바꾸면 되돌리기의 곱셈기가 쉬지 않고 토글했다(실제 값 활동률로 4.7 mW, 추정)
            acc_q <= total > S48_MAX ? 48'(S48_MAX) : total < S48_MIN ? 48'(S48_MIN) : 48'(total);
            m3_q  <= mult_q;
        end
    end
    always_ff @(posedge clk)
        if (rst) begin v1_q <= 0; fin2_q <= 0; accv_q <= 0; v4_q <= 0; v5_q <= 0; done_q <= 0; end
        else begin
            v1_q   <= take;
            fin2_q <= v1_q & last1_q;
            accv_q <= fin2_q;
            v4_q   <= accv_q;
            v5_q   <= v4_q;
            done_q <= v5_q;
        end

    requantize rq (.clk(clk), .acc(acc_q), .mult(m3_q), .y_q(y_q));
endmodule
