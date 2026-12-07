// Residual add: align s16 residual a and s16 branch b with their u31 Q23 scales, add, round and shift 23 bits, then saturate to s16. Golden model: model/precision.py wide_residual.
// Accept one element per cycle and return it two cycles later. Both scales stay fixed within a layer.
module residual (
    input  logic               clk,
    input  logic signed [15:0] a,
    input  logic signed [15:0] b,
    input  logic        [30:0] ma,
    input  logic        [30:0] mb,
    output logic signed [15:0] y_q
);
    localparam int FRAC = 23;               // MULT_FRAC

    logic signed [47:0] t_q;                // 2 x 2^15 x 2^31 = 2^47
    logic        [47:0] mag;
    logic        [24:0] rounded;            // 2^47 / 2^23 = 2^24
    assign mag     = t_q[47] ? 48'(-t_q) : t_q;
    assign rounded = 25'((mag + (48'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        t_q <= 48'(a * $signed({1'b0, ma})) + 48'(b * $signed({1'b0, mb}));
        y_q <= !t_q[47] ? (rounded > 25'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 25'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
