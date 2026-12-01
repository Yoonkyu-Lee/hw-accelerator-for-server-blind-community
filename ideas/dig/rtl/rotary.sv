// RoPE: rotate paired head elements a from the first half and b from the second half using s16 Q14 sin/cos. First half: a·cos − b·sin. Second: b·cos + a·sin.
// Golden model: model/integer.py rotary in wide mode, as used by model/precision.py W8A16. Round once and saturate to s16.
// Process one element at a time: v is the element, w its partner, neg selects subtraction for the first half. Accept one per cycle and return it after two cycles.
// Discarded option: both elements per cycle, needing four multipliers. The previous projection takes 48 cycles per output, so one suffices.
module rotary (
    input  logic               clk,
    input  logic signed [15:0] v,
    input  logic signed [15:0] w,
    input  logic signed [15:0] sine,        // s16 Q14
    input  logic signed [15:0] cosine,      // s16 Q14
    input  logic               neg,
    output logic signed [15:0] y_q
);
    localparam int FRAC = 14;               // ROPE_FRAC

    logic signed [32:0] t_q;                // |v·c| + |w·s| <= 2^31
    logic        [32:0] mag;
    logic        [18:0] rounded;            // (2^31 + 2^13) >> 14 < 2^18
    assign mag     = t_q[32] ? 33'(-t_q) : t_q;
    assign rounded = 19'((mag + (33'd1 << (FRAC - 1))) >> FRAC);
    always_ff @(posedge clk) begin
        t_q <= neg ? 33'(v * cosine) - 33'(w * sine) : 33'(v * cosine) + 33'(w * sine);
        y_q <= !t_q[32] ? (rounded > 19'd32767 ? 16'sd32767 : 16'(rounded)) : (rounded > 19'd32768 ? -16'sd32768 : 16'(-rounded));
    end
endmodule
