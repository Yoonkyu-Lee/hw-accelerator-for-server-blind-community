// Per-token shift: scan an s16 row's maximum magnitude, find its smallest shift to s8 (0–9), and shift the row with ties away from zero.
// Golden model: model/precision.py dynamic_activation. The projection (linear AW 8) shifts the dot product back.
// Receive n values from start and accumulate the maximum magnitude. shift_q and ready_q assert one cycle later. The host then pulses start again and
// streams the same n values. Each s8 output follows one cycle later with yv_q. done_q marks the last. Two passes avoid on-chip row storage.
module dyn_shift (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [10:0]        n,           // Row width 1..1152 (GeGLU output is widest), supplied with the first start.
    input  logic signed [15:0] x,
    output logic               ready_q,
    output logic [3:0]         shift_q,
    output logic signed [7:0]  y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int ACT = 7;                 // Bit width of ACT_MAX (127).

    typedef enum logic [2:0] {IDLE, SCAN, CALC, WAIT, OUT} phase_t;
    phase_t      phase_q;
    logic [10:0] n_q, left_q;
    logic [15:0] mag, peak_q;               // |x| <= 32768
    assign mag = x[15] ? 16'(-x) : 16'(x);

    // Shift = max(0, bit count - 7). Add one if the magnitude still exceeds 127 << shift.
    logic [4:0]  bits;
    logic [3:0]  base;
    always_comb begin
        bits = 5'd0;
        for (int b = 0; b < 16; b++) if (peak_q[b]) bits = 5'(b + 1);
    end
    assign base = bits > 5'(ACT) ? 4'(bits - 5'(ACT)) : 4'd0;

    // Second pass: (|x| + 2^(s-1)) >> s, then restore the sign.
    logic [16:0] half, rounded;
    assign half    = shift_q == 0 ? 17'd0 : 17'd1 << (shift_q - 4'd1);
    assign rounded = (17'(mag) + half) >> shift_q;

    always_ff @(posedge clk) begin
        if ((phase_q == IDLE && start) || phase_q == SCAN)
            peak_q <= (phase_q == IDLE || mag > peak_q) ? mag : peak_q;
        if (phase_q == CALC) shift_q <= base + 4'(32'(peak_q) > (127 << base));
        y_q <= x[15] ? 8'(-rounded) : 8'(rounded);
    end

    always_ff @(posedge clk)
        if (rst) begin phase_q <= IDLE; left_q <= 0; n_q <= 0; ready_q <= 0; yv_q <= 0; done_q <= 0; end
        else begin
            yv_q   <= (phase_q == WAIT && start) || phase_q == OUT;
            done_q <= (phase_q == WAIT && start && n_q == 11'd1) || (phase_q == OUT && left_q == 0);
            case (phase_q)
                IDLE: if (start) begin
                          n_q <= n;
                          if (n == 11'd1) phase_q <= CALC; else begin phase_q <= SCAN; left_q <= n - 11'd2; end
                      end
                SCAN: if (left_q == 0) phase_q <= CALC; else left_q <= left_q - 11'd1;
                CALC: begin phase_q <= WAIT; ready_q <= 1'b1; end
                WAIT: if (start) begin
                          ready_q <= 1'b0;
                          if (n_q == 11'd1) phase_q <= IDLE; else begin phase_q <= OUT; left_q <= n_q - 11'd2; end
                      end
                OUT:  if (left_q == 0) phase_q <= IDLE; else left_q <= left_q - 11'd1;
                default: phase_q <= IDLE;
            endcase
        end
endmodule
