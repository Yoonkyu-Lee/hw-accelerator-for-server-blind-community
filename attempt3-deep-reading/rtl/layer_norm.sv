// Layer normalization of an s16 row to s16. Golden model: model/integer.py layer_norm in wide mode, as used by W8A16 model/precision.py.
// From start, receive n values in n cycles and accumulate sum and sum of squares. Variance numerator = n × sum of squares − sum² + eps. Root = isqrt(numerator << 14), 32 cycles.
// Compute the rounded reciprocal of the root from 2^42 (round_div 43/32, 44 cycles). ready_q stays low until then. When it asserts, the host pulses start again and
// streams the row with per-element gamma and beta for n cycles. Right-shift (n·v − sum)·reciprocal by 20, multiply by gamma, add beta<<15, then shift by 33 and saturate.
// Each second-pass element produces yv_q five cycles later. done_q marks the last. Two host passes avoid on-chip row storage.
// Discarded options: per-element division, replaced in the golden model by one reciprocal per row, and parallel elements, since the preceding projection takes width/16 cycles per output.
module layer_norm (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // Row width 1..768, supplied with the first start.
    input  logic        [30:0] eps,         // Variance numerator correction, at least 1, supplied with the first start.
    input  logic signed [15:0] x,
    input  logic signed [39:0] gamma,       // s40 Q18, on the second pass.
    input  logic signed [39:0] beta,        // s40 Q18, on the second pass.
    output logic               ready_q,     // Reciprocal is ready. Accept the second pass.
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
    logic signed [25:0] total_q;            // 768 x 2^15 < 2^25
    logic [40:0] sumsq_q;                   // 768 x 2^30 < 2^40
    logic [50:0] m1_q;                      // n × sum of squares < 2^50.
    logic [51:0] m2_q;                      // sum^2 < 2^50.
    logic [63:0] rad_q;                     // (numerator << 14) < 2^64.
    logic        in_sum;
    assign in_sum = (phase_q == IDLE && start) || phase_q == SUM;

    logic [31:0] root;
    logic [43:0] q;
    logic        sqrt_go_q, sqrt_done, div_go_q, div_done;
    logic [35:0] inv_q;                     // At most 2^42 / 128.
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
    end

    // Second pass: 1 compute n·v − sum, 2 multiply by reciprocal, 3 round and shift 20, 4 multiply by gamma and add beta<<15, 5 round and shift 33 then saturate.
    logic        norm_in;
    assign norm_in = (phase_q == WAIT && start) || phase_q == NORM;
    logic signed [27:0] d1_q;
    logic signed [39:0] g1_q, g2_q, g3_q, b1_q, b2_q, b3_q;
    logic signed [64:0] p2_q;
    logic signed [25:0] s3_q;               // |normalized value| < 2^15 × sqrt(767) < 2^20.
    logic signed [60:0] t4_q;               // 2^20 x 2^39 + 2^39 x 2^15 < 2^60
    logic [3:0]  v_q, last_q;              // Valid and last-element flags for stages 1–4.
    logic [64:0] pmag;
    logic [63:0] smag;
    logic [60:0] tmag;
    logic [27:0] tround;
    logic signed [25:0] sround;
    assign pmag   = p2_q[64] ? 65'(-p2_q) : p2_q;
    assign smag   = 64'((pmag + (65'd1 << (SHIFT1 - 1))) >> SHIFT1);
    assign sround = p2_q[64] ? 26'(64'd0 - smag) : 26'(smag);
    assign tmag   = t4_q[60] ? 61'(-t4_q) : t4_q;
    assign tround = 28'((tmag + (61'd1 << (SHIFT2 - 1))) >> SHIFT2);
    always_ff @(posedge clk) begin
        d1_q <= 28'($signed({1'b0, n_q}) * x) - 28'(total_q);
        g1_q <= gamma; b1_q <= beta;
        p2_q <= 65'(d1_q) * $signed({1'b0, inv_q});
        g2_q <= g1_q; b2_q <= b1_q;
        s3_q <= sround;
        g3_q <= g2_q; b3_q <= b2_q;
        t4_q <= 61'(s3_q) * 61'(g3_q) + (61'(b3_q) <<< VALUE);
        if (!t4_q[60]) y_q <= tround > 28'd32767 ? 16'sd32767 : 16'(tround);
        else           y_q <= tround > 28'd32768 ? -16'sd32768 : 16'(-tround);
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
