// Mean pooling: sum n s16 token rows column-wise, then use one reciprocal scale to produce an s16 row. Golden model: model/integer.py masked_mean in wide mode, as used by model/precision.py W8A16.
// start supplies n, scale, and column count. Compute rounded reciprocal (scale << 15) / n (round_div 46/10, 47 cycles). ready_q stays low until then.
// Once ready_q asserts, pulse start again and send n values per column, column-major, without gaps. yv_q follows the last value of each column by 2 cycles. done_q marks the last column.
// Column-major input needs one accumulator and no partial-sum buffer. The host removes padding before streaming.
// Discarded option: row-major input with a 768 × 25-bit partial-sum buffer.
module mean_pool (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // Token count 1..512, supplied with first start.
    input  logic [9:0]         cols,        // Column count 1..768, supplied with first start.
    input  logic        [30:0] mult,        // u31 Q23 mean scale, supplied with first start.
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
    logic [9:0]  n_q, cols_q, left_q, col_left_q;   // left_q counts values remaining in this column after the current value.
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

    // Stage 1 sums the column, stage 2 multiplies by reciprocal, stage 3 rounds, shifts 38, and saturates to s16.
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
