// 반올림 나눗셈: 음 아닌 분자 num, 양수 분모 den → (num + den/2)/den의 내림(절반은 올림). 정답 model/integer.py의 round_div(분자가 음이 아닐 때).
// 줄마다 역수 한 번에 쓴다: 주의는 2^46 ÷ u25(NW 47, DW 25), 층 정규화는 2^42 ÷ u32(NW 43, DW 32), 평균은 u46 ÷ u10(NW 46, DW 10). 실제 값이 셋이라 폭을 매개변수로 둔다.
// 되돌림 나눗셈으로 한 클록에 몫 한 비트를 낸다(NW+1클록). 버린 안: 한 클록에 두 비트(뺄셈기 셋, 줄마다 한 번이라 시간 몫이 작다).
module round_div #(
    parameter int NW = 47,                  // 분자 폭
    parameter int DW = 25                   // 분모 폭
) (
    input  logic          clk,
    input  logic          rst,
    input  logic          start,
    input  logic [NW-1:0] num,
    input  logic [DW-1:0] den,              // 0이 아니어야 한다
    output logic [NW:0]   q_q,
    output logic          done_q
);
    localparam int STEPS = NW + 1;
    logic [NW:0]   n_q;                     // 남은 피제수 비트(num + den/2, 위에서부터 민다)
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
