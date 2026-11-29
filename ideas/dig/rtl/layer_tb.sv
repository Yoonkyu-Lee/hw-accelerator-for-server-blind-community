// layer의 시험대이자 칩 밖 메모리의 행동 모형. 경우마다 활성값, 가중치, 계수 메모리를 채우고 start를 준 뒤, done 뒤의 활성값 전체를 layer_vec.py의 정답과 대조한다.
// 메모리는 읽기와 쓰기의 횟수와 바이트를 가중치, 계수(상수 표, 계수, 표), 활성값, 부분합(점수)으로 갈라 센다. 층 하나의 클록을 센다. 찍는 글은 영문이다.
module layer_tb;
    localparam int AMAX = 1 << 18, WMAX = 1 << 19, CMAX = 1 << 15, SMAX = 1 << 10, SEGMAX = 32;
    logic [63:0]  head [0:4];
    logic [63:0]  info [0:8];
    logic [15:0]  amem [0:AMAX-1];
    logic [15:0]  want [0:AMAX-1];
    logic [127:0] wmem [0:WMAX-1];
    logic [127:0] cmem [0:CMAX-1];
    logic [47:0]  smem [0:SMAX-1];
    logic [63:0]  seg  [0:4*SEGMAX-1];

    logic         clk = 1'b0, rst = 1'b1, start = 1'b0;
    logic         done_q, ar_en, aw_en, wr_en, cr_en, sr_en, sw_en;
    logic [23:0]  ar_addr, aw_addr, wr_addr;
    logic [6:0]   ar_len;
    logic [19:0]  cr_addr;
    logic [9:0]   sr_addr, sw_addr;
    logic [1023:0] ar_data;
    logic [127:0] wr_data, cr_data;
    logic signed [15:0] aw_data;
    logic signed [47:0] sr_data, sw_data;

    layer dut (.clk(clk), .rst(rst), .start(start), .done_q(done_q),
               .ar_en(ar_en), .ar_addr(ar_addr), .ar_len(ar_len), .ar_data(ar_data), .aw_en(aw_en), .aw_addr(aw_addr), .aw_data(aw_data),
               .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data), .cr_en(cr_en), .cr_addr(cr_addr), .cr_data(cr_data),
               .sr_en(sr_en), .sr_addr(sr_addr), .sr_data(sr_data), .sw_en(sw_en), .sw_addr(sw_addr), .sw_data(sw_data));

    always #1 clk = ~clk;

    // 세기: 종류마다 횟수와 바이트
    longint act_rd, act_rd_b, act_wr, w_rd, c_rd [3], c_rd_b [3], s_rd, s_wr, cycles;
    int     nseg, hit;
    always @(posedge clk) begin
        cycles <= cycles + 1;
        if (ar_en) begin
            for (int e = 0; e < 64; e++) ar_data[16*e +: 16] <= ar_addr + e < AMAX ? amem[ar_addr + e] : 16'hxxxx;
            act_rd <= act_rd + 1; act_rd_b <= act_rd_b + 2 * ar_len;
        end
        if (aw_en) begin amem[aw_addr] <= aw_data; act_wr <= act_wr + 1; end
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
            for (int a = 0; a < AMAX; a++) amem[a] = 16'hxxxx;
            $readmemh($sformatf("layer_%0d_act.hex", c), amem, 0, int'(info[4]) - 1);
            $readmemh($sformatf("layer_%0d_w.hex", c), wmem, 0, int'(info[1]) - 1);
            $readmemh($sformatf("layer_%0d_c.hex", c), cmem, 0, int'(info[2]) - 1);
            $readmemh($sformatf("layer_%0d_seg.hex", c), seg, 0, 4 * int'(info[3]) - 1);
            $readmemh($sformatf("layer_%0d_want.hex", c), want, 0, int'(info[0]) - 1);
            nseg = int'(info[3]);
            act_rd = 0; act_rd_b = 0; act_wr = 0; w_rd = 0; s_rd = 0; s_wr = 0;
            for (int k = 0; k < 3; k++) begin c_rd[k] = 0; c_rd_b[k] = 0; end
            rst = 1'b1;
            repeat (2) @(negedge clk);
            rst = 1'b0; start = 1'b1; cycles = 0;
            @(negedge clk);
            start = 1'b0;
            while (!done_q) begin
                @(negedge clk);
                if (cycles > 64'd200_000_000) $fatal(1, "FAIL case %0d never finished", c);
            end
            for (int a = 0; a < int'(info[0]); a++)
                if (amem[a] !== want[a]) $fatal(1, "FAIL case %0d activation %0d: got %0d want %0d", c, a, $signed(amem[a]), $signed(want[a]));
            $display("PASS case %0d: L %0d hidden %0d intermediate %0d heads %0d, %0d cycles per layer", c, info[5], info[6], info[7], info[8], cycles);
            $display("  weights read %0d bytes; coefficients read %0d bytes (%0d header, %0d tables); activations read %0d times %0d bytes, written %0d times %0d bytes; partial sums read %0d written %0d (%0d bytes)",
                     16 * w_rd, c_rd_b[1], c_rd_b[0], c_rd_b[2], act_rd, act_rd_b, act_wr, 2 * act_wr, s_rd, s_wr, 6 * (s_rd + s_wr));
        end
        $finish;
    end
endmodule
