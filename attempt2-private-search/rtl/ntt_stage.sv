// No standalone test files: model/ does not expose one forward/inverse stage as a function. ntt_stream and intt_stream cover it.
// One streaming transform stage with butterfly spacing T. Golden model: one loop iteration of model/ntt.py forward (INV=0) or inverse (INV=1).
// Emit values in their incoming array index order. Latency is T + BF_LAT + 1 cycles.
// Only the butterflies differ: butterfly (Cooley-Tukey) forward, butterfly_gs (Gentleman-Sande) inverse. Direction is a synthesis parameter.
// Store the first half of a 2T-element block in delay line fh. During the second half, start butterflies with u from fh and v from the current input.
// Emit sums immediately. Store differences in mn for T cycles and emit them during the first half of the next block.
// Discarded option: combine both lines into classic SDF with T slots. BF_LAT cycles of butterfly latency make the two uses overlap by BF_LAT slots,
// so the addresses would need independent control. Two circular buffers use twice the delay memory, 2T slots per stage.
// Block i twiddle is w^bitrev(M + i), with M = N / 2T, w = psi forward and w = psi^-1 inverse. The host uses tw_wr to write k = M..2M-1.
// These are the model/ntt.py forward and inverse tables. The lane sets START to the first coefficient's arrival cycle after reset.
module ntt_stage #(parameter int T = 1, parameter int INV = 0, parameter int START = 0) (
    input  logic        clk,
    input  logic        rst,          // Synchronous reset aligns the position counter with the first coefficient.
    input  logic        sel,          // Modulus selector, fixed when the lane starts.
    input  logic [27:0] x,            // One coefficient per cycle.
    input  logic        tw_wr_en,
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y_q
);
    localparam int N = 2048;
    localparam int BF_LAT = 3;                        // Cycles from butterfly input to output.
    localparam int M = N / (2 * T);                   // Stage block count, equal to twiddle count.
    localparam int LOG_2T = $clog2(2 * T);

    logic [27:0] fh [0:T-1];
    logic [27:0] mn [0:T-1];
    logic [27:0] tw [0:M-1];
    logic [10:0] pos_q;                               // Input position within the polynomial.
    logic [10:0] ptr_q;                               // Shared position in both delay lines (0..T-1).
    logic [10:0] blk;
    logic [27:0] plus_q, minus_q;
    logic        tag_q [0:BF_LAT-1];                  // Whether the pipelined butterfly value started in the block's second half.

    assign blk = pos_q >> LOG_2T;                     // Block index i = pos / 2T.

    if (INV == 0) begin : ct
        butterfly bf (.clk(clk), .sel(sel), .u(fh[ptr_q]), .v(x), .w(tw[blk]), .plus_q(plus_q), .minus_q(minus_q));
    end else begin : gs
        butterfly_gs bf (.clk(clk), .sel(sel), .u(fh[ptr_q]), .v(x), .w(tw[blk]), .plus_q(plus_q), .minus_q(minus_q));
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            pos_q <= 11'((N - START % N) % N);         // Becomes zero after START cycles.
            ptr_q <= '0;
        end else begin
            pos_q <= pos_q + 11'd1;
            ptr_q <= ptr_q == 11'(T - 1) ? 11'd0 : ptr_q + 11'd1;
        end
        tag_q[0] <= (pos_q & 11'(T)) != 11'd0;
        for (int k = 1; k < BF_LAT; k++) tag_q[k] <= tag_q[k - 1];
        fh[ptr_q] <= x;
        mn[ptr_q] <= minus_q;
        y_q <= tag_q[BF_LAT - 1] ? plus_q : mn[ptr_q];
        if (tw_wr_en && 12'(tw_wr_addr) >= 12'(M) && 12'(tw_wr_addr) < 12'(2 * M)) tw[tw_wr_addr - 11'(M)] <= tw_wr_data;
    end
endmodule
