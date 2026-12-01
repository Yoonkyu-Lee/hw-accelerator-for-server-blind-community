// Rounded division: for nonnegative num and positive den, floor((num + den/2)/den), with ties up. Golden model: model/integer.py round_div for nonnegative numerators.
// One reciprocal per row: attention 2^46 / u25 (NW 47, DW 25), layer normalization 2^42 / u32 (NW 43, DW 32), and mean u46 / u10 (NW 46, DW 10). Parameterize the three width pairs.
// Restoring division produces one quotient bit per cycle (NW+1 cycles). Discarded option: two bits per cycle needs three subtractors and saves little for one division per row.
module round_div #(
    parameter int NW = 47,                  // Numerator width.
    parameter int DW = 25                   // Denominator width.
) (
    input  logic          clk,
    input  logic          rst,
    input  logic          start,
    input  logic [NW-1:0] num,
    input  logic [DW-1:0] den,              // Must be nonzero.
    output logic [NW:0]   q_q,
    output logic          done_q
);
    localparam int STEPS = NW + 1;
    logic [NW:0]   n_q;                     // Remaining dividend bits (num + den/2), shifted from the top.
    logic [DW-1:0] d_q;
    logic [DW:0]   r_q, r_next;
    logic [$clog2(STEPS+1)-1:0] left_q;
    logic          take;
    assign r_next = {r_q[DW-1:0], n_q[NW]};
    assign take = r_next >= {1'b0, d_q};
    always_ff @(posedge clk) begin
        if (start) begin
            n_q  <= (NW+1)'(num) + (NW+1)'(den >> 1);
            d_q  <= den;
            r_q  <= '0;
            q_q  <= '0;
        end else if (left_q != 0) begin
            n_q  <= n_q << 1;
            r_q  <= take ? r_next - {1'b0, d_q} : r_next;
            q_q  <= {q_q[NW-1:0], take};
        end
    end
    always_ff @(posedge clk)
        if (rst) begin left_q <= 0; done_q <= 0; end
        else begin
            left_q <= start ? ($clog2(STEPS+1))'(STEPS) : left_q != 0 ? left_q - 1'b1 : left_q;
            done_q <= left_q == 1;
        end
endmodule
