// 정수 제곱근의 내림: 64비트 음 아닌 수 → 32비트. 정답 math.isqrt(model/integer.py의 layer_norm이 부른다).
// 자리마다 한 비트씩 정하는 방법으로 한 클록에 한 비트(32클록). 버린 안: 뉴턴 반복(나눗셈이 필요하고 비트를 맞추려면 고침 단계가 붙는다).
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
    assign root = res_q[31:0];   // 32번 뒤 res_q가 곧 제곱근이다
    always_ff @(posedge clk)
        if (rst) begin left_q <= 0; done_q <= 0; end
        else begin
            left_q <= start ? 6'd32 : left_q != 0 ? left_q - 6'd1 : left_q;
            done_q <= left_q == 1;
        end
endmodule
