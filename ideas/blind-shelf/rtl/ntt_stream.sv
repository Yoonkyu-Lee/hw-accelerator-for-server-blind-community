// 흘림 변환: 계수가 클록마다 하나씩 자연 순서로 들어가고, model/ntt.py의 forward 출력 차례(배열 자리 차례)로 클록마다 하나씩 나온다.
// 정답은 forward. 단 11개(ntt_stage)를 잇는다. 다항식이 쉬지 않고 이어 들어와도 받고, 다항식 하나에 N 클록이다.
// 첫 계수에서 첫 출력까지 LAT = sum(T + BF_LAT + 1) = (N - 1) + 4 LOG_N 클록이다.
// 한계: 입력은 리셋 뒤 첫 클록부터 끊김 없이 들어온다고 믿는다. 쉬려면 0을 흘린다(그 출력은 버린다).
// 한계: sel은 줄을 켤 때 정해지는 값으로 본다. 흐르는 도중에 바꾸면 그때 단 안에 있던 다항식이 깨진다.
// 한계: 지연 줄과 회전 인자 메모리가 표준 배열이라 합성에서 플립플롭으로 풀릴 수 있다(합성 미확인).
module ntt_stream (
    input  logic        clk,
    input  logic        rst,          // 동기 리셋. 내린 다음 클록의 x가 첫 다항식의 계수 0이다
    input  logic        sel,          // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례)
    input  logic [27:0] x,            // 법보다 작다고 믿는다
    input  logic        tw_wr_en,     // 회전 인자 넣기: k = 1..N-1 자리에 psi^bitrev(k) mod q
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y,            // forward의 출력 차례로 클록마다 하나
    output logic        y_valid_q     // 리셋 뒤 LAT 클록부터 켜진다
);
    // 시험대가 N을 params.py와 대조한다.
    localparam int N = 2048;
    localparam int LOG_N = 11;
    localparam int LAT = (N - 1) + 4 * LOG_N;

    logic [27:0] link [0:LOG_N];
    logic [11:0] warm_q;

    assign link[0] = x;
    assign y = link[LOG_N];

    for (genvar s = 0; s < LOG_N; s++) begin : stage
        // 단 s의 간격은 N >> (s + 1), 첫 계수가 닿는 클록은 앞 단들의 지연 합 (N - 2T) + 4 s다.
        ntt_stage #(.T(N >> (s + 1)), .INV(0), .START((N - 2 * (N >> (s + 1))) + 4 * s)) st (.clk(clk), .rst(rst), .sel(sel), .x(link[s]), .tw_wr_en(tw_wr_en),
                               .tw_wr_addr(tw_wr_addr), .tw_wr_data(tw_wr_data), .y_q(link[s + 1]));
    end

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
