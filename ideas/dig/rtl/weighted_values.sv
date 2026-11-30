// 주의의 한 줄(헤드 하나): 점수에서 u16 Q12 점수 거리와 u16 지수 가중치, 그 합을 내고, 값을 가중해 더한 뒤 줄마다 역수 한 번으로 되돌린다.
// 정답 model/precision.py의 attention16(질의 한 행, 헤드 하나의 뒷부분. 점수 = 질의 x 키의 s48 내적은 linear가 낸다).
// 차례: start가 든 클록부터 n클록 동안 점수(최댓값을 찾는다), 바로 이어 n클록 동안 같은 점수를 다시 주고, 키마다의 값 행 D개는 그 점수보다 5클록 늦게 준다.
// 그다음 역수 = 2^46을 가중치 합으로 반올림 나눈 것(round_div 47/25, 48클록), 이어 D클록 동안 출력 원소를 하나씩 낸다(yv_q). 마지막 원소와 함께 done_q.
// 점수와 값 행은 칩 안에 쌓지 않고 호스트가 두 번 흘린다(점수 기억을 두지 않으려는 것). 가중치를 만드는 다섯 단 동안 값 행을 잡아 두지 않으려고 값 행이 늦게 온다.
// 가린 키는 호스트가 흘리지 않는다: 채움 토큰은 앞의 토큰들에 닿지 않으므로 칩은 유효한 토큰만 돈다. 국소 주의의 창도 호스트가 고른다.
// 지수 표의 첫 칸이 65535(가장 큰 점수의 가중치)라 합은 65535 이상이고 역수는 31비트에 든다. 표는 호스트가 칸마다 써 넣는다(interp).
// 버린 안: 출력 원소마다 나눗셈(정답이 줄마다 역수 한 번), 출력 D개를 한 클록에(73비트 곱셈기 D개).
module weighted_values #(
    localparam int D = 64                   // 헤드 하나의 폭
) (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // 키 수, 1..512
    input  logic        [24:0] gain,        // 헤드의 점수 배율(logit_gain), start와 함께
    input  logic signed [47:0] score,       // s48 점수(질의 x 키)
    input  logic [D*16-1:0]    v,           // 둘째 흘림에서 그 키의 점수보다 5클록 늦게, s16 값 D개
    input  logic               we,          // 지수 표 쓰기
    input  logic [12:0]        waddr,
    input  logic signed [16:0] wdata,
    output logic signed [15:0] y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int LOGIT = 32;              // WIDE_LOGIT_FRAC
    localparam int RECIP = 46;              // WIDE_MIX_RECIP_FRAC

    typedef enum logic [2:0] {IDLE, MAX, MIX, DIV, OUT} phase_t;
    phase_t      phase_q;
    logic [9:0]  n_q, left_q;               // left_q: 이 흘림에서 지금 원소 뒤에 남은 수
    logic [24:0] gain_q;
    logic signed [47:0] max_q;

    // 둘째 흘림 1단: 최댓값과의 차, 2단: 배율 곱, 3단: 32자리 반올림 밀기와 65535에서 자르기, 4·5단: 지수 표 보간, 6단: 합과 가중합
    logic [48:0] d1_q;
    logic [73:0] p2_q;                      // 차 < 2^49, 배율 < 2^25
    logic [42:0] dist_d;                   // (p + 2^31) >> 32 < 2^43
    logic [15:0] dist_q;
    logic signed [16:0] w;
    assign dist_d = 43'((p2_q + (74'd1 << (LOGIT - 1))) >> LOGIT);
    interp #(.N(4097), .BITS(4)) expo (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .x(dist_q), .y_q(w));

    logic [5:0]     mixv_q, first_q, last_q;   // 1~6단에 든 원소, 줄의 첫 원소와 마지막 원소의 표시
    logic [24:0]    sum_q;                  // 512 x 65535 < 2^25
    logic signed [41:0] acc_q [D];          // 512 x 65535 x 2^15 = 2^40
    always_ff @(posedge clk) begin
        if (start && phase_q == IDLE) gain_q <= gain;
        if ((phase_q == IDLE && start) || (phase_q == MAX && score > max_q)) max_q <= score;
        d1_q   <= 49'(50'(max_q) - 50'(score));
        p2_q   <= d1_q * gain_q;
        dist_q <= dist_d > 43'd65535 ? 16'd65535 : 16'(dist_d);
        if (mixv_q[4]) begin
            sum_q <= (first_q[4] ? 25'd0 : sum_q) + 25'(w);
            for (int d = 0; d < D; d++)
                acc_q[d] <= (first_q[4] ? 42'sd0 : acc_q[d]) + 42'(w * $signed(v[16*d +: 16]));
        end
    end

    // 역수와 출력
    logic [47:0] q;
    logic        div_done, divgo_q;
    round_div #(.NW(47), .DW(25)) recip (.clk(clk), .rst(rst), .start(divgo_q), .num(47'd1 << RECIP),
                                         .den(sum_q), .q_q(q), .done_q(div_done));
    logic [30:0] inv_q;
    logic [5:0]  col_q;
    logic        out1_q, out2_q, last_out1_q, last_out2_q;
    logic signed [41:0] a_q;                // 고른 누산(64개 다중화와 곱을 다른 단에 두려는 것)
    logic signed [72:0] p_q;
    logic [72:0] mag;
    logic [26:0] rounded;                   // |p| / 2^46 < 2^27
    assign mag     = p_q[72] ? 73'(-p_q) : p_q;
    assign rounded = 27'((mag + (73'd1 << (RECIP - 1))) >> RECIP);
    always_ff @(posedge clk) begin
        if (div_done) inv_q <= q[30:0];
        a_q <= acc_q[col_q];
        p_q <= a_q * $signed({1'b0, inv_q});
        y_q <= !p_q[72] ? (rounded > 27'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 27'd32768 ? -16'sd32768 : 16'(-rounded));
    end

    always_ff @(posedge clk)
        if (rst) begin
            phase_q <= IDLE; left_q <= 0; n_q <= 0; mixv_q <= 0; first_q <= 0; last_q <= 0; col_q <= 0; divgo_q <= 0;
            out1_q <= 0; out2_q <= 0; last_out1_q <= 0; last_out2_q <= 0; yv_q <= 0; done_q <= 0;
        end else begin
            mixv_q  <= {mixv_q[4:0], phase_q == MIX};
            first_q <= {first_q[4:0], phase_q == MIX && left_q == n_q - 10'd1};
            last_q  <= {last_q[4:0], phase_q == MIX && left_q == 0};
            divgo_q <= mixv_q[4] & last_q[4];   // 마지막 가중치가 합에 들어간 다음 클록
            out1_q <= phase_q == OUT;
            last_out1_q <= phase_q == OUT && col_q == 6'(D - 1);
            out2_q <= out1_q;
            last_out2_q <= last_out1_q;
            yv_q   <= out2_q;
            done_q <= last_out2_q;
            case (phase_q)
                IDLE: if (start) begin
                          n_q <= n;
                          if (n == 10'd1) begin phase_q <= MIX; left_q <= 0; end
                          else begin phase_q <= MAX; left_q <= n - 10'd2; end
                      end
                MAX:  if (left_q == 0) begin phase_q <= MIX; left_q <= n_q - 10'd1; end
                      else left_q <= left_q - 10'd1;
                MIX:  if (left_q == 0) phase_q <= DIV; else left_q <= left_q - 10'd1;
                DIV:  if (div_done) begin phase_q <= OUT; col_q <= 0; end
                OUT:  if (col_q == 6'(D - 1)) phase_q <= IDLE; else col_q <= col_q + 6'd1;
                default: phase_q <= IDLE;
            endcase
        end
endmodule
