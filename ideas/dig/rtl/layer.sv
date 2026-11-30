// 층 하나: 토큰 L개의 s16 남김 X를 받아 ModernBERT 층 하나를 돌고 다음 층의 입력을 X 자리에 다시 쓴다. 정답 model/precision.py의 encode 안 층 하나(all16, 좁히지 않음).
// 차례: (주의 앞 정규화) → 질의·키·값 사상 → 회전 위치 → 헤드와 질의마다 점수·주의 → 출력 사상 → 남김 더하기 → 정규화 → 앞먹임 앞 사상 → GeGLU → 앞먹임 뒤 사상 → 남김 더하기.
// 메모리는 칩 밖의 넷이다(활성값, 가중치, 계수, 점수). 요청은 등록된 출력이고 읽은 값은 다음 클록에 온다. 크기와 주소는 계수 메모리 맨 앞의 상수 표(NHDR 낱말)에서 읽는다.
// 같은 RTL이 작은 시험 설정과 실제 설정(L 16, 폭 768, 앞먹임 1152)을 상수 표만 바꿔 돈다. 폭과 앞먹임은 64의 배수다.
// 사상은 출력 채널마다 가중치 한 줄을 row_q에 고정하고 토큰을 흘린다(결정 109). 내적 줄 P개(줄마다 곱 16개)가 이웃한 출력 채널 P개를 맡고,
// 같은 활성값 묶음을 P개 줄에 한 번에 준다(NVDLA의 방송 꼴): 활성값 읽기와 사상의 클록이 P분의 1이 된다. 주의 점수(질의 x 키)는 첫 줄이 낸다. 후보는 하나다.
// 가장 작은 고정형이라 단계마다 앞 단계가 다 끝난 뒤 시작하고 원소별 연산은 메모리를 거친다(줄여 낼 곳: 사상 사이의 겹침, 원소별 연산의 사상 출력 합치기).
// 토큰마다 밀기(결정 122, 상수 표의 DYN이 1일 때): 질의·키·값, 앞먹임 첫 사상, GeGLU 출력 사상의 입력 행마다 dyn_shift로 밀기를 정해 s8 행을 N8 자리에 쓰고,
// 그 사상은 s8 x s8 줄(AW 8) P개가 토큰의 밀기로 되밀어 낸다. 출력 사상과 주의 점수는 늘 s16 줄(AW 16)이다. DYN이 0이면 모든 사상이 s16(all16)이다.
// 알려진 한계: 채움 토큰은 호스트가 뺀다(유효한 토큰만 돈다). 국소 창의 반경 0은 전역 주의다.
module layer #(
    parameter  int P = 1,                   // 나란한 내적 줄 수. 1(줄 하나의 시험)과 16의 두 값. 출력 수는 P의 배수다
    localparam int NHDR = 39,               // 상수 표의 낱말 수(layer_vec.py의 HEADER와 같은 차례)
    localparam int ROWG = 72,               // 가중치 한 줄의 최대 묶음 수 = MODERN_INTERMEDIATE / 16
    localparam int MAXL = 512               // 토큰 수의 끝 = POSITIONS(토큰마다의 밀기를 담는다)
) (
    input  logic                clk,
    input  logic                rst,
    input  logic                start,
    output logic                done_q,
    output logic                ar_en,      // 활성값 읽기: ar_addr부터 s16 64개가 다음 클록에 온다. ar_len은 쓰는 원소 수(1, 16, 64)
    output logic [23:0]         ar_addr,
    output logic [6:0]          ar_len,
    output logic                ar_b8,      // 읽는 원소가 s8(N8 자리, 한 바이트씩)
    input  logic [1023:0]       ar_data,
    output logic                aw_en,      // 활성값 쓰기: aw_addr부터 s16 aw_len개(사상은 P개, 나머지는 하나)
    output logic [23:0]         aw_addr,
    output logic [6:0]          aw_len,
    output logic                aw_b8,
    output logic [16*P-1:0]     aw_data,
    output logic                wr_en,      // 가중치 읽기: 바이트 주소부터 s8 16개
    output logic [23:0]         wr_addr,
    input  logic [127:0]        wr_data,
    output logic                cr_en,      // 계수 읽기: 128비트 낱말 하나
    output logic [19:0]         cr_addr,
    input  logic [127:0]        cr_data,
    output logic                sr_en,      // 점수 읽기와 쓰기: s48 하나(줄 하나의 점수 버퍼)
    output logic [9:0]          sr_addr,
    input  logic signed [47:0]  sr_data,
    output logic                sw_en,
    output logic [9:0]          sw_addr,
    output logic signed [47:0]  sw_data
);
    // 상수 표의 낱말 번호
    localparam int HL = 0, HH = 1, HNH = 2, HI = 3, HR = 4, HNORM = 5;
    localparam int CQB = 6, CQM = 7, COB = 8, COM = 9, CIB = 10, CIM = 11, CMB = 12, CMM = 13;
    localparam int CN1 = 14, CE1 = 15, CN2 = 16, CE2 = 17, CGAIN = 18, CADD1 = 19, CADD2 = 20, CGATE = 21;
    localparam int CGELU = 22, CEXP = 23, CROPE = 24, WQKV = 25, WOUT = 26, WIN = 27, WMO = 28;
    localparam int AX = 29, AY = 30, AQKV = 31, ACTX = 32, AZ = 33, AX2 = 34, AU = 35, AG = 36, HDYN = 37, AN8 = 38;

    typedef enum logic [5:0] {
        U_IDLE, U_HDR, U_NEXT, U_SETUP, U_TABG, U_TABE,
        U_LCOEF, U_LROW, U_LRUN, U_LDRAIN,
        U_NEPS, U_NP1, U_NWAIT, U_NP2, U_NDRAIN,
        U_RREAD, U_RRUN, U_RDRAIN,
        U_AGAIN, U_AQ, U_AQK, U_ASC, U_AWV, U_AOUT,
        U_EMUL, U_EREAD, U_ERUN, U_EDRAIN, U_DP1, U_DWAIT, U_DP2, U_DDRAIN, U_FIN
    } sub_t;
    typedef enum logic [2:0] {K_LIN, K_NORM, K_ROPE, K_ATT, K_RES, K_GEGLU, K_DYN} kind_t;
    typedef enum logic [3:0] {A_NONE, A_LX, A_QROW, A_N1, A_N2, A_BUFA, A_BUFB, A_V, A_D1, A_D2} atag_t;
    typedef enum logic [3:0] {C_NONE, C_HDR, C_GELU, C_EXP, C_BIAS, C_MULT, C_EPS, C_GB, C_ROPE, C_GAIN, C_MA, C_MB, C_GATE} ctag_t;

    sub_t        sub_q;
    kind_t       kind_q;
    logic [3:0]  pass_q;
    logic [23:0] hdr_q [NHDR];
    logic [12:0] k_q;                       // 이 단계의 요청 번호
    logic [9:0]  t_q, i_q, lo_q, hi_q, n_q, sk_q, scnt_q;
    logic [11:0] j_q, ocnt_q;
    logic [10:0] e_q;
    logic [5:0]  sl_q, h_q;
    logic [23:0] src_q, src2_q, dst_q, arow_q, wrow_q, oaddr_q, rbase_q, sbase_q, qbase_q, klo_q, vlo_q, kaddr_q, vaddr_q, ctxb_q;
    logic [19:0] cba_q, cbb_q, ropet_q;
    logic [11:0] in_w_q, out_w_q, nout_q, width_q;
    logic [6:0]  groups_q, lin_n_q;

    // 요청에 붙인 꼬리표와 한 클록 뒤 응답의 꼬리표
    atag_t       areq_q, atag_q;
    ctag_t       creq_q, ctag_q;
    logic [12:0] aridx_q, aidx_q, cridx_q, cidx_q;
    logic [9:0]  artok_q, atok_q;           // 사상의 묶음이 어느 토큰의 것인지(그 토큰의 밀기)
    logic        dyn_q;                     // 이 사상이 s8 줄을 쓴다
    logic [3:0]  sh_q [MAXL];
    logic        arfirst_q, afirst_q, wreq_q, wtag_q, sreq_q, stag_q, srfirst_q, sfirst_q;
    logic [10:0] wridx_q, widx_q;         // 줄 x ROWG + 묶음
    logic [4:0]  pl_q;                      // 가중치를 싣는 줄
    logic [23:0] wline_q;

    // 상수 표에서 읽은 크기
    logic [9:0]  cL, cNH;
    logic [11:0] cH, cI;
    logic [9:0]  cR;
    assign cL  = hdr_q[HL][9:0];
    assign cH  = hdr_q[HH][11:0];
    assign cNH = hdr_q[HNH][9:0];
    assign cI  = hdr_q[HI][11:0];
    assign cR  = hdr_q[HR][9:0];

    // 연산 모듈
    logic [255:0] row_q [P*ROWG];           // 줄마다 가중치 한 줄(s8을 s16으로 부호 확장). 첫 줄의 앞 네 칸은 주의에서 질의 한 헤드(s16 64개)
    logic [1023:0] bufa_q, bufb_q;          // 원소별 연산의 두 입력 조각(64개씩)
    logic signed [47:0] bias_q [P];
    logic [39:0] mult_q [P];
    logic [30:0] eps_q, ma_q, mb_q;
    logic [31:0] gate_q;
    logic [24:0] gain_q;

    logic        lin_start;
    logic [P-1:0] lin_accv, lin_done;
    logic signed [47:0] lin_acc [P];
    logic [16*P-1:0] lin_y;
    assign lin_start = atag_q == A_LX && afirst_q;
    for (genvar p = 0; p < P; p++) begin : g_dot
        linear #(.AW(16)) dot (.clk(clk), .rst(rst), .start(lin_start && !dyn_q), .n({5'd0, lin_n_q}), .x(ar_data[255:0]), .shift(4'd0),
                               .w(row_q[p * ROWG + int'(aidx_q[6:0])]), .bias(kind_q == K_ATT ? 48'sd0 : bias_q[p]), .mult(mult_q[p]),
                               .acc_q(lin_acc[p]), .accv_q(lin_accv[p]), .y_q(lin_y[16*p +: 16]), .done_q(lin_done[p]));
    end

    // s8 줄: 활성값과 가중치는 16비트 칸의 아래 바이트다
    logic [127:0] x8;
    logic [P-1:0] lin8_done;
    logic [16*P-1:0] lin8_y;
    for (genvar l = 0; l < 16; l++) begin : g_x8
        assign x8[8*l +: 8] = ar_data[16*l +: 8];
    end
    for (genvar p = 0; p < P; p++) begin : g_dot8
        logic [255:0] wrow;
        logic [127:0] w8;
        logic signed [47:0] acc8;
        logic accv8;
        assign wrow = row_q[p * ROWG + int'(aidx_q[6:0])];
        for (genvar l = 0; l < 16; l++) begin : g_w8
            assign w8[8*l +: 8] = wrow[16*l +: 8];
        end
        linear #(.AW(8)) dot8 (.clk(clk), .rst(rst), .start(lin_start && dyn_q), .n({5'd0, lin_n_q}), .x(x8), .shift(sh_q[atok_q[8:0]]),
                               .w(w8), .bias(bias_q[p]), .mult(mult_q[p]),
                               .acc_q(acc8), .accv_q(accv8), .y_q(lin8_y[16*p +: 16]), .done_q(lin8_done[p]));
    end

    logic        ds_ready, ds_yv, ds_done;
    logic [3:0]  ds_shift;
    logic signed [7:0] ds_y;
    dyn_shift narrow (.clk(clk), .rst(rst), .start((atag_q == A_D1 || atag_q == A_D2) && afirst_q), .n(width_q[10:0]), .x(ar_data[15:0]),
                      .ready_q(ds_ready), .shift_q(ds_shift), .y_q(ds_y), .yv_q(ds_yv), .done_q(ds_done));

    logic        ln_ready, ln_yv, ln_done;
    logic signed [15:0] ln_y;
    layer_norm norm (.clk(clk), .rst(rst), .start((atag_q == A_N1 || atag_q == A_N2) && afirst_q), .n(cH[9:0]), .eps(eps_q),
                     .x(ar_data[15:0]), .gamma(cr_data[39:0]), .beta(cr_data[103:64]),
                     .ready_q(ln_ready), .y_q(ln_y), .yv_q(ln_yv), .done_q(ln_done));

    logic [5:0]  ri;
    logic signed [15:0] rot_y;
    assign ri = cidx_q[5:0];
    rotary rope (.clk(clk), .v(bufa_q[16*ri +: 16]), .w(bufa_q[16*(ri ^ 6'd32) +: 16]), .sine(cr_data[15:0]), .cosine(cr_data[79:64]),
                 .neg(!ri[5]), .y_q(rot_y));

    logic signed [15:0] ea, eb, res_y, glu_y;
    assign ea = bufa_q[16*k_q[5:0] +: 16];
    assign eb = bufb_q[16*k_q[5:0] +: 16];
    residual add (.clk(clk), .a(ea), .b(eb), .ma(ma_q), .mb(mb_q), .y_q(res_y));
    geglu glu (.clk(clk), .we(ctag_q == C_GELU), .waddr(cidx_q[10:0]), .wdata(cr_data[16:0]), .a(ea), .b(eb), .mult(gate_q), .y_q(glu_y));

    logic        wv_yv, wv_done;
    logic signed [15:0] wv_y;
    weighted_values mix (.clk(clk), .rst(rst), .start(stag_q && sfirst_q), .n(n_q), .gain(gain_q), .score(sr_data), .v(ar_data),
                         .we(ctag_q == C_EXP), .waddr(cidx_q), .wdata(cr_data[16:0]), .y_q(wv_y), .yv_q(wv_yv), .done_q(wv_done));

    // 원소별 연산에 넣은 원소의 표시(회전 위치와 남김은 2클록, GeGLU는 5클록 뒤에 나온다)
    logic        feed;
    logic [4:0]  ev_q;
    assign feed = (kind_q == K_ROPE && ctag_q == C_ROPE) || ((kind_q == K_RES || kind_q == K_GEGLU) && sub_q == U_ERUN);

    // 응답 받기
    always_ff @(posedge clk) begin
        atag_q <= areq_q; aidx_q <= aridx_q; afirst_q <= arfirst_q; atok_q <= artok_q;
        ctag_q <= creq_q; cidx_q <= cridx_q;
        wtag_q <= wreq_q; widx_q <= wridx_q;
        stag_q <= sreq_q; sfirst_q <= srfirst_q;
        if (ctag_q == C_HDR) hdr_q[cidx_q[5:0]] <= cr_data[23:0];
        if (ctag_q == C_BIAS) bias_q[cidx_q[4:0]] <= cr_data[47:0];
        if (ctag_q == C_MULT) mult_q[cidx_q[4:0]] <= cr_data[39:0];
        if (ctag_q == C_EPS) eps_q <= cr_data[30:0];
        if (ctag_q == C_GAIN) gain_q <= cr_data[24:0];
        if (ctag_q == C_MA) ma_q <= cr_data[30:0];
        if (ctag_q == C_MB) mb_q <= cr_data[30:0];
        if (ctag_q == C_GATE) gate_q <= cr_data[31:0];
        if (wtag_q)
            for (int l = 0; l < 16; l++) row_q[widx_q][16*l +: 16] <= {{8{wr_data[8*l+7]}}, wr_data[8*l +: 8]};
        if (atag_q == A_QROW) row_q[aidx_q[6:0]] <= ar_data[255:0];
        if (atag_q == A_BUFA) bufa_q <= ar_data;
        if (atag_q == A_BUFB) bufb_q <= ar_data;
    end

    // 쓰기: 단계의 종류에 따라 한 곳에서 나온 값을 oaddr_q부터 차례로 쓴다
    logic        wr_out;
    logic signed [15:0] out_y;
    assign wr_out = kind_q == K_LIN ? (dyn_q ? lin8_done[0] : lin_done[0]) : kind_q == K_DYN ? ds_yv : kind_q == K_NORM ? ln_yv : kind_q == K_ATT ? wv_yv
                  : kind_q == K_GEGLU ? ev_q[4] : ev_q[1];
    assign out_y  = kind_q == K_DYN ? 16'(ds_y) : kind_q == K_NORM ? ln_y : kind_q == K_ATT ? wv_y
                  : kind_q == K_GEGLU ? glu_y : kind_q == K_RES ? res_y : rot_y;

    // 창: 반경 0이면 전역
    logic        slide;
    assign slide = cR != 0 && i_q + 10'd1 > cR;   // 다음 질의에서 창의 앞이 한 칸 민다

    always_ff @(posedge clk) begin
        ar_en <= 1'b0; ar_b8 <= 1'b0; cr_en <= 1'b0; wr_en <= 1'b0; sr_en <= 1'b0; aw_en <= 1'b0; sw_en <= 1'b0;
        areq_q <= A_NONE; creq_q <= C_NONE; wreq_q <= 1'b0; sreq_q <= 1'b0; done_q <= 1'b0;
        ev_q <= {ev_q[3:0], feed};
        if (wr_out) begin
            aw_en <= 1'b1; aw_addr <= oaddr_q; ocnt_q <= ocnt_q + 12'd1;
            aw_len <= kind_q == K_LIN ? 7'(P) : 7'd1; aw_b8 <= kind_q == K_DYN;
            aw_data <= kind_q == K_LIN ? (dyn_q ? lin8_y : lin_y) : (16*P)'(out_y);
            oaddr_q <= oaddr_q + (kind_q == K_LIN ? 24'(out_w_q) : 24'd1);
        end
        if (kind_q == K_ATT && lin_accv[0]) begin
            sw_en <= 1'b1; sw_addr <= scnt_q; sw_data <= lin_acc[0]; scnt_q <= scnt_q + 10'd1;
        end
        if (rst) begin sub_q <= U_IDLE; kind_q <= K_LIN; ev_q <= 0; end
        else case (sub_q)
            U_IDLE: if (start) begin sub_q <= U_HDR; k_q <= 0; end
            U_HDR: begin
                cr_en <= 1'b1; cr_addr <= 20'(k_q); creq_q <= C_HDR; cridx_q <= k_q;
                if (k_q == 13'(NHDR - 1)) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= 0; end
                else k_q <= k_q + 13'd1;
            end
            U_NEXT:                          // 앞 단계의 마지막 응답이 닿을 때까지 두 클록 쉰다
                if (k_q == 13'd2) begin sub_q <= U_SETUP; k_q <= 0; end
                else k_q <= k_q + 13'd1;
            U_SETUP: begin
                k_q <= 0; t_q <= 0; j_q <= 0; ocnt_q <= 0;
                dyn_q <= 1'b0;
                case (pass_q)
                    4'd0: begin sub_q <= U_TABG; end
                    4'd1: if (hdr_q[HNORM][0]) begin kind_q <= K_NORM; src_q <= hdr_q[AX]; dst_q <= hdr_q[AY];
                                                     cba_q <= hdr_q[CN1][19:0]; cbb_q <= hdr_q[CE1][19:0]; sub_q <= U_NEPS; end
                          else pass_q <= 4'd2;
                    4'd2: if (hdr_q[HDYN][0]) begin kind_q <= K_DYN; width_q <= cH; sub_q <= U_DP1;
                                                    arow_q <= hdr_q[HNORM][0] ? hdr_q[AY] : hdr_q[AX]; oaddr_q <= hdr_q[AN8]; end
                          else pass_q <= 4'd3;
                    4'd3: begin kind_q <= K_LIN; dyn_q <= hdr_q[HDYN][0];
                                src_q <= hdr_q[HDYN][0] ? hdr_q[AN8] : hdr_q[HNORM][0] ? hdr_q[AY] : hdr_q[AX]; in_w_q <= cH; dst_q <= hdr_q[AQKV];
                                out_w_q <= 12'(3 * cH); nout_q <= 12'(3 * cH); wrow_q <= hdr_q[WQKV];
                                cba_q <= hdr_q[CQB][19:0]; cbb_q <= hdr_q[CQM][19:0]; sub_q <= U_LCOEF; end
                    4'd4: begin kind_q <= K_ROPE; rbase_q <= hdr_q[AQKV]; sbase_q <= hdr_q[AQKV]; ropet_q <= hdr_q[CROPE][19:0];
                                sl_q <= 0; sub_q <= U_RREAD; end
                    4'd5: begin kind_q <= K_ATT; h_q <= 0; lin_n_q <= 7'd4; sub_q <= U_AGAIN; end
                    4'd6: begin kind_q <= K_LIN; src_q <= hdr_q[ACTX]; in_w_q <= cH; dst_q <= hdr_q[AZ]; out_w_q <= cH; nout_q <= cH;
                                wrow_q <= hdr_q[WOUT]; cba_q <= hdr_q[COB][19:0]; cbb_q <= hdr_q[COM][19:0]; sub_q <= U_LCOEF; end
                    4'd7: begin kind_q <= K_RES; src_q <= hdr_q[AX]; src2_q <= hdr_q[AZ]; dst_q <= hdr_q[AX2]; width_q <= cH;
                                cba_q <= hdr_q[CADD1][19:0]; sub_q <= U_EMUL; end
                    4'd8: begin kind_q <= K_NORM; src_q <= hdr_q[AX2]; dst_q <= hdr_q[AY];
                                cba_q <= hdr_q[CN2][19:0]; cbb_q <= hdr_q[CE2][19:0]; sub_q <= U_NEPS; end
                    4'd9: if (hdr_q[HDYN][0]) begin kind_q <= K_DYN; width_q <= cH; sub_q <= U_DP1; arow_q <= hdr_q[AY]; oaddr_q <= hdr_q[AN8]; end
                          else pass_q <= 4'd10;
                    4'd10: begin kind_q <= K_LIN; dyn_q <= hdr_q[HDYN][0]; src_q <= hdr_q[HDYN][0] ? hdr_q[AN8] : hdr_q[AY]; in_w_q <= cH;
                                 dst_q <= hdr_q[AU]; out_w_q <= 12'(2 * cI); nout_q <= 12'(2 * cI); wrow_q <= hdr_q[WIN];
                                 cba_q <= hdr_q[CIB][19:0]; cbb_q <= hdr_q[CIM][19:0]; sub_q <= U_LCOEF; end
                    4'd11: begin kind_q <= K_GEGLU; src_q <= hdr_q[AU]; src2_q <= hdr_q[AU] + 24'(cI); dst_q <= hdr_q[AG]; width_q <= cI;
                                 cba_q <= hdr_q[CGATE][19:0]; sub_q <= U_EMUL; end
                    4'd12: if (hdr_q[HDYN][0]) begin kind_q <= K_DYN; width_q <= cI; sub_q <= U_DP1; arow_q <= hdr_q[AG]; oaddr_q <= hdr_q[AN8]; end
                           else pass_q <= 4'd13;
                    4'd13: begin kind_q <= K_LIN; dyn_q <= hdr_q[HDYN][0]; src_q <= hdr_q[HDYN][0] ? hdr_q[AN8] : hdr_q[AG]; in_w_q <= cI;
                                 dst_q <= hdr_q[AZ]; out_w_q <= cH; nout_q <= cH;
                                 wrow_q <= hdr_q[WMO]; cba_q <= hdr_q[CMB][19:0]; cbb_q <= hdr_q[CMM][19:0]; sub_q <= U_LCOEF; end
                    4'd14: begin kind_q <= K_RES; src_q <= hdr_q[AX2]; src2_q <= hdr_q[AZ]; dst_q <= hdr_q[AX]; width_q <= cH;
                                 cba_q <= hdr_q[CADD2][19:0]; sub_q <= U_EMUL; end
                    default: sub_q <= U_FIN;
                endcase
            end

            // 표 싣기: GELU 1025칸, 지수 4097칸
            U_TABG: begin
                cr_en <= 1'b1; cr_addr <= hdr_q[CGELU][19:0] + 20'(k_q); creq_q <= C_GELU; cridx_q <= k_q;
                if (k_q == 13'd1024) begin sub_q <= U_TABE; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_TABE: begin
                cr_en <= 1'b1; cr_addr <= hdr_q[CEXP][19:0] + 20'(k_q); creq_q <= C_EXP; cridx_q <= k_q;
                if (k_q == 13'd4096) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end else k_q <= k_q + 13'd1;
            end

            // 사상: 출력 채널 P개마다 편향과 배율 P쌍, 가중치 P줄을 읽고 토큰 L개를 흘린다
            U_LCOEF: begin
                cr_en <= 1'b1; cridx_q <= 13'(k_q % 13'(P));
                if (k_q < 13'(P)) begin cr_addr <= cba_q + 20'(j_q) + 20'(k_q); creq_q <= C_BIAS; end
                else begin cr_addr <= cbb_q + 20'(j_q) + 20'(k_q - 13'(P)); creq_q <= C_MULT; end
                if (k_q == 13'(2 * P - 1)) begin
                    k_q <= 0; pl_q <= 0; wline_q <= wrow_q; sub_q <= U_LROW;
                    groups_q <= 7'(in_w_q >> 4); lin_n_q <= 7'(in_w_q >> 4);
                end else k_q <= k_q + 13'd1;
            end
            U_LROW: begin
                wr_en <= 1'b1; wr_addr <= wline_q + {7'd0, k_q, 4'd0}; wreq_q <= 1'b1; wridx_q <= 11'(pl_q * ROWG) + 11'(k_q);
                if (k_q[6:0] == groups_q - 7'd1) begin
                    k_q <= 0; pl_q <= pl_q + 5'd1; wline_q <= wline_q + 24'(in_w_q);
                    if (pl_q == 5'(P - 1)) begin sub_q <= U_LRUN; t_q <= 0; arow_q <= src_q; oaddr_q <= dst_q + 24'(j_q); ocnt_q <= 0; end
                end else k_q <= k_q + 13'd1;
            end
            U_LRUN: begin
                ar_en <= 1'b1; ar_addr <= arow_q + {7'd0, k_q, 4'd0}; ar_len <= 7'd16; areq_q <= A_LX; aridx_q <= k_q; arfirst_q <= k_q == 0;
                ar_b8 <= dyn_q; artok_q <= t_q;
                if (k_q[6:0] == groups_q - 7'd1) begin
                    k_q <= 0; arow_q <= arow_q + 24'(in_w_q);
                    if (t_q == cL - 10'd1) sub_q <= U_LDRAIN; else t_q <= t_q + 10'd1;
                end else k_q <= k_q + 13'd1;
            end
            U_LDRAIN:
                if (ocnt_q == 12'(cL)) begin
                    if (j_q == nout_q - 12'(P)) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end
                    else begin j_q <= j_q + 12'(P); wrow_q <= wline_q; sub_q <= U_LCOEF; k_q <= 0; end
                end

            // 정규화: 토큰마다 행을 두 번 흘린다
            U_NEPS: begin
                cr_en <= 1'b1; cr_addr <= cbb_q; creq_q <= C_EPS;
                sub_q <= U_NP1; k_q <= 0; t_q <= 0; arow_q <= src_q; oaddr_q <= dst_q; ocnt_q <= 0;
            end
            U_NP1: begin
                ar_en <= 1'b1; ar_addr <= arow_q + 24'(k_q); ar_len <= 7'd1; areq_q <= A_N1; arfirst_q <= k_q == 0;
                if (k_q == 13'(cH) - 13'd1) begin sub_q <= U_NWAIT; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_NWAIT: if (ln_ready) sub_q <= U_NP2;
            U_NP2: begin
                ar_en <= 1'b1; ar_addr <= arow_q + 24'(k_q); ar_len <= 7'd1; areq_q <= A_N2; arfirst_q <= k_q == 0;
                cr_en <= 1'b1; cr_addr <= cba_q + 20'(k_q); creq_q <= C_GB;
                if (k_q == 13'(cH) - 13'd1) begin sub_q <= U_NDRAIN; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_NDRAIN:
                if (ocnt_q == cH) begin
                    ocnt_q <= 0;
                    if (t_q == cL - 10'd1) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end
                    else begin t_q <= t_q + 10'd1; arow_q <= arow_q + 24'(cH); sub_q <= U_NP1; end
                end

            // 회전 위치: 토큰마다 질의와 키의 헤드 조각(64개)을 읽어 제자리에 돌려 쓴다
            U_RREAD: begin
                ar_en <= 1'b1; ar_addr <= sbase_q; ar_len <= 7'd64; areq_q <= A_BUFA;
                oaddr_q <= sbase_q; ocnt_q <= 0; k_q <= 0; sub_q <= U_RRUN;
            end
            U_RRUN: begin
                cr_en <= 1'b1; cr_addr <= ropet_q + 20'(k_q[4:0]); creq_q <= C_ROPE; cridx_q <= k_q;
                if (k_q == 13'd63) sub_q <= U_RDRAIN; else k_q <= k_q + 13'd1;
            end
            U_RDRAIN:
                if (ocnt_q == 12'd64) begin
                    sub_q <= U_RREAD;
                    if (sl_q == 6'(2 * cNH - 1)) begin
                        sl_q <= 0;
                        if (t_q == cL - 10'd1) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end
                        else begin t_q <= t_q + 10'd1; rbase_q <= rbase_q + 24'(3 * cH); sbase_q <= rbase_q + 24'(3 * cH); ropet_q <= ropet_q + 20'd32; end
                    end else begin sl_q <= sl_q + 6'd1; sbase_q <= sbase_q + 24'd64; end
                end

            // 주의: 헤드마다, 질의마다 점수를 줄 버퍼에 쓰고, 두 번 흘려 문맥 64개를 낸다
            U_AGAIN: begin
                cr_en <= 1'b1; cr_addr <= hdr_q[CGAIN][19:0] + 20'(h_q); creq_q <= C_GAIN;
                i_q <= 0; lo_q <= 0; hi_q <= (cR == 0 || cR + 10'd1 > cL) ? cL : cR + 10'd1;
                qbase_q <= hdr_q[AQKV] + 24'({h_q, 6'd0}); klo_q <= hdr_q[AQKV] + 24'(cH) + 24'({h_q, 6'd0});
                vlo_q <= hdr_q[AQKV] + 24'(2 * cH) + 24'({h_q, 6'd0}); ctxb_q <= hdr_q[ACTX] + 24'({h_q, 6'd0});
                k_q <= 0; sub_q <= U_AQ;
            end
            U_AQ: begin
                ar_en <= 1'b1; ar_addr <= qbase_q + 24'({k_q[1:0], 4'd0}); ar_len <= 7'd16; areq_q <= A_QROW; aridx_q <= k_q;
                if (k_q == 13'd3) begin sub_q <= U_AQK; k_q <= 0; kaddr_q <= klo_q; scnt_q <= 0; n_q <= hi_q - lo_q; sk_q <= 0; end
                else k_q <= k_q + 13'd1;
            end
            U_AQK: begin
                ar_en <= 1'b1; ar_addr <= kaddr_q + 24'({k_q[1:0], 4'd0}); ar_len <= 7'd16; areq_q <= A_LX; aridx_q <= k_q; arfirst_q <= k_q == 0;
                if (k_q == 13'd3) begin
                    k_q <= 0; kaddr_q <= kaddr_q + 24'(3 * cH);
                    if (sk_q == n_q - 10'd1) sub_q <= U_ASC; else sk_q <= sk_q + 10'd1;
                end else k_q <= k_q + 13'd1;
            end
            U_ASC: if (scnt_q == n_q) begin sub_q <= U_AWV; e_q <= 0; sk_q <= 0; vaddr_q <= vlo_q; oaddr_q <= ctxb_q; ocnt_q <= 0; end
            U_AWV: begin
                // 첫 흘림 e < n, 둘째 흘림 n <= e < 2n. 값 행은 그 점수보다 5클록 늦게 닿도록 e = n + 5 + 키에서 읽는다.
                if (e_q < 11'(2 * n_q)) begin
                    sr_en <= 1'b1; sr_addr <= sk_q; sreq_q <= 1'b1; srfirst_q <= e_q == 0;
                    sk_q <= sk_q + 10'd1 == n_q ? 10'd0 : sk_q + 10'd1;
                end
                if (e_q >= 11'(n_q) + 11'd5) begin
                    ar_en <= 1'b1; ar_addr <= vaddr_q; ar_len <= 7'd64; areq_q <= A_V; vaddr_q <= vaddr_q + 24'(3 * cH);
                end
                if (e_q == 11'(2 * n_q) + 11'd4) sub_q <= U_AOUT; else e_q <= e_q + 11'd1;
            end
            U_AOUT:
                if (ocnt_q == 12'd64) begin
                    if (i_q == cL - 10'd1) begin
                        if (h_q == 6'(cNH - 1)) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end
                        else begin h_q <= h_q + 6'd1; sub_q <= U_AGAIN; end
                    end else begin
                        i_q <= i_q + 10'd1; qbase_q <= qbase_q + 24'(3 * cH); ctxb_q <= ctxb_q + 24'(cH);
                        if (slide) begin lo_q <= lo_q + 10'd1; klo_q <= klo_q + 24'(3 * cH); vlo_q <= vlo_q + 24'(3 * cH); end
                        if (cR != 0 && hi_q < cL) hi_q <= hi_q + 10'd1;
                        k_q <= 0; sub_q <= U_AQ;
                    end
                end

            // 원소별(남김 더하기, GeGLU): 배율을 읽고, 토큰마다 64개 조각 둘을 읽어 하나씩 넣는다
            U_EMUL: begin
                cr_en <= 1'b1; cr_addr <= cba_q + 20'(k_q);
                creq_q <= kind_q == K_GEGLU ? C_GATE : k_q == 0 ? C_MA : C_MB;
                if (kind_q == K_GEGLU || k_q == 13'd1) begin
                    sub_q <= U_EREAD; k_q <= 0; t_q <= 0; j_q <= 0; arow_q <= src_q; rbase_q <= src2_q; oaddr_q <= dst_q;
                end else k_q <= k_q + 13'd1;
            end
            U_EREAD: begin                   // 0: 첫 조각, 1: 둘째 조각, 2·3: 둘째 조각이 버퍼에 닿기를 기다린다
                if (k_q == 0) begin ar_en <= 1'b1; ar_addr <= arow_q; ar_len <= 7'd64; areq_q <= A_BUFA; end
                if (k_q == 1) begin ar_en <= 1'b1; ar_addr <= rbase_q; ar_len <= 7'd64; areq_q <= A_BUFB; end
                if (k_q == 13'd3) begin sub_q <= U_ERUN; k_q <= 0; ocnt_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_ERUN: if (k_q == 13'd63) begin sub_q <= U_EDRAIN; k_q <= 0; end else k_q <= k_q + 13'd1;
            U_EDRAIN:
                if (ocnt_q == 12'd64) begin
                    sub_q <= U_EREAD; k_q <= 0;
                    if (j_q == (width_q >> 6) - 12'd1) begin
                        j_q <= 0;
                        // GeGLU는 한 토큰의 행이 두 절반(폭 2I)이라 행 끝에서 반 행을 건넌다
                        arow_q <= arow_q + 24'd64 + (kind_q == K_GEGLU ? 24'(cI) : 24'd0);
                        rbase_q <= rbase_q + 24'd64 + (kind_q == K_GEGLU ? 24'(cI) : 24'd0);
                        if (t_q == cL - 10'd1) begin sub_q <= U_NEXT; pass_q <= pass_q + 4'd1; end
                        else t_q <= t_q + 10'd1;
                    end else begin j_q <= j_q + 12'd1; arow_q <= arow_q + 24'd64; rbase_q <= rbase_q + 24'd64; end
                end

            // 토큰마다 밀기: 행을 두 번 흘려 밀기를 sh_q에 담고 s8 행을 N8 자리에 쓴다
            U_DP1: begin
                ar_en <= 1'b1; ar_addr <= arow_q + 24'(k_q); ar_len <= 7'd1; areq_q <= A_D1; arfirst_q <= k_q == 0;
                if (k_q == 13'(width_q) - 13'd1) begin sub_q <= U_DWAIT; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_DWAIT: if (ds_ready) begin sh_q[t_q[8:0]] <= ds_shift; sub_q <= U_DP2; end
            U_DP2: begin
                ar_en <= 1'b1; ar_addr <= arow_q + 24'(k_q); ar_len <= 7'd1; areq_q <= A_D2; arfirst_q <= k_q == 0;
                if (k_q == 13'(width_q) - 13'd1) begin sub_q <= U_DDRAIN; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_DDRAIN:
                if (ocnt_q == width_q) begin
                    ocnt_q <= 0;
                    if (t_q == cL - 10'd1) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end
                    else begin t_q <= t_q + 10'd1; arow_q <= arow_q + 24'(width_q); sub_q <= U_DP1; end
                end

            U_FIN: begin done_q <= 1'b1; sub_q <= U_IDLE; end
            default: sub_q <= U_IDLE;
        endcase
    end
endmodule
