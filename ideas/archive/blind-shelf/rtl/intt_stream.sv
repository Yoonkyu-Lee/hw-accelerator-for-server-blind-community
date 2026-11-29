// 흘림 뒤 변환: forward의 출력 차례(배열 자리 차례)로 계수가 클록마다 하나씩 들어가고, 자연 순서 계수가 클록마다 하나씩 나온다.
// 정답은 model/ntt.py의 inverse(N^-1을 곱한 값까지). 단 11개(ntt_stage, INV = 1, 간격 1부터 N/2까지)를 잇고 끝에 N^-1을 곱한다.
// 첫 계수에서 첫 출력까지 LAT = sum(T + BF_LAT + 1) + 2 = (N - 1) + 4 LOG_N + 2 클록이다(끝의 곱셈 한 단, 축약 한 단).
// 버린 대안: ntt_stream과 한 모듈에 두고 방향을 고르는 입력을 두기. 나비 앞에 고르는 길이 붙고 회전 인자 표가 둘이 되며,
//   한 줄은 한 번에 한 방향만 흘리므로 얻는 것이 없다. 단 모듈(ntt_stage)과 축약(reduce_q)만 함께 쓴다.
// 한계: ntt_stream과 같다(리셋 뒤 끊김 없는 입력, sel은 켤 때 정하는 값, 메모리는 플립플롭으로 풀릴 수 있다. 합성 미확인).
module intt_stream (
    input  logic        clk,
    input  logic        rst,          // 동기 리셋. 내린 다음 클록의 x가 첫 다항식의 0번 칸이다
    input  logic        sel,          // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례)
    input  logic [27:0] x,            // 법보다 작다고 믿는다
    input  logic        tw_wr_en,     // 회전 인자 넣기: k = 1..N-1 자리에 psi^-bitrev(k) mod q
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y_q,          // 자연 순서 계수, 클록마다 하나
    output logic        y_valid_q     // 리셋 뒤 LAT 클록부터 켜진다
);
    // 시험대가 N과 N^-1 둘을 params.py에서 계산한 값과 대조한다.
    localparam int N = 2048;
    localparam int LOG_N = 11;
    localparam int LAT = (N - 1) + 4 * LOG_N + 2;
    localparam logic [27:0] NINV1 = 28'd268238881;    // N^-1 mod Q1
    localparam logic [27:0] NINV2 = 28'd249439233;    // N^-1 mod Q2

    logic [27:0] link [0:LOG_N];
    logic [55:0] prod_q;
    logic [11:0] warm_q;

    assign link[0] = x;

    for (genvar s = 0; s < LOG_N; s++) begin : stage
        // 단 s의 간격은 1 << s, 첫 계수가 닿는 클록은 앞 단들의 지연 합 (2^s - 1) + 4 s다.
        ntt_stage #(.T(1 << s), .INV(1), .START(((1 << s) - 1) + 4 * s)) st (.clk(clk), .rst(rst), .sel(sel),
            .x(link[s]), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr), .tw_wr_data(tw_wr_data), .y_q(link[s + 1]));
    end

    always_ff @(posedge clk) prod_q <= link[LOG_N] * (sel ? NINV2 : NINV1);

    reduce_q red (.clk(clk), .sel(sel), .x(prod_q), .y_q(y_q));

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
