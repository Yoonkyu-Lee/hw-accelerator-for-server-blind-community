// Streaming transform: one natural-order coefficient per cycle in, one coefficient per cycle in model/ntt.py forward output order.
// Golden model: forward. Chain 11 ntt_stage instances. Accept consecutive polynomials without gaps, N cycles per polynomial.
// First input to first output latency LAT = sum(T + BF_LAT + 1) = (N - 1) + 4 LOG_N cycles.
// Limit: inputs arrive continuously from the first cycle out of reset. Stream zeros for gaps and discard those outputs.
// Limit: sel is fixed at lane startup. Changing it midstream corrupts polynomials in the pipeline.
// Limit: delay lines and twiddle memories are standard arrays and may synthesize to flip-flops. Synthesis is unverified.
module ntt_stream (
    input  logic        clk,
    input  logic        rst,          // Synchronous reset. x on the first cycle out of reset is coefficient 0 of the first polynomial.
    input  logic        sel,          // Modulus: 0 for Q1, 1 for Q2, in params.MODULI order.
    input  logic [27:0] x,            // Assume x is below the modulus.
    input  logic        tw_wr_en,     // Load twiddles psi^bitrev(k) mod q at k = 1..N-1.
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y,            // One coefficient per cycle in forward output order.
    output logic        y_valid_q     // Asserts after LAT cycles out of reset.
);
    // The testbench checks N against params.py.
    localparam int N = 2048;
    localparam int LOG_N = 11;
    localparam int LAT = (N - 1) + 4 * LOG_N;

    logic [27:0] link [0:LOG_N];
    logic [11:0] warm_q;

    assign link[0] = x;
    assign y = link[LOG_N];

    for (genvar s = 0; s < LOG_N; s++) begin : stage
        // Stage s spacing is N >> (s + 1). The first coefficient arrives after (N - 2T) + 4 s cycles from preceding stages.
        ntt_stage #(.T(N >> (s + 1)), .INV(0), .START((N - 2 * (N >> (s + 1))) + 4 * s)) st (.clk(clk), .rst(rst), .sel(sel), .x(link[s]), .tw_wr_en(tw_wr_en),
                               .tw_wr_addr(tw_wr_addr), .tw_wr_data(tw_wr_data), .y_q(link[s + 1]));
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            warm_q    <= '0;
            y_valid_q <= 1'b0;
        end else if (!y_valid_q) begin
            warm_q    <= warm_q + 12'd1;
            y_valid_q <= warm_q == 12'(LAT - 1);
        end
    end
endmodule
