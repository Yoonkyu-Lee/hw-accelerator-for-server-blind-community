// Streaming inverse transform: read forward output order (array index order), one coefficient per cycle, and emit natural order at the same rate.
// Golden model: model/ntt.py inverse, including multiplication by N^-1. Chain 11 ntt_stage instances (INV=1, spacing 1 through N/2) and multiply by N^-1.
// First output latency LAT = sum(T + BF_LAT + 1) + 2 = (N - 1) + 4 LOG_N + 2 cycles. The tail is one multiply and one reduction stage.
// Discarded option: share one module with ntt_stream and select the direction at runtime. That adds a mux before the butterfly and a second twiddle table.
// A lane streams in one direction at a time. Share only ntt_stage and reduce_q.
// Same limits as ntt_stream: continuous input after reset, sel fixed at startup, and arrays may synthesize as flip-flops (synthesis unverified).
module intt_stream (
    input  logic        clk,
    input  logic        rst,          // Synchronous reset. x on the first cycle out of reset is coefficient 0 of the first polynomial.
    input  logic        sel,          // Modulus: 0 for Q1, 1 for Q2, in params.MODULI order.
    input  logic [27:0] x,            // Assume x is below the modulus.
    input  logic        tw_wr_en,     // Load twiddles psi^-bitrev(k) mod q at k = 1..N-1.
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y_q,          // One natural-order coefficient per cycle.
    output logic        y_valid_q     // Asserts after LAT cycles out of reset.
);
    // The testbench checks N and both values of N^-1 against params.py.
    localparam int N = 2048;
    localparam int LOG_N = 11;
    localparam int LAT = (N - 1) + 4 * LOG_N + 2;
    localparam logic [27:0] NINV1 = 28'd268238881;    // N^-1 mod Q1
    localparam logic [27:0] NINV2 = 28'd249439233;    // N^-1 mod Q2

    logic [27:0] link [0:LOG_N];
    logic [55:0] prod_q;
    logic [11:0] warm_q;

    assign link[0] = x;

    for (genvar s = 0; s < LOG_N; s++) begin : stage
        // Stage s spacing is 1 << s. The first coefficient arrives after (2^s - 1) + 4 s cycles from preceding stages.
        ntt_stage #(.T(1 << s), .INV(1), .START(((1 << s) - 1) + 4 * s)) st (.clk(clk), .rst(rst), .sel(sel),
            .x(link[s]), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr), .tw_wr_data(tw_wr_data), .y_q(link[s + 1]));
    end

    always_ff @(posedge clk) prod_q <= link[LOG_N] * (sel ? NINV2 : NINV1);

    reduce_q red (.clk(clk), .sel(sel), .x(prod_q), .y_q(y_q));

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
