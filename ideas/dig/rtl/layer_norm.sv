// 층 정규화: s16 행 하나 → s8(wide면 s16). 정답 model/integer.py의 layer_norm.
// 차례: start가 든 클록부터 n클록 동안 행을 받아 합과 제곱합을 쌓는다. 분산 분자 = n·제곱합 − 합² + eps, 제곱근 = isqrt(분자 << 14)(32클록),
// 역수 = 2^42을 제곱근으로 반올림 나눈 것(round_div 43/32, 44클록). 그동안 ready_q가 내려가 있고, 오르면 호스트가 다시 start와 함께
// 같은 행과 원소마다의 감마·베타를 n클록 동안 준다. 원소마다 ((n·v − 합)·역수를 20자리 밀고)·감마 + 베타<<15를 33자리 밀어 포화한다.
// 출력은 둘째 흘림의 원소마다 5클록 뒤에 yv_q와 함께 나오고 마지막 원소와 함께 done_q. 행은 칩 안에 쌓지 않고 호스트가 두 번 흘린다(행 기억을 두지 않으려는 것).
// 버린 안: 원소마다 나눗셈(정답이 줄마다 역수 한 번으로 바뀌었다), 한 클록에 원소 여럿(앞의 사상이 출력 하나에 폭/16클록이라 원소 하나로 충분하다).
module layer_norm (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // 행의 폭, 1..768, 첫 start와 함께
    input  logic        [30:0] eps,         // 분산 분자 보정, 1 이상, 첫 start와 함께
    input  logic               wide,        // 1이면 s16, 0이면 s8로 포화, 둘째 start와 함께
    input  logic signed [15:0] x,
    input  logic signed [31:0] gamma,       // s32 Q18, 둘째 흘림
    input  logic signed [31:0] beta,        // s32 Q18, 둘째 흘림
    output logic               ready_q,     // 역수가 섰다. 둘째 흘림을 받는다
    output logic signed [15:0] y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int ROOT = 7, VALUE = 15, AFFINE = 18, RECIP = 42;   // NORM_*_FRAC
    localparam int SHIFT1 = RECIP - ROOT - VALUE;                    // 20
    localparam int SHIFT2 = AFFINE + VALUE;                          // 33

    typedef enum logic [2:0] {IDLE, SUM, VAR1, VAR2, ROOTING, DIVIDING, WAIT, NORM} phase_t;
    phase_t      phase_q;
    logic [9:0]  n_q, left_q;
    logic [30:0] eps_q;
    logic        wide_q;
    logic signed [25:0] total_q;            // 768 x 2^15 < 2^25
    logic [40:0] sumsq_q;                   // 768 x 2^30 < 2^40
    logic [50:0] m1_q;                      // n x 제곱합 < 2^50
    logic [51:0] m2_q;                      // 합^2 < 2^50
    logic [63:0] rad_q;                     // (분자 << 14) < 2^64
    logic        in_sum;
    assign in_sum = (phase_q == IDLE && start) || phase_q == SUM;

    logic [31:0] root;
    logic [43:0] q;
    logic        sqrt_go_q, sqrt_done, div_go_q, div_done;
    logic [35:0] inv_q;                     // 2^42 / 128 이하
    isqrt sq (.clk(clk), .rst(rst), .start(sqrt_go_q), .x(rad_q), .root(root), .done_q(sqrt_done));
    round_div #(.NW(43), .DW(32)) recip (.clk(clk), .rst(rst), .start(div_go_q), .num(43'd1 << RECIP), .den(root),
                                         .q_q(q), .done_q(div_done));

    always_ff @(posedge clk) begin
        if (phase_q == IDLE && start) begin eps_q <= eps; n_q <= n; end
        if (in_sum) begin
            total_q <= (phase_q == IDLE ? 26'sd0 : total_q) + 26'(x);
            sumsq_q <= (phase_q == IDLE ? 41'd0 : sumsq_q) + 41'(x * x);
        end
        m1_q  <= 51'(n_q * sumsq_q);
        m2_q  <= 52'(total_q * total_q);
        rad_q <= 64'(52'(m1_q) - m2_q + 52'(eps_q)) << (2 * ROOT);
        if (div_done) inv_q <= q[35:0];
        if (phase_q == WAIT && start) wide_q <= wide;
    end

    // 둘째 흘림: 1단 n·v − 합, 2단 ×역수, 3단 20자리 반올림 밀기, 4단 ×감마 + 베타<<15, 5단 33자리 반올림 밀기와 포화
    logic        norm_in;
    assign norm_in = (phase_q == WAIT && start) || phase_q == NORM;
    logic signed [27:0] d1_q;
    logic signed [31:0] g1_q, g2_q, g3_q, b1_q, b2_q, b3_q;
    logic signed [64:0] p2_q;
    logic signed [25:0] s3_q;               // |정규화한 값| < 2^15 x sqrt(767) < 2^20
    logic signed [58:0] t4_q;
    logic [3:0]  v_q, last_q;              // 1~4단에 든 원소와 마지막 원소의 표시
    logic [64:0] pmag;
    logic [63:0] smag;
    logic [58:0] tmag;
    logic [25:0] tround;
    logic signed [25:0] sround;
    assign pmag   = p2_q[64] ? 65'(-p2_q) : p2_q;
    assign smag   = 64'((pmag + (65'd1 << (SHIFT1 - 1))) >> SHIFT1);
    assign sround = p2_q[64] ? 26'(64'd0 - smag) : 26'(smag);
    assign tmag   = t4_q[58] ? 59'(-t4_q) : t4_q;
    assign tround = 26'((tmag + (59'd1 << (SHIFT2 - 1))) >> SHIFT2);
    always_ff @(posedge clk) begin
        d1_q <= 28'($signed({1'b0, n_q}) * x) - 28'(total_q);
        g1_q <= gamma; b1_q <= beta;
        p2_q <= 65'(d1_q) * $signed({1'b0, inv_q});
        g2_q <= g1_q; b2_q <= b1_q;
        s3_q <= sround;
        g3_q <= g2_q; b3_q <= b2_q;
        t4_q <= 59'(s3_q) * 59'(g3_q) + (59'(b3_q) <<< VALUE);
        if (!t4_q[58]) y_q <= wide_q ? (tround > 26'd32767 ? 16'sd32767 : 16'(tround))
                                     : (tround > 26'd127 ? 16'sd127 : 16'(tround));
        else           y_q <= wide_q ? (tround > 26'd32768 ? -16'sd32768 : 16'(-tround))
                                     : (tround > 26'd128 ? -16'sd128 : 16'(-tround));
    end

    always_ff @(posedge clk)
        if (rst) begin
            phase_q <= IDLE; left_q <= 0; sqrt_go_q <= 0; div_go_q <= 0; ready_q <= 0;
            v_q <= 0; last_q <= 0; yv_q <= 0; done_q <= 0;
        end else begin
            sqrt_go_q <= phase_q == VAR2;
            div_go_q  <= sqrt_done;
            v_q       <= {v_q[2:0], norm_in};
            last_q    <= {last_q[2:0], (phase_q == NORM && left_q == 0) || (phase_q == WAIT && start && n_q == 10'd1)};
            yv_q      <= v_q[3];
            done_q    <= last_q[3];
            case (phase_q)
                IDLE:     if (start) begin
                              if (n == 10'd1) phase_q <= VAR1;
                              else begin phase_q <= SUM; left_q <= n - 10'd2; end
                          end
                SUM:      if (left_q == 0) phase_q <= VAR1; else left_q <= left_q - 10'd1;
                VAR1:     phase_q <= VAR2;
                VAR2:     phase_q <= ROOTING;
                ROOTING:  if (sqrt_done) phase_q <= DIVIDING;
                DIVIDING: if (div_done) begin phase_q <= WAIT; ready_q <= 1'b1; end
                WAIT:     if (start) begin
                              ready_q <= 1'b0;
                              if (n_q == 10'd1) phase_q <= IDLE;
                              else begin phase_q <= NORM; left_q <= n_q - 10'd2; end
                          end
                NORM:     if (left_q == 0) phase_q <= IDLE; else left_q <= left_q - 10'd1;
                default:  phase_q <= IDLE;
            endcase
        end
endmodule
