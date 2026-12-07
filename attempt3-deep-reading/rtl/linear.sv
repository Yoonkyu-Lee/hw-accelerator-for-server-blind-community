// Dot product and requantization. Multiply LANES input elements for one output channel each cycle, reduce them through an adder tree, and accumulate into one register.
// Golden model: model/precision.py linear16 (s48 accumulator, then per-output u40 Q30 requantization, or raw s48 without scaling) and attention16 (query × key score).
// AW is the activation and weight width. AW=16 uses s16 × s16 for both projections (sign-extended s8 weights) and attention scores (s16 keys).
// AW=8 handles s8 × s8 projections only (narrow inputs in projected). Left-shift each channel's dot product before bias to restore s16 units.
// input_shift is 8 for static narrowing and 0–9 for per-token shifts. Use 0 with AW=16.
// Discarded option: separate s16 × s8 projection lane. Multipliers would be half as large but attention scores would need another lane.
// Integer addition is order-independent. The golden model saturates once to s48 after adding bias.
// Receive n blocks (16n elements) in n cycles per channel, with start on the first block. Channels may be back-to-back.
// Supply bias and scale the cycle after the last block, matching the coefficient memory response if read on that block.
// acc_q (s48) and accv_q assert 3 cycles after the last block. y_q (s16) and done_q assert after 6 cycles.
// Discarded design: one accumulator per output lane. Accumulation and holding registers used about 3/4 of energy (estimated, DC hierarchical power).
// Known limits: reread activations for every output channel. The host zero-pads widths to multiples of 16. Width is below 2^16 elements.
module linear #(
    parameter  int AW = 16,                 // Activation and weight width: 16 (W8A16 golden model) or 8 (narrowed inputs).
    localparam int LANES = 16               // Products per cycle.
) (
    input  logic                  clk,
    input  logic                  rst,
    input  logic                  start,
    input  logic [11:0]           n,        // Blocks for this channel, at least one.
    input  logic [LANES*AW-1:0]   x,        // LANES signed AW-bit activations.
    input  logic [3:0]            shift,    // Dot-product shift, supplied with start.
    input  logic [LANES*AW-1:0]   w,        // LANES signed AW-bit weights (sign-extended s8 for AW=16 projection) or keys from the same output channel.
    input  logic signed [47:0]    bias,     // s48, supplied the cycle after the final block.
    input  logic        [39:0]    mult,     // u40 Q30, supplied the cycle after the final block.
    output logic signed [47:0]    acc_q,
    output logic                  accv_q,
    output logic signed [15:0]    y_q,
    output logic                  done_q
);
    localparam int TW = 2 * AW + 4;         // Sum of 16 products, |sum| <= 16 × 2^(2AW-2).
    localparam int DOT = 2 * AW + 15;       // Below 2^16 elements, |dot product| < 2^(2AW+14).
    localparam int ACC = 50;                // Fits the shifted dot product (< 2^46) plus s48 bias. AW=16 does not shift. AW=8 shifts by at most 9.
    localparam logic signed [ACC-1:0] S48_MAX = ACC'(64'sd140737488355327);
    localparam logic signed [ACC-1:0] S48_MIN = ACC'(-64'sd140737488355328);

    // Input capture.
    logic [11:0] left_q;
    logic        take, last;
    assign take = start | (left_q != 0);
    assign last = start ? (n == 12'd1) : (left_q == 12'd1);
    always_ff @(posedge clk)
        if (rst) left_q <= 0;
        else if (start) left_q <= n - 12'd1;
        else if (left_q != 0) left_q <= left_q - 12'd1;

    // Stage 1: LANES products and adder tree.
    logic signed [TW-1:0] prod [LANES];
    logic signed [TW-1:0] tree;
    for (genvar i = 0; i < LANES; i++) begin : g_mul
        assign prod[i] = TW'($signed(x[AW*i +: AW]) * $signed(w[AW*i +: AW]));
    end
    assign tree = ((prod[0] + prod[1]) + (prod[2] + prod[3])) + ((prod[4] + prod[5]) + (prod[6] + prod[7]))
                + (((prod[8] + prod[9]) + (prod[10] + prod[11])) + ((prod[12] + prod[13]) + (prod[14] + prod[15])));
    logic signed [TW-1:0] sum_q;
    logic [3:0] s0_q, sh2_q;                // Shift for the incoming channel and the channel receiving bias. A new channel can start only after the preceding last block, so a one-cycle delay suffices.
    logic signed [47:0] bias_q;
    logic        [39:0] mult_q, m3_q;
    logic               v1_q, first1_q, last1_q, fin2_q, v4_q, v5_q;
    always_ff @(posedge clk) begin
        sum_q    <= tree;
        first1_q <= start;
        if (start) s0_q <= shift;
        sh2_q    <= s0_q;
        last1_q  <= last;
    end

    // Stage 2 accumulates. Stage 3 adds bias and saturates to s48. Stages 4–6 requantize.
    logic signed [DOT-1:0] sum2_q;
    logic signed [ACC-1:0] total;
    assign total = (ACC'(sum2_q) <<< sh2_q) + ACC'(bias_q);
    always_ff @(posedge clk) begin
        if (v1_q) sum2_q <= (first1_q ? DOT'(0) : sum2_q) + DOT'(sum_q);
        bias_q <= bias;                       // Only the cycle after the last block is used, when accumulation has finished.
        mult_q <= mult;
        if (fin2_q) begin                   // Update only at the channel end. Updating each cycle kept the requantization multiplier toggling (4.7 mW estimated using real-data activity).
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
