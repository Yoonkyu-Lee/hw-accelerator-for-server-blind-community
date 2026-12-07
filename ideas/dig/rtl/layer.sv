// Run one ModernBERT layer on the s16 residual X for L tokens and write the next layer's input back to X. Golden model: one layer in model/precision.py encode (all16, no narrowing).
// Order: optional pre-attention normalization, QKV projection, RoPE, scores and attention per head and query, output projection, residual add, normalization, FFN input projection, GeGLU, FFN output projection, residual add.
// Four off-chip memories hold activations, weights, coefficients, and scores. Registered requests return data one cycle later. Dimensions and addresses are in the first NHDR coefficient words.
// The same RTL runs the small test and real configuration (L 16, width 768, FFN 1152) by changing only the header. Both widths are multiples of 64.
// For projection, hold one weight row per output channel in row_q and stream tokens (decision 109). P dot-product lanes, with 16 products each, handle P adjacent output channels.
// Broadcast the same activation block to all P lanes as in NVDLA. Activation reads and projection cycles fall by a factor of P. Lane 0 computes Q × K scores. Process one candidate.
// In this smallest fixed design each phase waits for the last one and elementwise operations go through memory. Future savings could come from overlapping projections and fusing elementwise work with projection output.
// Per-token shift (decision 122, DYN=1 in the header): dyn_shift picks a shift per row before QKV, the first FFN projection, and the GeGLU output projection. Write the s8 row to N8.
// P s8 × s8 lanes (AW 8) restore the per-token shift. The attention output projection and attention scores always use s16 lanes (AW 16). DYN=0 uses all16 for every projection.
// Known limits: the host removes padding tokens. Local window radius 0 selects global attention.
module layer #(
    parameter  int P = 1,                   // Parallel dot-product lanes: 1 (single-lane test) or 16. Output count is a multiple of P.
    localparam int NHDR = 39,               // Header word count, in layer_vec.py HEADER order.
    localparam int ROWG = 72,               // Maximum weight blocks per row = MODERN_INTERMEDIATE / 16.
    localparam int MAXL = 512               // Maximum tokens = POSITIONS. Store one shift per token.
) (
    input  logic                clk,
    input  logic                rst,
    input  logic                start,
    output logic                done_q,
    output logic                ar_en,      // Activation read: 64 s16 values from ar_addr return next cycle. ar_len is the used count (1, 16, or 64).
    output logic [23:0]         ar_addr,
    output logic [6:0]          ar_len,
    output logic                ar_b8,      // Read s8 elements from N8, one byte each.
    input  logic [1023:0]       ar_data,
    output logic                aw_en,      // Activation write: aw_len s16 values from aw_addr (P for projection, one otherwise).
    output logic [23:0]         aw_addr,
    output logic [6:0]          aw_len,
    output logic                aw_b8,
    output logic [16*P-1:0]     aw_data,
    output logic                wr_en,      // Weight read: 16 s8 values from a byte address.
    output logic [23:0]         wr_addr,
    input  logic [127:0]        wr_data,
    output logic                cr_en,      // Coefficient read: one 128-bit word.
    output logic [19:0]         cr_addr,
    input  logic [127:0]        cr_data,
    output logic                sr_en,      // Score read and write: one s48 value in the row score buffer.
    output logic [9:0]          sr_addr,
    input  logic signed [47:0]  sr_data,
    output logic                sw_en,
    output logic [9:0]          sw_addr,
    output logic signed [47:0]  sw_data
);
    // Header word indices.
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
    logic [12:0] k_q;                       // Request index within the current phase.
    logic [9:0]  t_q, i_q, lo_q, hi_q, n_q, sk_q, scnt_q;
    logic [11:0] j_q, ocnt_q;
    logic [10:0] e_q;
    logic [5:0]  sl_q, h_q;
    logic [23:0] src_q, src2_q, dst_q, arow_q, wrow_q, oaddr_q, rbase_q, sbase_q, qbase_q, klo_q, vlo_q, kaddr_q, vaddr_q, ctxb_q;
    logic [19:0] cba_q, cbb_q, ropet_q;
    logic [11:0] in_w_q, out_w_q, nout_q, width_q;
    logic [6:0]  groups_q, lin_n_q;

    // Request tags and the corresponding one-cycle response tags.
    atag_t       areq_q, atag_q;
    ctag_t       creq_q, ctag_q;
    logic [12:0] aridx_q, aidx_q, cridx_q, cidx_q;
    logic [9:0]  artok_q, atok_q;           // Projection chunk's token index, for that token's shift.
    logic        dyn_q;                     // This projection uses s8 lanes.
    logic [3:0]  sh_q [MAXL];
    logic        arfirst_q, afirst_q, wreq_q, wtag_q, sreq_q, stag_q, srfirst_q, sfirst_q;
    logic [10:0] wridx_q, widx_q;         // lane × ROWG + block.
    logic [4:0]  pl_q;                      // Lane receiving weights.
    logic [23:0] wline_q;

    // Dimensions read from the header.
    logic [9:0]  cL, cNH;
    logic [11:0] cH, cI;
    logic [9:0]  cR;
    assign cL  = hdr_q[HL][9:0];
    assign cH  = hdr_q[HH][11:0];
    assign cNH = hdr_q[HNH][9:0];
    assign cI  = hdr_q[HI][11:0];
    assign cR  = hdr_q[HR][9:0];

    // Compute modules.
    logic [255:0] row_q [P*ROWG];           // One sign-extended s8 weight row per lane. The first four blocks of lane 0 hold one query head (64 s16) during attention.
    logic [1023:0] bufa_q, bufb_q;          // Two 64-value chunks for elementwise operations.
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

    // s8 lanes use the low byte of each 16-bit activation and weight slot.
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

    // Track valid elementwise inputs. RoPE and residuals take 2 cycles, and GeGLU takes 5.
    logic        feed;
    logic [4:0]  ev_q;
    assign feed = (kind_q == K_ROPE && ctag_q == C_ROPE) || ((kind_q == K_RES || kind_q == K_GEGLU) && sub_q == U_ERUN);

    // Receive responses.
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

    // Select the phase output and write sequentially from oaddr_q.
    logic        wr_out;
    logic signed [15:0] out_y;
    assign wr_out = kind_q == K_LIN ? (dyn_q ? lin8_done[0] : lin_done[0]) : kind_q == K_DYN ? ds_yv : kind_q == K_NORM ? ln_yv : kind_q == K_ATT ? wv_yv
                  : kind_q == K_GEGLU ? ev_q[4] : ev_q[1];
    assign out_y  = kind_q == K_DYN ? 16'(ds_y) : kind_q == K_NORM ? ln_y : kind_q == K_ATT ? wv_y
                  : kind_q == K_GEGLU ? glu_y : kind_q == K_RES ? res_y : rot_y;

    // Window radius 0 selects global attention.
    logic        slide;
    assign slide = cR != 0 && i_q + 10'd1 > cR;   // Advance the leading edge by one for the next query.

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
            U_NEXT:                          // Wait two cycles for the previous phase's last response.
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

            // Load 1025 GELU entries and 4097 exponent entries.
            U_TABG: begin
                cr_en <= 1'b1; cr_addr <= hdr_q[CGELU][19:0] + 20'(k_q); creq_q <= C_GELU; cridx_q <= k_q;
                if (k_q == 13'd1024) begin sub_q <= U_TABE; k_q <= 0; end else k_q <= k_q + 13'd1;
            end
            U_TABE: begin
                cr_en <= 1'b1; cr_addr <= hdr_q[CEXP][19:0] + 20'(k_q); creq_q <= C_EXP; cridx_q <= k_q;
                if (k_q == 13'd4096) begin sub_q <= U_NEXT; k_q <= 0; pass_q <= pass_q + 4'd1; end else k_q <= k_q + 13'd1;
            end

            // For every P output channels, read P bias/scale pairs and P weight rows, then stream L tokens.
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

            // Stream each token row twice for normalization.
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

            // Read each 64-value query and key head slice, rotate, and write back in place.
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

            // For each head and query, buffer scores and stream them twice to produce 64 context values.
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
                // Pass 1 is e < n. Pass 2 is n <= e < 2n. Read the value row at e = n + 5 + key so it arrives 5 cycles after its score.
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

            // For residual adds and GeGLU, read scales and two 64-value chunks per token, then feed one element at a time.
            U_EMUL: begin
                cr_en <= 1'b1; cr_addr <= cba_q + 20'(k_q);
                creq_q <= ctag_t'(kind_q == K_GEGLU ? C_GATE : k_q == 0 ? C_MA : C_MB);
                if (kind_q == K_GEGLU || k_q == 13'd1) begin
                    sub_q <= U_EREAD; k_q <= 0; t_q <= 0; j_q <= 0; arow_q <= src_q; rbase_q <= src2_q; oaddr_q <= dst_q;
                end else k_q <= k_q + 13'd1;
            end
            U_EREAD: begin                   // 0: first chunk. 1: second chunk. 2–3: wait for the second chunk to reach its buffer.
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
                        // A GeGLU row has two halves (width 2I). Skip one half at the row boundary.
                        arow_q <= arow_q + 24'd64 + (kind_q == K_GEGLU ? 24'(cI) : 24'd0);
                        rbase_q <= rbase_q + 24'd64 + (kind_q == K_GEGLU ? 24'(cI) : 24'd0);
                        if (t_q == cL - 10'd1) begin sub_q <= U_NEXT; pass_q <= pass_q + 4'd1; end
                        else t_q <= t_q + 10'd1;
                    end else begin j_q <= j_q + 12'd1; arow_q <= arow_q + 24'd64; rbase_q <= rbase_q + 24'd64; end
                end

            // Stream the row twice, store its shift in sh_q, and write the s8 row to N8.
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
