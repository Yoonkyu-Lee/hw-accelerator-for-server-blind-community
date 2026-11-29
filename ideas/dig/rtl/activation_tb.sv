// activation의 시험대. 표마다 256칸을 한 클록에 한 칸씩 써 넣고, 입력을 클록마다 PORTS개씩 흘려 한 클록 뒤의 출력을 대조한다.
// 표를 바꿀 때 앞 표의 마지막 찾기와 새 표의 첫 쓰기가 겹치게 둔다. 찍는 글은 영문이다.
module activation_tb;
    localparam int CAP = 1 << 15;

    logic [15:0]  head [0:63];              // PORTS 표 수 표마다의 입력 수
    logic [7:0]   mem  [0:CAP-1];
    logic         clk = 1'b0, we = 1'b0;
    logic [7:0]   waddr;
    logic signed [7:0] wdata;
    logic [127:0] x, want;
    logic [127:0] y_q;
    int           p, tables, total = 0, lookups = 0;

    activation dut (.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .x(x), .y_q(y_q));

    always #1 clk = ~clk;

    initial begin
        $readmemh("activation_head.hex", head);
        if (head[0] != dut.PORTS) $fatal(1, "FAIL PORTS %0d differs from the generator %0d", dut.PORTS, head[0]);
        tables = head[1];
        for (int t = 0; t < tables; t++) total += 256 + 2 * head[2 + t];
        if (tables < 1 || tables > 60 || total > CAP) $fatal(1, "FAIL vector sizes %0d %0d", tables, total);
        $readmemh("activation.hex", mem, 0, total - 1);
        p = 0;
        for (int t = 0; t < tables; t++) begin
            for (int a = 0; a < 256; a++) begin
                @(negedge clk);
                we = 1'b1; waddr = 8'(a); wdata = mem[p + a];
            end
            p += 256;
            @(negedge clk);
            we = 1'b0;
            for (int g = 0; g < head[2 + t] / 16; g++) begin
                for (int j = 0; j < 16; j++) begin
                    x[8 * j +: 8]    = mem[p + 2 * (16 * g + j)];
                    want[8 * j +: 8] = mem[p + 2 * (16 * g + j) + 1];
                end
                @(negedge clk);
                if (y_q !== want) $fatal(1, "FAIL table %0d group %0d: got %h want %h for x %h", t, g, y_q, want, x);
                lookups += 16;
            end
            p += 2 * head[2 + t];
        end
        $display("PASS %0d lookups in %0d tables, 16 per cycle, latency 1 cycle, table load 256 cycles", lookups, tables);
        $finish;
    end
endmodule
