// Inverse Gentleman-Sande butterfly: output (u + v) mod q and (u - v) * w mod q after three cycles.
// Golden model: model/ntt.py butterfly_gs. The adjacent testbench checks it directly, and intt_stream covers it again through inverse.
// Three stages: add/subtract and one conditional subtraction, multiply, then reduce_q. It matches forward butterfly latency so ntt_stage can use either.
module butterfly_gs (
    input  logic        clk,
    input  logic        sel,      // Modulus: 0 for Q1, 1 for Q2, in params.MODULI order.
    input  logic [27:0] u,        // All three transform inputs are assumed below the modulus.
    input  logic [27:0] v,
    input  logic [27:0] w,
    output logic [27:0] plus_q,   // (u + v) mod q
    output logic [27:0] minus_q   // (u - v) * w mod q
);
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [27:0] q, s1_q, d1_q, w1_q, s2_q;
    logic [28:0] sum, dif;
    logic [55:0] prod_q;
    logic        sel1_q, sel2_q;

    assign q   = sel ? Q2 : Q1;
    assign sum = u + v;               // < 2q
    assign dif = u + q - v;           // (0, 2q)
    always_ff @(posedge clk) begin
        s1_q   <= sum >= 29'(q) ? 28'(sum - 29'(q)) : sum[27:0];
        d1_q   <= dif >= 29'(q) ? 28'(dif - 29'(q)) : dif[27:0];
        w1_q   <= w;
        sel1_q <= sel;
        sel2_q <= sel1_q;
        prod_q <= d1_q * w1_q;
        s2_q   <= s1_q;
        plus_q <= s2_q;
    end

    reduce_q red (.clk(clk), .sel(sel2_q), .x(prod_q), .y_q(minus_q));
endmodule
