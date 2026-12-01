// Requantization: multiply s48 accumulator by u40 Q30 scale, round while shifting 30 bits with ties away from zero, then saturate to s16. Golden model: scaled tail of model/precision.py linear16.
// Three pipeline stages: four partial products from splitting both inputs in half, sum, then round and saturate. Accept one per cycle, return it after three cycles.
// One product in one stage gave a 4.36 ns critical path (module-only slack -0.34). Splitting only the scale gave slack -0.80 (DC gscl45nm, ca27375 and c4c70eb, estimated).
module requantize (
    input  logic               clk,
    input  logic signed [47:0] acc,
    input  logic        [39:0] mult,
    output logic signed [15:0] y_q
);
    localparam int MULT_FRAC = 30;      // WIDE_MULT_FRAC

    logic signed [45:0] ll_q, lh_q;     // Unsigned low 24 accumulator bits × low and high 20 scale bits.
    logic signed [45:0] hl_q, hh_q;     // Signed high 24 accumulator bits × low and high 20 scale bits.
    logic signed [87:0] prod_q;         // |acc x mult| < 2^87
    logic               neg;
    logic        [87:0] mag;
    logic        [57:0] rounded;        // (|p| + 2^29) >> 30 < 2^58
    logic signed [15:0] y_d;

    always_ff @(posedge clk) begin
        ll_q   <= $signed({1'b0, acc[23:0]}) * $signed({1'b0, mult[19:0]});
        lh_q   <= $signed({1'b0, acc[23:0]}) * $signed({1'b0, mult[39:20]});
        hl_q   <= $signed(acc[47:24]) * $signed({1'b0, mult[19:0]});
        hh_q   <= $signed(acc[47:24]) * $signed({1'b0, mult[39:20]});
        prod_q <= (88'(hh_q) <<< 44) + (88'(hl_q) <<< 24) + (88'(lh_q) <<< 20) + 88'(ll_q);
    end

    assign neg     = prod_q < 0;
    assign mag     = neg ? 88'(-prod_q) : prod_q;
    assign rounded = 58'((mag + (88'd1 << (MULT_FRAC - 1))) >> MULT_FRAC);
    assign y_d     = !neg ? (rounded > 58'd32767 ? 16'sd32767 : 16'(rounded))
                          : (rounded > 58'd32768 ? -16'sd32768 : 16'(-rounded));

    always_ff @(posedge clk) y_q <= y_d;
endmodule
