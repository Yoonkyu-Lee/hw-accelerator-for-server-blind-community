// 토큰마다 밀기: s16 행 하나의 최대 절댓값을 훑어 그 행을 s8에 담는 가장 작은 밀기(0~9)를 정하고, 행을 그만큼 밀어 s8로 낸다(절반은 0에서 멀어지게).
// 정답 model/precision.py의 dynamic_activation. 밀기 폭은 사상(linear AW 8)이 내적 뒤에 되민다.
// 차례: start가 든 클록부터 n클록 동안 행을 받아 최대 절댓값을 쌓고, 한 클록 뒤 shift_q와 ready_q가 선다. ready_q가 오르면 호스트가 다시 start와 함께
// 같은 행을 n클록 동안 주고, 원소마다 한 클록 뒤에 yv_q와 함께 s8이 나온다. 마지막 원소와 함께 done_q. 행은 칩 안에 쌓지 않고 두 번 흘린다(행 기억을 두지 않으려는 것).
module dyn_shift (
    input  logic               clk,
    input  logic               rst,
    input  logic               start,
    input  logic [10:0]        n,           // 행의 폭, 1..1152(앞먹임 GeGLU 출력이 가장 넓다), 첫 start와 함께
    input  logic signed [15:0] x,
    output logic               ready_q,
    output logic [3:0]         shift_q,
    output logic signed [7:0]  y_q,
    output logic               yv_q,
    output logic               done_q
);
    localparam int ACT = 7;                 // ACT_MAX의 비트 수(127)

    typedef enum logic [2:0] {IDLE, SCAN, CALC, WAIT, OUT} phase_t;
    phase_t      phase_q;
    logic [10:0] n_q, left_q;
    logic [15:0] mag, peak_q;               // |x| <= 32768
    assign mag = x[15] ? 16'(-x) : 16'(x);

    // 밀기 = max(0, 비트 수 - 7), 그래도 127 << 밀기를 넘으면 하나 더
    logic [4:0]  bits;
    logic [3:0]  base;
    always_comb begin
        bits = 5'd0;
        for (int b = 0; b < 16; b++) if (peak_q[b]) bits = 5'(b + 1);
    end
    assign base = bits > 5'(ACT) ? 4'(bits - 5'(ACT)) : 4'd0;

    // 둘째 흘림: (|x| + 2^(s-1)) >> s, 부호를 되돌린다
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
