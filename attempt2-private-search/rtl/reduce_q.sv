// Fully reduce one product x < q^2 modulo q. Shared by the butterfly and the MAC lane.
// The model uses %. reduce_q_vec.py computes x % q directly for the testbench.
// Q1 = 2^28 - 2^16 + 1: 2^28 ≡ 2^16 - 1, so fold high bits as (H << 16) - H three times and subtract once. The folded value is below 2 Q1.
// Q2 = 119 * 2^21 + 1 does not suit folding. Estimate the quotient by Barrett reduction (HAC 14.42, b=2, k=28) and subtract once.
// For x < Q2^2 the quotient estimate is off by at most 1, so r < 2 Q2. Exhaustive check over x >> 27 (measured) never reaches the general bound 2.
// sel chooses the reduction. A modulus fixed per lane (decision 36) lets synthesis remove the unused logic.
// One output register. With a registered product upstream, reduction takes one cycle (folding 4.0 ns, Barrett 3.4 ns, estimated with Yosys/Nangate45, no routing).
module reduce_q (
    input  logic        clk,
    input  logic        sel,      // Modulus: 0 for Q1, 1 for Q2, in params.MODULI order.
    input  logic [55:0] x,        // Assume x < q^2 as a product of residues. Tests include q^2 - 1.
    output logic [27:0] y_q       // x mod q
);
    // The testbench checks Q1 and Q2 against params.py and MU against the vector generator's value from params.Q2.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;
    localparam logic [28:0] MU = 29'd288737296;   // floor(2^56 / Q2)

    // Q1: folding reduces widths to 45, 34, and 29 bits (28 + 16 + 1, 28 + 5 + 1, 28 + 1, rough).
    logic [44:0] f1;
    logic [33:0] f2;
    logic [28:0] f3;
    logic [27:0] y1;
    assign f1 = 45'(x[27:0]) + (45'(x[55:28]) << 16) - 45'(x[55:28]);
    assign f2 = 34'(f1[27:0]) + (34'(f1[44:28]) << 16) - 34'(f1[44:28]);
    assign f3 = 29'(f2[27:0]) + (29'(f2[33:28]) << 16) - 29'(f2[33:28]);
    assign y1 = f3 >= 29'(Q1) ? 28'(f3 - 29'(Q1)) : f3[27:0];

    // Q2: quotient estimate q3 = ((x >> 27) * MU) >> 29. Compute just the low 29 bits since r < 2 Q2 < 2^29.
    logic [57:0] p;
    logic [28:0] r;
    logic [27:0] y2;
    assign p  = 58'(x[55:27]) * 58'(MU);
    assign r  = 29'(x) - 29'(p[57:29] * 29'(Q2));
    assign y2 = r >= 29'(Q2) ? 28'(r - 29'(Q2)) : r[27:0];

    always_ff @(posedge clk) y_q <= sel ? y2 : y1;
endmodule
