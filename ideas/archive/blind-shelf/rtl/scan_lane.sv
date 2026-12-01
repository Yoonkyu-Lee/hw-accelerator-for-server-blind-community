// Streaming lane for one modulus. Shelf bytes produce private-search response coefficients. Golden model: one modulus of model/search.py scan_shelf.
// Data path: sign mapping (search.byte_residue), streaming transform (ntt_stream), multiply by both query rows, reduction (reduce_q), and accumulation per slot.
// Host stream order: [polynomial slot p][group c][natural-order coefficient]. The model's shelf is [c][p][coefficient].
// This order needs one polynomial's worth of accumulators (N slots × 2 rows). Start a new sum at group c=0.
// Emit sums directly while the last group c=n_groups-1 passes, with no end flush.
// Host supplies the group count. Search uses params.SEARCH_GROUPS and fetch uses 2^nu_2 = 512.
// Response: both a and b for one slot per cycle. Polynomial slots are in p order, with coefficients in forward output order.
// External query memory returns both a and b one cycle after receiving (c, slot), using two data paths.
// Stages: transform output, query-read wait, multiply, reduction, then modular add and accumulate. Separate multiply and reduction as in butterfly.
// Limits: continuous input after reset, as in ntt_stream. Accumulators and transform memories may synthesize to flip-flops (synthesis unverified).
module scan_lane (
    input  logic        clk,
    input  logic        rst,          // Synchronous reset. The next cycle's x is coefficient 0 at p=0, c=0.
    input  logic        sel,          // Modulus: 0 for Q1, 1 for Q2, fixed at lane startup.
    input  logic [7:0]  x,            // Shelf byte, the low 8 bits of a signed value.
    input  logic        tw_wr_en,     // Load twiddles as in ntt_stream.
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    input  logic [9:0]  n_groups,     // Group count 1..512, fixed at lane startup.
    output logic [8:0]  q_group,      // Query memory group address.
    output logic [10:0] q_slot,       // Query memory slot address in forward output order.
    input  logic [27:0] q_a,          // Query a at the previous cycle's address.
    input  logic [27:0] q_b,          // Query b at the previous cycle's address.
    output logic [27:0] resp_a_q,     // Response row a coefficient.
    output logic [27:0] resp_b_q,     // Response row b coefficient.
    output logic        resp_valid_q
);
    // The testbench checks N and both moduli against params.py. The 9-bit q_group sets the group limit, 512 for fetch.
    localparam int N = 2048;
    localparam logic [27:0] Q1 = 28'd268369921;
    localparam logic [27:0] Q2 = 28'd249561089;

    logic [27:0] q, xr, y, t1_q, ra, rb;
    logic        y_valid;
    logic [10:0] slot_q;              // Transform output slot.
    logic [8:0]  grp_q;               // Transform output group.
    logic [55:0] pa_q, pb_q;
    logic        v_q [0:2];           // Per-stage valid, first group, last group, and slot.
    logic        first_q [0:2];
    logic        last_q [0:2];
    logic [10:0] slot_p [0:2];
    logic [27:0] acc_a [0:N-1];
    logic [27:0] acc_b [0:N-1];
    logic [28:0] sa, sb;

    assign q  = sel ? Q2 : Q1;
    // search.byte_residue: values through 128 are positive, and 129 onward use q - (256 - x).
    assign xr = x <= 8'd128 ? 28'(x) : q - 28'(9'd256 - 9'(x));

    ntt_stream ns (.clk(clk), .rst(rst), .sel(sel), .x(xr), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
                   .tw_wr_data(tw_wr_data), .y(y), .y_valid_q(y_valid));

    assign q_group = grp_q;
    assign q_slot  = slot_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            slot_q <= '0;
            grp_q  <= '0;
            for (int k = 0; k < 3; k++) v_q[k] <= 1'b0;
            resp_valid_q <= 1'b0;
        end else begin
            if (y_valid) begin
                slot_q <= slot_q + 11'd1;
                if (slot_q == 11'(N - 1)) grp_q <= 10'(grp_q) == n_groups - 10'd1 ? 9'd0 : grp_q + 9'd1;
            end
            v_q[0] <= y_valid;
            for (int k = 1; k < 3; k++) v_q[k] <= v_q[k - 1];
            resp_valid_q <= v_q[2] && last_q[2];
        end
        // Stage 1: keep the transform value while issuing its query address.
        t1_q       <= y;
        first_q[0] <= grp_q == 9'd0;
        last_q[0]  <= 10'(grp_q) == n_groups - 10'd1;
        slot_p[0]  <= slot_q;
        for (int k = 1; k < 3; k++) begin
            first_q[k] <= first_q[k - 1];
            last_q[k]  <= last_q[k - 1];
            slot_p[k]  <= slot_p[k - 1];
        end
        // Stage 2: multiplication.
        pa_q <= q_a * t1_q;
        pb_q <= q_b * t1_q;
    end

    // Stage 3: reduction.
    reduce_q red_a (.clk(clk), .sel(sel), .x(pa_q), .y_q(ra));
    reduce_q red_b (.clk(clk), .sel(sel), .x(pb_q), .y_q(rb));

    // Stage 4: modular add to zero for the first group, otherwise to the accumulator. Sum < 2q needs one subtraction.
    assign sa = (first_q[2] ? 29'd0 : 29'(acc_a[slot_p[2]])) + 29'(ra);
    assign sb = (first_q[2] ? 29'd0 : 29'(acc_b[slot_p[2]])) + 29'(rb);

    always_ff @(posedge clk) begin
        if (v_q[2]) begin
            acc_a[slot_p[2]] <= sa >= 29'(q) ? 28'(sa - 29'(q)) : sa[27:0];
            acc_b[slot_p[2]] <= sb >= 29'(q) ? 28'(sb - 29'(q)) : sb[27:0];
        end
        resp_a_q <= sa >= 29'(q) ? 28'(sa - 29'(q)) : sa[27:0];
        resp_b_q <= sb >= 29'(q) ? 28'(sb - 29'(q)) : sb[27:0];
    end
endmodule
