// 표 찾기: s8 입력을 256칸 s8 표(GELU 또는 tanh)로 바꾼다. 정답 model/integer.py의 activation(gelu, tanh).
// 표는 호스트가 칸마다 써 넣는다(activation_table이 배율을 담아 만든 값). 클록마다 PORTS개를 찾고 한 클록 뒤에 낸다.
// 표를 읽기 포트마다 복사하는 안은 버렸다: 칸이 256개뿐이라 한 벌에 읽기 다중화기를 PORTS개 다는 쪽이 작다.
module activation #(
    localparam int PORTS = 16               // 한 클록에 찾는 값의 수
) (
    input  logic                 clk,
    input  logic                 we,
    input  logic [7:0]           waddr,     // 입력 + 128
    input  logic signed [7:0]    wdata,
    input  logic [PORTS*8-1:0]   x,         // s8 입력 PORTS개
    output logic [PORTS*8-1:0]   y_q        // s8 출력 PORTS개
);
    logic signed [7:0] table_q [256];

    always_ff @(posedge clk) begin
        if (we) table_q[waddr] <= wdata;
        for (int j = 0; j < PORTS; j++)
            y_q[8*j +: 8] <= table_q[x[8*j +: 8] ^ 8'h80];   // s8 v의 주소 v + 128은 부호 비트를 뒤집은 것이다
    end
endmodule
