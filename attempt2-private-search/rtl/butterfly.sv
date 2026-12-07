// Forward butterfly: output (u + v*w) mod q and (u - v*w) mod q after three cycles. Golden model: model/ntt.py butterfly.
// Three stages: multiply (2.4 ns), reduce (reduce_q, folding 4.0 ns / Barrett 3.4 ns), then add/subtract and one conditional subtraction.
// Isolated synthesis estimates (Yosys, Nangate45, no routing). One stage for all three took about 22 ns in the original version using %.
// Whole-module synthesis: 3.47 ns critical path, 10286 um^2 (original % version: 22.0 ns, 12239 um^2, same estimate via tools/synth.py).
// Keep this pipeline depth: the critical path is on the same scale as one multiply (2.4 ns).
// Accept an input every cycle. sel and u advance with the product.
module butterfly (
    input  logic        clk,
    input  logic        sel,      // Modulus: 0 for Q1, 1 for Q2, in params.MODULI order.
    input  logic [27:0] u,        // All three transform inputs are assumed below the modulus.
    input  logic [27:0] v,
    input  logic [27:0] w,
    output logic [27:0] plus_q,   // (u + v*w) mod q
    output logic [27:0] minus_q   // (u - v*w) mod q
);
    // A fixed-latency data path does not need reset. Its initial results have no meaning.
    // The testbench checks both moduli against params.py, as does the reduce_q testbench.
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [55:0] prod_q;
    logic [27:0] u1_q, u2_q, t;
    logic        sel1_q, sel2_q;
    logic [27:0] q;
    logic [28:0] sum, dif;

    always_ff @(posedge clk) begin
        prod_q <= v * w;
        u1_q   <= u;
        sel1_q <= sel;
        u2_q   <= u1_q;
        sel2_q <= sel1_q;
    end

    reduce_q red (.clk(clk), .sel(sel1_q), .x(prod_q), .y_q(t));

    assign q   = sel2_q ? Q2 : Q1;
    assign sum = u2_q + t;            // < 2q
    assign dif = u2_q + q - t;        // Add q to avoid a negative result. Range: (0, 2q).
    always_ff @(posedge clk) begin
        plus_q  <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
        minus_q <= dif >= 29'(q) ? 28'(dif - 29'(q)) : dif[27:0];
    end
endmodule
