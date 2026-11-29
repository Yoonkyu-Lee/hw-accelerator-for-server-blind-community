// ntt의 시험대. ntt_vec.py가 쓴 정답(model/ntt.py의 forward)과 2048칸을 모두 대조하고, 넣기, 변환, 빼기의 사이클을 따로 센다.
// 다시 넣기가 0인 경우는 앞 출력을 메모리에 둔 채 한 번 더 변환한다(앞 변환의 상태가 남지 않는지).
// 찍는 글은 영문이다: 게이트가 vvp 출력을 시스템 인코딩으로 읽으므로 한글을 찍으면 게이트가 깨질 수 있다.
module ntt_tb;
    localparam int N = 2048;
    localparam int ROW = 2 + 2 * N;     // 경우 한 줄: 법 고르기 다시 넣기 입력 N 출력 N
    localparam int CAP = 1 << 16;       // 읽을 수 있는 낱말 수의 상한
    localparam int MAX_CYCLES = 1 << 15; // 이만큼 기다려도 done이 안 오면 실패

    // 32비트로 받는다: params.py의 값이 28비트를 넘게 바뀌면 잘리지 않고 대조에서 걸린다.
    logic [31:0] head [0:3];            // Q1 Q2 N 경우 수
    logic [31:0] twv [0:2*N-1];
    logic [31:0] mem [0:CAP-1];
    logic        clk = 1'b0;
    logic        rst, sel, wr_en, tw_wr_en, start, done_q;
    logic [10:0] wr_addr, rd_addr;
    logic [11:0] tw_wr_addr;
    logic [27:0] wr_data, tw_wr_data, rd_data_q;
    int          cases, base, c0, load_cyc, run_cyc, read_cyc, cyc;

    ntt dut (.clk(clk), .rst(rst), .sel(sel), .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data),
             .rd_addr(rd_addr), .rd_data_q(rd_data_q), .tw_wr_en(tw_wr_en), .tw_wr_addr(tw_wr_addr),
             .tw_wr_data(tw_wr_data), .start(start), .done_q(done_q));

    always #1 clk = ~clk;
    always @(posedge clk) cyc <= cyc + 1;

    initial begin
        $readmemh("ntt_head.hex", head);
        if (head[2] !== dut.N)
            $fatal(1, "FAIL N differs from params.py: module %0d, params %0d", dut.N, head[2]);
        cases = head[3];
        if (cases < 1 || cases * ROW > CAP)
            $fatal(1, "FAIL case count %0d is empty or exceeds the bench capacity", cases);
        $readmemh("ntt_tw.hex", twv);
        $readmemh("ntt.hex", mem, 0, cases * ROW - 1);

        cyc = 0;
        rst = 1'b1; sel = 1'b0; wr_en = 1'b0; tw_wr_en = 1'b0; start = 1'b0;
        wr_addr = '0; wr_data = '0; rd_addr = '0; tw_wr_addr = '0; tw_wr_data = '0;
        repeat (2) @(negedge clk);
        rst = 1'b0;

        // 켤 때 한 번: 두 법의 회전 인자 표를 채운다.
        for (int k = 0; k < 2 * N; k++) begin
            tw_wr_en = 1'b1; tw_wr_addr = 12'(k); tw_wr_data = twv[k][27:0];
            @(negedge clk);
        end
        tw_wr_en = 1'b0;

        for (int c = 0; c < cases; c++) begin
            base = c * ROW;
            sel = mem[base][0];
            if (mem[base + 1][0]) begin
                c0 = cyc;
                for (int k = 0; k < N; k++) begin
                    wr_en = 1'b1; wr_addr = 11'(k); wr_data = mem[base + 2 + k][27:0];
                    @(negedge clk);
                end
                wr_en = 1'b0;
                load_cyc = cyc - c0;
            end

            start = 1'b1;
            c0 = cyc;
            @(negedge clk);
            start = 1'b0;
            while (!done_q) begin
                @(negedge clk);
                if (cyc - c0 > MAX_CYCLES) $fatal(1, "FAIL case %0d: no done within %0d cycles", c, MAX_CYCLES);
            end
            run_cyc = cyc - c0;

            // 빼기: 클록마다 주소 하나. 주소를 낸 뒤의 첫 클록 끝에 값이 rd_data_q에 선다.
            c0 = cyc;
            for (int k = 0; k < N; k++) begin
                rd_addr = 11'(k);
                @(negedge clk);
                if (rd_data_q !== mem[base + 2 + N + k][27:0])
                    $fatal(1, "FAIL case %0d slot %0d: got %h, want %h", c, k, rd_data_q, mem[base + 2 + N + k]);
            end
            read_cyc = cyc - c0;
        end
        $display("PASS %0d transforms of %0d slots, cycles: load %0d, start to done %0d, read %0d",
                 cases, N, load_cyc, run_cyc, read_cyc);
        $finish;
    end
endmodule
