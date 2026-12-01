// One attention row for one head: derive u16 Q12 score distances, u16 exponent weights, and their sum. Mix values and requantize with one row reciprocal.
// Golden model: model/precision.py attention16, last part for one query and one head. linear computes the s48 query × key score.
// From start, read n scores to find the maximum, then read the same scores for n cycles with no gap. Supply each key's D value elements 5 cycles after its score.
// Divide 2^46 by the weight sum with rounding (round_div 47/25, 48 cycles). Output one element per cycle with yv_q for D cycles. done_q marks the last.
// The host repeats the score stream to avoid on-chip score storage. Delay values so the five-stage weight pipeline needs no value-row buffer.
// The host omits masked keys and padding tokens, which do not affect earlier tokens. It also selects the local attention window.
// Entry 0 is 65535 (weight of the highest score). The sum is at least 65535 and the reciprocal fits in 31 bits. The host loads table entries via interp.
// Discarded options: divide per output instead of the golden model's shared reciprocal, or emit D outputs per cycle with D 73-bit multipliers.
module weighted_values #(
    localparam int D = 64                   // Width of one head.
) (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [9:0]         n,           // Key count 1..512.
    input  logic        [24:0] gain,        // Head score scale (logit_gain), supplied with start.
    input  logic signed [47:0] score,       // s48 query × key score.
    input  logic [D*16-1:0]    v,           // D s16 values for the key, 5 cycles after its score on the second pass.
    input  logic               we,          // Write to the exponent table.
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
    logic [9:0]  n_q, left_q;               // left_q counts elements remaining after the current one in this pass.
    logic [24:0] gain_q;
    logic signed [47:0] max_q;

    // Second pass: 1 find distance from max, 2 scale, 3 round and shift 32 then clamp at 65535, 4–5 interpolate exp, 6 accumulate weight and weighted value.
    logic [48:0] d1_q;
    logic [73:0] p2_q;                      // Distance < 2^49, scale < 2^25.
    logic [42:0] dist_d;                   // (p + 2^31) >> 32 < 2^43
    logic [15:0] dist_q;
    logic signed [16:0] w;
    assign dist_d = 43'((p2_q + (74'd1 << (LOGIT - 1))) >> LOGIT);
    interp #(.N(4097), .BITS(4)) expo (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .x(dist_q), .y_q(w));

    logic [5:0]     mixv_q, first_q, last_q;   // Valid, first-element, and last-element flags for stages 1–6.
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

    // Reciprocal and output.
    logic [47:0] q;
    logic        div_done, divgo_q;
    round_div #(.NW(47), .DW(25)) recip (.clk(clk), .rst(rst), .start(divgo_q), .num(47'd1 << RECIP),
                                         .den(sum_q), .q_q(q), .done_q(div_done));
    logic [30:0] inv_q;
    logic [5:0]  col_q;
    logic        out1_q, out2_q, last_out1_q, last_out2_q;
    logic signed [41:0] a_q;                // Selected accumulator. Keep the 64-way mux and multiply in separate stages.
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
            divgo_q <= mixv_q[4] & last_q[4];   // Next cycle after adding the final weight to the sum.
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
