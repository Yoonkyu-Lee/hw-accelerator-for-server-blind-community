// GeGLU: interpolate GELU(a) for first-half value a, multiply by second-half value b, and requantize the product to s16 with a u32 Q30 scale.
// Golden model: model/precision.py geglu16, without narrowing. The host loads the 1025-entry table per layer. Address is a + 32768 (gelu16).
// Accept one (a, b) pair per cycle and emit it five cycles later: two lookup stages, g × b, multiply by scale, then rounding and saturation. The scale is fixed within a layer.
// Discarded option: put all three products in one stage, yielding a 65-bit multiply chain in one cycle.
module geglu (
    input  logic               clk,
    input  logic               we,
    input  logic [10:0]        waddr,
    input  logic signed [16:0] wdata,
    input  logic signed [15:0] a,
    input  logic signed [15:0] b,
    input  logic        [31:0] mult,        // u32 Q30 gate scale (gate_mul).
    output logic signed [15:0] y_q
);
    localparam int FRAC = 30;               // WIDE_MULT_FRAC

    logic signed [16:0] g;
    interp #(.N(1025), .BITS(6)) gelu (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .x({~a[15], a[14:0]}), .y_q(g));

    logic signed [15:0] b1_q, b2_q;         // Delay b to align with the two lookup stages.
    logic signed [31:0] gb_q;               // |g| <= 2^15 for s16 table entries, |b| <= 2^15.
    logic signed [63:0] t_q;                // 2^30 x 2^32
    logic        [63:0] mag;
    logic        [35:0] rounded;            // 2^62 / 2^30 < 2^36
    assign mag     = t_q[63] ? 64'(-t_q) : t_q;
    assign rounded = 36'((mag + (64'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        b1_q <= b;
        b2_q <= b1_q;
        gb_q <= g * b2_q;
        t_q  <= gb_q * $signed({1'b0, mult});
        y_q  <= !t_q[63] ? (rounded > 36'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 36'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
