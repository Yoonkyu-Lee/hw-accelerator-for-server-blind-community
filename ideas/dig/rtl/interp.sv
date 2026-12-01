// Table lookup with linear interpolation. High bits of u16 address x select neighbors, and low BITS bits interpolate. Golden model: model/precision.py interpolated.
// Two instances: attention exp (4097 u16 entries, spacing 16 = WIDE_EXP_STEP) and GeGLU/classifier GELU (1025 s16 entries, spacing 64 = WIDE_GELU_STEP, address = s16 input + 32768).
// s17 holds either form. Tables vary by layer because GELU incorporates scaling, so the host loads every entry. Accept one lookup per cycle and return it after two cycles.
// Discarded option: multiple lookups per cycle. The preceding projection takes width/16 cycles per output, so one lookup suffices.
module interp #(
    parameter int N = 4097,                 // Entry count = 2^16 / spacing + 1.
    parameter int BITS = 4                  // log2(spacing).
) (
    input  logic                         clk,
    input  logic                         we,
    input  logic [$clog2(N)-1:0]         waddr,
    input  logic signed [16:0]           wdata,
    input  logic [15:0]                  x,
    output logic signed [16:0]           y_q
);
    localparam int AW = 16 - BITS;          // Entry index width. The final entry is read only as the upper neighbor.
    logic signed [16:0] table_q [N];
    logic signed [16:0] a_q, b_q;
    logic [BITS-1:0]    f_q;
    logic [AW-1:0]      i;
    assign i = x[15:BITS];

    // Stage 2: a + (b - a) × f / 2^BITS, with ties away from zero.
    logic signed [17+BITS:0] prod;          // |b - a| < 2^17, f < 2^BITS
    logic        [17+BITS:0] mag;
    logic        [17:0]      drop;
    assign prod = (18'(b_q) - 18'(a_q)) * $signed({1'b0, f_q});
    assign mag  = prod[17+BITS] ? (18+BITS)'(-prod) : prod;
    assign drop = 18'((mag + ((18+BITS)'(1) << (BITS - 1))) >> BITS);

    always_ff @(posedge clk) begin
        if (we) table_q[waddr] <= wdata;
        a_q <= table_q[i];
        b_q <= table_q[{1'b0, i} + 1'b1];
        f_q <= x[BITS-1:0];
        y_q <= 17'(prod[17+BITS] ? 18'(a_q) - drop : 18'(a_q) + drop);
    end
endmodule
