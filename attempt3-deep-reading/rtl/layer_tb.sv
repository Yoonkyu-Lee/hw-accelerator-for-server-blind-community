// Test layer with behavioral off-chip memory. P=1 and P=16 share memory and run in turn. The idle instance makes no requests.
// Fill activation, weight, and coefficient memory for each case. Pulse start and compare all activations after done with layer_vec.py. +only16 runs P=16 only.
// Count cycles per phase (pass_q).
// Known limit: AMAX (2^18 activation elements) fits only up to the real L=16 configuration. L=256 needs more (8LH + 3LI + N8 ≈ 2.6M elements).
// Count reads, writes, and bytes for weights, coefficients (header, coefficients, tables), activations, and partial sums (scores). Count layer cycles. Output is in English.
module layer_tb;
    localparam int AMAX = 1 << 18, WMAX = 1 << 19, CMAX = 1 << 15, SMAX = 1 << 10, SEGMAX = 32;
    logic [63:0]  head [0:4];
    logic [63:0]  info [0:9];
    logic [15:0]  amem [0:AMAX-1];
    logic [15:0]  want [0:AMAX-1];
    logic [127:0] wmem [0:WMAX-1];
    logic [127:0] cmem [0:CMAX-1];
    logic [47:0]  smem [0:SMAX-1];
    logic [63:0]  seg  [0:4*SEGMAX-1];

    logic         clk = 1'b0, rst = 1'b1, start1 = 1'b0, start16 = 1'b0;
    logic         done_q, ar_en, aw_en, wr_en, cr_en, sr_en, sw_en;
    logic [23:0]  ar_addr, aw_addr, wr_addr;
    logic [6:0]   ar_len, aw_len;
    logic         ar_b8, aw_b8, r1b8, w1b8, r16b8, w16b8;
    logic [19:0]  cr_addr;
    logic [9:0]   sr_addr, sw_addr;
    logic [1023:0] ar_data;
    logic [127:0] wr_data, cr_data;
    logic [255:0] aw_data;
    logic signed [47:0] sr_data, sw_data;
    // Per-instance requests. OR them since the idle instance drives zeros.
    logic         d1, a1e, a1w, w1e, c1e, s1e, s1w, d16, a16e, a16w, w16e, c16e, s16e, s16w;
    logic [23:0]  a1a, a1wa, w1a, a16a, a16wa, w16a;
    logic [6:0]   a1l, a1wl, a16l, a16wl;
    logic [19:0]  c1a, c16a;
    logic [9:0]   s1a, s1wa, s16a, s16wa;
    logic [15:0]  a1d;
    logic [255:0] a16d;
    logic [47:0]  s1d, s16d;

    layer #(.P(1)) dut (.clk(clk), .rst(rst), .start(start1), .done_q(d1),
               .ar_en(a1e), .ar_addr(a1a), .ar_len(a1l), .ar_b8(r1b8), .ar_data(ar_data), .aw_en(a1w), .aw_addr(a1wa), .aw_len(a1wl), .aw_b8(w1b8), .aw_data(a1d),
               .wr_en(w1e), .wr_addr(w1a), .wr_data(wr_data), .cr_en(c1e), .cr_addr(c1a), .cr_data(cr_data),
               .sr_en(s1e), .sr_addr(s1a), .sr_data(sr_data), .sw_en(s1w), .sw_addr(s1wa), .sw_data(s1d));
    layer #(.P(16)) dut16 (.clk(clk), .rst(rst), .start(start16), .done_q(d16),
               .ar_en(a16e), .ar_addr(a16a), .ar_len(a16l), .ar_b8(r16b8), .ar_data(ar_data), .aw_en(a16w), .aw_addr(a16wa), .aw_len(a16wl), .aw_b8(w16b8), .aw_data(a16d),
               .wr_en(w16e), .wr_addr(w16a), .wr_data(wr_data), .cr_en(c16e), .cr_addr(c16a), .cr_data(cr_data),
               .sr_en(s16e), .sr_addr(s16a), .sr_data(sr_data), .sw_en(s16w), .sw_addr(s16wa), .sw_data(s16d));
    assign done_q = d1 | d16;
    assign ar_b8 = a1e ? r1b8 : r16b8;  assign aw_b8 = a1w ? w1b8 : w16b8;
    assign ar_en = a1e | a16e;  assign ar_addr = a1e ? a1a : a16a;   assign ar_len = a1e ? a1l : a16l;
    assign aw_en = a1w | a16w;  assign aw_addr = a1w ? a1wa : a16wa; assign aw_len = a1w ? a1wl : a16wl;
    assign aw_data = a1w ? 256'(a1d) : a16d;
    assign wr_en = w1e | w16e;  assign wr_addr = w1e ? w1a : w16a;
    assign cr_en = c1e | c16e;  assign cr_addr = c1e ? c1a : c16a;
    assign sr_en = s1e | s16e;  assign sr_addr = s1e ? s1a : s16a;
    assign sw_en = s1w | s16w;  assign sw_addr = s1w ? s1wa : s16wa; assign sw_data = s1w ? s1d : s16d;

    always #1 clk = ~clk;

    // Count requests and bytes by category.
    longint act_rd, act_rd_b, act_wr, act_wr_b, w_rd, c_rd [3], c_rd_b [3], s_rd, s_wr, cycles, pass_cyc [16];
    int     which;   // 0: P 1, 1: P 16
    int     nseg, hit;
    always @(posedge clk) begin
        cycles <= cycles + 1;
        pass_cyc[which == 0 ? dut.pass_q : dut16.pass_q] <= pass_cyc[which == 0 ? dut.pass_q : dut16.pass_q] + 1;
        if (ar_en) begin
            for (int e = 0; e < 64; e++) ar_data[16*e +: 16] <= ar_addr + e < AMAX ? amem[ar_addr + e] : 16'hxxxx;
            act_rd <= act_rd + 1; act_rd_b <= act_rd_b + (ar_b8 ? 1 : 2) * ar_len;   // N8 s8 elements take one byte each.
        end
        if (aw_en) begin
            for (int e = 0; e < aw_len; e++) amem[aw_addr + e] <= aw_data[16*e +: 16];
            act_wr <= act_wr + 1; act_wr_b <= act_wr_b + (aw_b8 ? 1 : 2) * aw_len;
        end
        if (wr_en) begin
            if (wr_addr[3:0] != 0) $fatal(1, "FAIL weight read not 16-byte aligned: %0d", wr_addr);
            wr_data <= wmem[wr_addr >> 4]; w_rd <= w_rd + 1;
        end
        if (cr_en) begin
            hit = 0;
            cr_data <= cmem[cr_addr];
            for (int s = 0; s < nseg; s++)
                if (cr_addr >= seg[4*s] && cr_addr < seg[4*s+1]) begin
                    c_rd[seg[4*s+3]] <= c_rd[seg[4*s+3]] + 1; c_rd_b[seg[4*s+3]] <= c_rd_b[seg[4*s+3]] + seg[4*s+2]; hit = 1;
                end
            if (!hit) $fatal(1, "FAIL coefficient read outside every segment: %0d", cr_addr);
        end
        if (sr_en) begin sr_data <= smem[sr_addr]; s_rd <= s_rd + 1; end
        if (sw_en) begin smem[sw_addr] <= sw_data; s_wr <= s_wr + 1; end
    end

    initial begin
        string name;
        $readmemh("layer_head.hex", head);
        if (head[0] != dut.NHDR || head[1] != dut.ROWG || head[3] / head[4] != dut.mix.D)
            $fatal(1, "FAIL constants differ from params.py or layer_vec.py: header %0d rows %0d", head[0], head[1]);
        for (int c = 0; c < int'(head[2]); c++) begin
            $readmemh($sformatf("layer_%0d_info.hex", c), info);
            if (info[0] > AMAX || info[1] > WMAX || info[2] > CMAX || info[3] > SEGMAX) $fatal(1, "FAIL case %0d does not fit the memories", c);
            // Run one instance per case to shorten the gate (P=1 for even cases, P=16 for odd). +all runs both. +only16 runs P=16 only.
            for (which = $test$plusargs("only16") || (!$test$plusargs("all") && c % 2 == 1) ? 1 : 0;
                 which < ($test$plusargs("all") || $test$plusargs("only16") || c % 2 == 1 ? 2 : 1); which++) begin
                for (int a = 0; a < AMAX; a++) amem[a] = 16'hxxxx;
                $readmemh($sformatf("layer_%0d_act.hex", c), amem, 0, int'(info[4]) - 1);
                $readmemh($sformatf("layer_%0d_w.hex", c), wmem, 0, int'(info[1]) - 1);
                $readmemh($sformatf("layer_%0d_c.hex", c), cmem, 0, int'(info[2]) - 1);
                $readmemh($sformatf("layer_%0d_seg.hex", c), seg, 0, 4 * int'(info[3]) - 1);
                $readmemh($sformatf("layer_%0d_want.hex", c), want, 0, int'(info[0]) - 1);
                nseg = int'(info[3]);
                act_rd = 0; act_rd_b = 0; act_wr = 0; act_wr_b = 0;
                for (int k = 0; k < 16; k++) pass_cyc[k] = 0; w_rd = 0; s_rd = 0; s_wr = 0;
                for (int k = 0; k < 3; k++) begin c_rd[k] = 0; c_rd_b[k] = 0; end
                rst = 1'b1;
                repeat (2) @(negedge clk);
                rst = 1'b0; start1 = which == 0; start16 = which == 1; cycles = 0;
                @(negedge clk);
                start1 = 1'b0; start16 = 1'b0;
                while (!done_q) begin
                    @(negedge clk);
                    if (cycles > 64'd200_000_000) $fatal(1, "FAIL case %0d never finished", c);
                end
                for (int a = 0; a < int'(info[0]); a++)
                    if (amem[a] !== want[a]) $fatal(1, "FAIL case %0d activation %0d: got %0d want %0d", c, a, $signed(amem[a]), $signed(want[a]));
                $display("PASS case %0d P %0d: L %0d hidden %0d intermediate %0d heads %0d dynamic %0d, %0d cycles per layer", c, which == 0 ? 1 : 16, info[5], info[6], info[7], info[8], info[9], cycles);
                $display("  weights read %0d bytes; coefficients read %0d bytes (%0d header, %0d tables); activations read %0d times %0d bytes, written %0d times %0d bytes; partial sums read %0d written %0d (%0d bytes)",
                         16 * w_rd, c_rd_b[1], c_rd_b[0], c_rd_b[2], act_rd, act_rd_b, act_wr, act_wr_b, s_rd, s_wr, 6 * (s_rd + s_wr));
                $display("  cycles by pass (tables, norm1, shift-qkv, qkv, rope, attention, out, residual1, norm2, shift-in, mlp_in, geglu, shift-out, mlp_out, residual2): %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                         pass_cyc[0], pass_cyc[1], pass_cyc[2], pass_cyc[3], pass_cyc[4], pass_cyc[5], pass_cyc[6], pass_cyc[7], pass_cyc[8], pass_cyc[9], pass_cyc[10], pass_cyc[11],
                         pass_cyc[12], pass_cyc[13], pass_cyc[14]);
            end
        end
        $finish;
    end
endmodule
