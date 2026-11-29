// 변환 한 줄: 계수 메모리의 다항식 하나(N = 2048칸)를 제자리에서 앞 변환한다. 정답은 model/ntt.py의 forward(출력 순서까지).
// 가장 작은 고정형: 나비 하나(butterfly)가 단 11개를 차례로 돈다. 클록마다 나비 하나를 내고 그 결과는 다음 클록에 쓴다.
// 단을 넘을 때 빈 클록을 두지 않는다: 한 단의 마지막 나비는 (N-1-t, N-1)을, 다음 단의 첫 나비는 (0, t/2)를 만져 겹치지 않는다.
// 넣고 빼는 길: 주소가 있는 쓰기 한 길과 읽기 한 길(읽기는 한 클록 뒤). 넣는 쪽은 자연 순서, 빼면 비트 뒤집은 순서(forward의 출력 차례)다.
//   위 모듈이 저장 장치의 값을 세는 주소로 흘려 넣고, 곱하고 더하는 줄이 원하는 차례로 주소를 골라 빼 간다.
//   버린 대안: 주소 없이 자동으로 세는 흘림 길. 위 모듈도 언제 시작할지 세야 하므로 줄이는 것이 없고, 빼는 차례를 못 고른다.
// 회전 인자: 호스트가 켤 때 채우는 메모리(tw_wr_*). 값은 psi^bitrev(k) mod q이고 시험대가 params.PSI에서 만든 표로 채운다.
//   버린 대안: 생성기가 만든 상수 표. params.py에서 나온 숫자 4096개를 RTL 소스에 다시 적게 된다.
// 한계: 계수와 회전 인자 메모리가 표준 배열이고 읽기가 비동기라 합성에서 플립플롭으로 풀릴 수 있다(합성 미확인).
// 한계: 변환이 도는 동안의 쓰기와 start는 받지 않고 버린다(호스트 경계). 도는 동안 읽은 값은 뜻이 없다.
module ntt (
    input  logic        clk,
    input  logic        rst,         // 동기 리셋
    input  logic        sel,         // 법 고르기: 0이면 Q1, 1이면 Q2 (params.MODULI의 차례). start에서 읽는다
    input  logic        wr_en,       // 계수 넣기: coef[wr_addr] = wr_data. 값은 법보다 작다고 믿는다
    input  logic [10:0] wr_addr,
    input  logic [27:0] wr_data,
    input  logic [10:0] rd_addr,     // 계수 빼기: rd_data_q = coef[rd_addr] (한 클록 뒤)
    output logic [27:0] rd_data_q,
    input  logic        tw_wr_en,    // 회전 인자 넣기: tw[{법, k}] = psi^bitrev(k) mod q
    input  logic [11:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    input  logic        start,
    output logic        done_q       // 변환이 끝나 메모리에 다 쓰였다 (한 클록)
);
    // 시험대가 N을 params.py와 대조한다. 법 두 개는 butterfly가 갖고 그 시험대가 대조한다.
    localparam int N = 2048;
    localparam int LOG_N = 11;

    logic [27:0] coef [0:N-1];
    logic [27:0] tw [0:2*N-1];

    logic        run_q, wb_q, last_q, sel_q;
    logic [3:0]  stage_q;            // 0..LOG_N-1, 단 s에는 블록 2^s개, 나비 간격 t = N / 2^(s+1)
    logic [9:0]  k_q;                // 단 안의 나비 번호 0..N/2-1
    logic [10:0] lo, hi, wb_lo_q, wb_hi_q, t, blk, tw_k;
    logic [27:0] plus_q, minus_q;
    logic        idle;

    assign idle = !run_q && !wb_q;
    assign t    = 11'(1) << (4'(LOG_N - 1) - stage_q);
    assign blk  = 11'(k_q) >> (4'(LOG_N - 1) - stage_q);          // 블록 번호 i = k / t
    assign lo   = (blk << (4'(LOG_N) - stage_q)) | (11'(k_q) & (t - 11'd1));  // 2 i t + (k mod t)
    assign hi   = lo | t;
    assign tw_k = (11'(1) << stage_q) | blk;                        // forward의 bitrev(m + i)가 가리키는 자리 m + i

    butterfly bf (.clk(clk), .sel(sel_q), .u(coef[lo]), .v(coef[hi]), .w(tw[{sel_q, tw_k}]),
                  .plus_q(plus_q), .minus_q(minus_q));

    always_ff @(posedge clk) begin
        if (rst) begin
            run_q  <= 1'b0;
            wb_q   <= 1'b0;
            last_q <= 1'b0;
            done_q <= 1'b0;
        end else begin
            wb_q   <= run_q;
            last_q <= run_q && k_q == 10'(N / 2 - 1) && stage_q == 4'(LOG_N - 1);
            done_q <= last_q;
            if (start && idle) begin
                run_q   <= 1'b1;
                sel_q   <= sel;
                stage_q <= '0;
                k_q     <= '0;
            end else if (run_q) begin
                k_q <= k_q + 10'd1;
                if (k_q == 10'(N / 2 - 1)) begin
                    stage_q <= stage_q + 4'd1;
                    if (stage_q == 4'(LOG_N - 1)) run_q <= 1'b0;
                end
            end
        end
        wb_lo_q <= lo;
        wb_hi_q <= hi;
        if (wb_q) begin
            coef[wb_lo_q] <= plus_q;
            coef[wb_hi_q] <= minus_q;
        end else if (wr_en && idle) begin
            coef[wr_addr] <= wr_data;
        end
        if (tw_wr_en && idle) tw[tw_wr_addr] <= tw_wr_data;
        rd_data_q <= coef[rd_addr];
    end
endmodule
