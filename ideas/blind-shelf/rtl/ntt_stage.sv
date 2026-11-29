// 모듈별 시험 파일이 없다: 정답 함수(forward, inverse의 한 단)가 model/에 떼어 있지 않아 ntt_stream, intt_stream의 시험이 덮는다.
// 흘림 변환의 단 하나: 간격 T의 나비를 흐르는 계수에 건다. 정답은 model/ntt.py의 forward(INV = 0) 또는 inverse(INV = 1)의 한 바퀴.
// 들어오는 차례 그대로(배열의 자리 차례) 단을 지난 값이 나온다. 지연 T + BF_LAT + 1 클록.
// 두 방향은 나비만 다르다: 앞은 butterfly(Cooley-Tukey), 뒤는 butterfly_gs(Gentleman-Sande). 방향은 합성 때 정해져 길을 늘리지 않는다.
// 블록(2T칸)의 앞 절반은 지연 줄 fh에 넣었다가, 뒤 절반이 들어올 때 짝 u = fh, v = 지금 값으로 나비를 시작한다.
// 나비의 합은 바로 내고, 차는 지연 줄 mn에 T 클록 두었다가 다음 블록의 앞 절반 동안 낸다.
// 버린 대안: 두 줄을 하나(고전 SDF, T칸)로 합치기. 나비가 BF_LAT 클록 걸려 두 줄의 쓰임이 BF_LAT칸 겹치므로
//   주소를 따로 굴려야 한다. 지연 줄 메모리가 두 배(단마다 2T칸)인 대신 원형 버퍼 둘로 끝난다.
// 회전 인자: 블록 i(M = N / 2T개)에 w^bitrev(M + i), 앞은 w = psi, 뒤는 w = psi^-1. 호스트가 tw_wr로 k = M..2M-1 자리를 채운다
//   (model/ntt.py의 forward, inverse와 같은 표). START는 이 단에 첫 계수가 닿는 클록(리셋 뒤)이고 줄이 정해 준다.
module ntt_stage #(parameter int T = 1, parameter int INV = 0, parameter int START = 0) (
    input  logic        clk,
    input  logic        rst,          // 동기 리셋: 이 단의 자리 세기를 첫 계수가 닿는 때에 맞춘다
    input  logic        sel,          // 법 고르기. 줄을 켤 때 정해지는 값으로 본다
    input  logic [27:0] x,            // 클록마다 계수 하나
    input  logic        tw_wr_en,
    input  logic [10:0] tw_wr_addr,
    input  logic [27:0] tw_wr_data,
    output logic [27:0] y_q
);
    localparam int N = 2048;
    localparam int BF_LAT = 3;                        // butterfly의 입력에서 출력까지 클록
    localparam int M = N / (2 * T);                   // 이 단의 블록 수 = 회전 인자 수
    localparam int LOG_2T = $clog2(2 * T);

    logic [27:0] fh [0:T-1];
    logic [27:0] mn [0:T-1];
    logic [27:0] tw [0:M-1];
    logic [10:0] pos_q;                               // 들어오는 값의 다항식 안 자리
    logic [10:0] ptr_q;                               // 두 지연 줄의 같은 자리(0..T-1)
    logic [10:0] blk;
    logic [27:0] plus_q, minus_q;
    logic        tag_q [0:BF_LAT-1];                  // 나비 안을 지나는 값이 블록 뒤 절반에서 시작했는가

    assign blk = pos_q >> LOG_2T;                     // 블록 번호 i = pos / 2T

    if (INV == 0) begin : ct
        butterfly bf (.clk(clk), .sel(sel), .u(fh[ptr_q]), .v(x), .w(tw[blk]), .plus_q(plus_q), .minus_q(minus_q));
    end else begin : gs
        butterfly_gs bf (.clk(clk), .sel(sel), .u(fh[ptr_q]), .v(x), .w(tw[blk]), .plus_q(plus_q), .minus_q(minus_q));
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            pos_q <= 11'((N - START % N) % N);         // START 클록 뒤 0이 된다
            ptr_q <= '0;
        end else begin
            pos_q <= pos_q + 11'd1;
            ptr_q <= ptr_q == 11'(T - 1) ? 11'd0 : ptr_q + 11'd1;
        end
        tag_q[0] <= (pos_q & 11'(T)) != 11'd0;
        for (int k = 1; k < BF_LAT; k++) tag_q[k] <= tag_q[k - 1];
        fh[ptr_q] <= x;
        mn[ptr_q] <= minus_q;
        y_q <= tag_q[BF_LAT - 1] ? plus_q : mn[ptr_q];
        if (tw_wr_en && 12'(tw_wr_addr) >= 12'(M) && 12'(tw_wr_addr) < 12'(2 * M)) tw[tw_wr_addr - 11'(M)] <= tw_wr_data;
    end
endmodule
