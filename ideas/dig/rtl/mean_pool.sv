// 평균 풀링: 토큰 n개의 s16 행을 열마다 더해 하나의 역배율로 되돌려 s16 한 행을 낸다. 정답 model/integer.py의 masked_mean(wide, W8A16의 model/precision.py가 부르는 꼴).
// 차례: start가 든 클록에 n, 배율, 열 수를 받아 역수 = (배율 << 15)을 n으로 반올림 나눈 것(round_div 46/10, 47클록)을 낸다. 그동안 ready_q가 내려가 있다.
// ready_q가 오르면 호스트가 다시 start와 함께 열 하나씩 그 열의 n개를 잇달아 준다(열 우선, 열 사이에 쉬지 않는다). 열마다 마지막 값 뒤 2클록에 yv_q, 마지막 열과 함께 done_q.
// 누산기는 하나다(열 우선으로 읽어 부분합 버퍼를 두지 않는다). 유효한 토큰만 흘린다(채움 토큰은 호스트가 뺀다).
// 버린 안: 행 우선으로 받아 열 768개의 부분합을 쌓기(부분합 버퍼 768 x 25비트).
module mean_pool (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // 토큰 수, 1..512, 첫 start와 함께
    input  logic [9:0]         cols,        // 열 수, 1..768, 첫 start와 함께
    input  logic        [30:0] mult,        // u31 Q23 평균 배율, 첫 start와 함께
    input  logic signed [15:0] x,
    output logic               ready_q,
    output logic signed [15:0] y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int RECIP = 15;              // MEAN_RECIP_FRAC
    localparam int SHIFT = 38;              // MULT_FRAC + MEAN_RECIP_FRAC

    typedef enum logic [1:0] {IDLE, DIVIDING, WAIT, SUM} phase_t;
    phase_t      phase_q;
    logic [9:0]  n_q, cols_q, left_q, col_left_q;   // left_q: 이 열에서 지금 값 뒤에 남은 수
    logic [30:0] mult_q;
    logic [46:0] q;
    logic [45:0] inv_q;                     // (2^31 - 1) x 2^15 / 1 < 2^46
    logic        div_go_q, div_done;
    round_div #(.NW(46), .DW(10)) recip (.clk(clk), .rst(rst), .start(div_go_q), .num(46'(mult_q) << RECIP), .den(n_q),
                                         .q_q(q), .done_q(div_done));

    logic        take, first, last;
    assign take  = (phase_q == WAIT && start) || phase_q == SUM;
    assign first = (phase_q == WAIT && start) || (phase_q == SUM && left_q == n_q - 10'd1);
    assign last  = take && (phase_q == WAIT ? n_q == 10'd1 : left_q == 0);

    // 1단: 열의 합, 2단: x 역수, 3단: 38자리 반올림 밀기와 s16 포화
    logic signed [24:0] sum_q;              // 512 x 2^15 = 2^24
    logic signed [70:0] p_q;
    logic [70:0] mag;
    logic [33:0] rounded;
    logic        fin1_q, fin2_q, lastcol1_q, lastcol2_q;
    assign mag     = p_q[70] ? 71'(-p_q) : p_q;
    assign rounded = 34'((mag + (71'd1 << (SHIFT - 1))) >> SHIFT);
    always_ff @(posedge clk) begin
        if (phase_q == IDLE && start) begin n_q <= n; cols_q <= cols; mult_q <= mult; end
        if (div_done) inv_q <= q[45:0];
        if (take) sum_q <= (first ? 25'sd0 : sum_q) + 25'(x);
        p_q <= sum_q * $signed({1'b0, inv_q});
        y_q <= !p_q[70] ? (rounded > 34'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 34'd32768 ? -16'sd32768 : 16'(-rounded));
    end

    always_ff @(posedge clk)
        if (rst) begin
            phase_q <= IDLE; left_q <= 0; col_left_q <= 0; div_go_q <= 0; ready_q <= 0;
            fin1_q <= 0; fin2_q <= 0; lastcol1_q <= 0; lastcol2_q <= 0; yv_q <= 0; done_q <= 0;
        end else begin
            div_go_q   <= phase_q == IDLE && start;
            fin1_q     <= last;
            lastcol1_q <= last && (phase_q == WAIT ? cols_q == 10'd1 : col_left_q == 0);
            fin2_q     <= fin1_q;
            lastcol2_q <= lastcol1_q;
            yv_q       <= fin2_q;
            done_q     <= lastcol2_q;
            case (phase_q)
                IDLE:     if (start) phase_q <= DIVIDING;
                DIVIDING: if (div_done) begin phase_q <= WAIT; ready_q <= 1'b1; end
                WAIT:     if (start) begin
                              ready_q <= 1'b0;
                              if (n_q == 10'd1 && cols_q == 10'd1) phase_q <= IDLE;
                              else begin
                                  phase_q <= SUM;
                                  left_q <= n_q == 10'd1 ? 10'd0 : n_q - 10'd2;
                                  col_left_q <= n_q == 10'd1 ? cols_q - 10'd2 : cols_q - 10'd1;
                              end
                          end
                SUM:      if (left_q == 0) begin
                              if (col_left_q == 0) phase_q <= IDLE;
                              else begin left_q <= n_q - 10'd1; col_left_q <= col_left_q - 10'd1; end
                          end else left_q <= left_q - 10'd1;
                default:  phase_q <= IDLE;
            endcase
        end
endmodule
