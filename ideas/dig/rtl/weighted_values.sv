// 주의의 한 줄: 점수에서 지수 가중치와 그 합을 내고(softmax), 값을 가중해 더한 뒤 줄마다 역수 한 번으로 되돌린다(weighted_values). 정답 model/integer.py의 softmax와 weighted_values.
// 차례: start가 든 클록부터 n클록 동안 점수와 유효 표시(최댓값을 찾는다), 바로 이어 n클록 동안 같은 점수와 유효 표시를 다시 주고, 키마다의 값 행 D개는 그 점수보다 2클록 늦게 준다(가중치를 두 단에 걸쳐 만드는 동안 값 행을 칩 안에 잡아 두지 않으려는 것).
// 그다음 역수 = (배율 << 24)을 가중치 합으로 반올림 나눈 것(round_div 55/17, 56클록), 이어 D클록 동안 출력 원소를 하나씩 낸다(yv_q). 마지막 원소와 함께 done_q.
// 가중치 합은 언제나 255 이상이라(가장 큰 점수의 가중치가 255) 역수는 47비트에 든다. 점수는 칩 안에 쌓지 않고 호스트가 두 번 흘린다(점수 기억을 두지 않으려는 것).
// 버린 안: 출력 원소마다 나눗셈(정답이 줄마다 역수 한 번으로 바뀌었다), 출력 D개를 한 클록에(73비트 곱셈기 D개).
module weighted_values #(
    localparam int D = 64                   // 헤드 하나의 폭(중간 모형). 작은 모형의 32는 위를 0으로 채운다.
) (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // 키 수, 1..512, 하나 이상 유효
    input  logic        [30:0] mult,        // u31 Q23 문맥 배율, start와 함께
    input  logic signed [31:0] logit,       // s32 Q8 점수
    input  logic               valid,
    input  logic [D*8-1:0]     v,           // 둘째 흘림에서 그 키의 점수보다 2클록 늦게, s8 값 D개
    output logic signed [7:0]  y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int RECIP = 24;              // ATTENTION_RECIP_FRAC
    localparam int SHIFT = 47;              // MULT_FRAC + ATTENTION_RECIP_FRAC
    // tables.py의 EXP_U8(1/16 간격) 113칸을 8비트씩 이어 붙였다. 칸 i는 EXP[8*i +: 8]이고 시험대가 대조한다.
    localparam logic [113*8-1:0] EXP = 904'h000000000000000000000000000101010101010101010101010101010101020202020202020202030303030304040404_0505050606060707080809090a0b0b0c0d0e0e0f10111214151618191b1d1e202325272a2c2f3235393d4045494e5358_5e646a71788088919ba5afbbc7d3e1f0ff;

    typedef enum logic [2:0] {IDLE, MAX, MIX, DIV, OUT} phase_t;
    phase_t      phase_q;
    logic [9:0]  n_q, left_q;               // left_q: 이 흘림에서 지금 원소 뒤에 남은 수
    logic        in_max, seen_now, seen_q;
    assign in_max   = (phase_q == IDLE && start) || phase_q == MAX;
    assign seen_now = phase_q == MAX && seen_q;
    logic [30:0] mult_q;
    logic signed [31:0] max_q;

    // 둘째 흘림 1단: 점수와 최댓값의 차, 2단: 지수 가중치(차를 표에서 선형 보간, 정답 lookup), 3단: 합과 가중합
    // 1단과 2단을 한 단에 두면 가장 긴 길이 7.0 ns였다(추정, Yosys Nangate45).
    logic signed [32:0] diff, d1_q;
    logic        ok1_q;
    logic [6:0]  idx;
    logic [3:0]  frac;
    logic [7:0]  a, b, w;
    logic [7:0]  drop;                      // (a-b)*frac/16을 절반 올림한 몫
    assign diff = 33'(max_q) - 33'(logit);
    assign idx  = d1_q[10:4];
    assign frac = d1_q[3:0];
    assign a    = EXP[8*idx +: 8];
    assign b    = EXP[8*(idx + 7'd1) +: 8];
    assign drop = 8'(((12'(a) - 12'(b)) * 12'(frac) + 12'd8) >> 4);
    assign w    = !ok1_q || d1_q >= 33'sd1792 ? 8'd0 : a - drop;   // 1792 = (표 길이 - 1) x 16, 그 뒤는 0

    logic [7:0]     w_q;
    logic           mix1_q, first1_q, last1_q, mix2_q, first2_q, last2_q;
    logic [16:0]    sum_q;                  // 512 x 255 < 2^17
    logic signed [25:0] acc_q [D];          // 512 x 255 x 128 < 2^25
    always_ff @(posedge clk) begin
        if (start) mult_q <= mult;
        if (in_max && valid && (!seen_now || logit > max_q)) max_q <= logit;
        d1_q     <= diff;
        ok1_q    <= valid;
        w_q      <= w;
        first1_q <= phase_q == MIX && left_q == n_q - 10'd1;
        last1_q  <= phase_q == MIX && left_q == 0;
        first2_q <= first1_q;
        last2_q  <= last1_q;
        if (mix2_q) begin
            sum_q <= (first2_q ? 17'd0 : sum_q) + 17'(w_q);
            for (int d = 0; d < D; d++)
                acc_q[d] <= (first2_q ? 26'sd0 : acc_q[d]) + 26'($signed({1'b0, w_q}) * $signed(v[8*d +: 8]));
        end
    end

    // 역수와 출력
    logic [55:0] q;
    logic        div_done, div_start;
    round_div #(.NW(55), .DW(17)) recip (.clk(clk), .rst(rst), .start(div_start), .num(55'(mult_q) << RECIP),
                                         .den(sum_q), .q_q(q), .done_q(div_done));
    logic [46:0] inv_q;
    logic [5:0]  col_q;
    logic        out1_q, out2_q, last_out1_q, last_out2_q, divgo_q;
    logic signed [25:0] a_q;                // 고른 누산(64개 다중화와 곱을 다른 단에 두려는 것, 한 단이면 6.9 ns였다)
    logic signed [73:0] p_q;
    logic [73:0] mag;
    logic [27:0] rounded;                   // |p| / 2^47 < 2^26
    assign mag     = p_q[73] ? 74'(-p_q) : p_q;
    assign rounded = 28'((mag + (74'd1 << (SHIFT - 1))) >> SHIFT);
    always_ff @(posedge clk) begin
        if (div_done) inv_q <= q[46:0];
        a_q    <= acc_q[col_q];
        p_q    <= a_q * $signed({1'b0, inv_q});
        y_q    <= !p_q[73] ? (rounded > 28'd127 ? 8'sd127 : 8'(rounded)) : (rounded > 28'd128 ? -8'sd128 : 8'(-rounded));
    end

    assign div_start = divgo_q;             // 마지막 가중치가 합에 들어간 다음 클록
    always_ff @(posedge clk)
        if (rst) begin
            phase_q <= IDLE; left_q <= 0; seen_q <= 0; mix1_q <= 0; mix2_q <= 0; col_q <= 0; divgo_q <= 0; n_q <= 0;
            out1_q <= 0; out2_q <= 0; last_out1_q <= 0; last_out2_q <= 0; yv_q <= 0; done_q <= 0;
        end else begin
            mix1_q <= phase_q == MIX;
            mix2_q <= mix1_q;
            divgo_q <= mix2_q & last2_q;
            if (in_max) seen_q <= seen_now | valid;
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
