// Floor integer square root of a 64-bit nonnegative input, returning 32 bits. Golden model: math.isqrt as called by model/integer.py layer_norm.
// Determine one bit per cycle for 32 cycles. Discarded Newton iteration because it needs division and a correction step to match exact bits.
module isqrt (
    input  logic        clk,
    input  logic        rst,
    input  logic        start,
    input  logic [63:0] x,
    output logic [31:0] root,
    output logic        done_q
);
    logic [63:0] op_q, one_q;
    logic [64:0] res_q, trial;
    logic [5:0]  left_q;
    assign trial = res_q + {1'b0, one_q};
    always_ff @(posedge clk) begin
        if (start) begin
            op_q  <= x;
            res_q <= '0;
            one_q <= 64'd1 << 62;
        end else if (left_q != 0) begin
            if ({1'b0, op_q} >= trial) begin
                op_q  <= 64'({1'b0, op_q} - trial);
                res_q <= (res_q >> 1) + {1'b0, one_q};
            end else
                res_q <= res_q >> 1;
            one_q <= one_q >> 2;
        end
    end
    assign root = res_q[31:0];   // After 32 iterations res_q contains the root.
    always_ff @(posedge clk)
        if (rst) begin left_q <= 0; done_q <= 0; end
        else begin
            left_q <= start ? 6'd32 : left_q != 0 ? left_q - 6'd1 : left_q;
            done_q <= left_q == 1;
        end
endmodule
