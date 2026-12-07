// Stream output channels from linear_vec.py into both linear instances (AW 16 and AW 8), back-to-back except for intentional gaps.
// Compare acc_q at accv_q and y_q at done_q in order. Supply bias and scale one cycle after the final block, emulating coefficient memory latency.
// Drive junk values on other cycles. Count cycles from first-channel start to done. Output is in English.
module linear_tb;
    localparam int CAP_JOB = 1 << 13;
    localparam int CAP_ELEM = 1 << 17;
    localparam int WORDS = 6;               // Block count, bias, multiplier, expected y, expected accumulator, shift.

    logic [63:0]  head [0:5];
    logic [63:0]  js   [0:CAP_JOB*WORDS-1];
    logic [511:0] el   [0:CAP_ELEM-1];
    logic         clk = 1'b0, rst = 1'b1, start16 = 1'b0, start8 = 1'b0;
    logic [11:0]  n;
    logic [3:0]   shift8;
    logic [255:0] x, w;
    logic [127:0] x8, w8;
    logic signed [47:0] bias, bias_now;
    logic [39:0]  mult, mult_now;
    logic signed [15:0] y16, y8;
    logic signed [47:0] acc16, acc8;
    logic         done16, done8, accv16, accv8;
    int           n16, njob, nelem, cycle = 0, first_latency = -1, start_cycle [0:CAP_JOB-1];
    int           done_count [2], acc_count [2];

    linear #(.AW(16)) wide (.clk(clk), .rst(rst), .start(start16), .n(n), .x(x), .shift(4'd0), .w(w), .bias(bias), .mult(mult),
                            .acc_q(acc16), .accv_q(accv16), .y_q(y16), .done_q(done16));
    linear #(.AW(8)) narrow (.clk(clk), .rst(rst), .start(start8), .n(n), .x(x8), .shift(shift8), .w(w8), .bias(bias), .mult(mult),
                             .acc_q(acc8), .accv_q(accv8), .y_q(y8), .done_q(done8));
    for (genvar i = 0; i < 16; i++) begin : g_low   // AW 8 uses the low byte of each 16-bit slot.
        assign x8[8*i +: 8] = x[16*i +: 8];
        assign w8[8*i +: 8] = w[16*i +: 8];
    end

    always #1 clk = ~clk;
    always @(posedge clk) begin cycle <= cycle + 1; bias <= bias_now; mult <= mult_now; end

    function automatic int groups(int c);
        return int'(js[c * WORDS][11:0]);
    endfunction

    task automatic check_acc(int u, logic signed [47:0] got);
        int c = acc_count[u] + (u == 1 ? n16 : 0);
        if (got !== js[c * WORDS + 4][47:0])
            $fatal(1, "FAIL AW %0d channel %0d (groups %0d) acc: got %0d want %0d", u == 0 ? 16 : 8, c, groups(c), got,
                   $signed(js[c * WORDS + 4][47:0]));
        acc_count[u]++;
    endtask
    task automatic check_y(int u, logic signed [15:0] got);
        int c = done_count[u] + (u == 1 ? n16 : 0);
        if (got !== js[c * WORDS + 3][15:0])
            $fatal(1, "FAIL AW %0d channel %0d (groups %0d): got %0d want %0d", u == 0 ? 16 : 8, c, groups(c), got,
                   $signed(js[c * WORDS + 3][15:0]));
        if (first_latency < 0) first_latency = cycle - start_cycle[c];
        done_count[u]++;
    endtask
    always @(posedge clk) begin
        if (accv16) check_acc(0, acc16);
        if (accv8) check_acc(1, acc8);
        if (done16) check_y(0, y16);
        if (done8) check_y(1, y8);
    end

    initial begin
        int e;
        done_count[0] = 0; done_count[1] = 0; acc_count[0] = 0; acc_count[1] = 0;
        $readmemh("linear_head.hex", head);
        if (head[0] != wide.LANES || head[1] != wide.rq.MULT_FRAC || head[2] > 15)
            $fatal(1, "FAIL constants differ from params.py: LANES %0d MULT_FRAC %0d max shift %0d", head[0], head[1], head[2]);
        n16 = int'(head[3]); njob = n16 + int'(head[4]); nelem = int'(head[5]);
        if (n16 < 1 || njob > CAP_JOB || nelem > CAP_ELEM) $fatal(1, "FAIL vector sizes %0d %0d", njob, nelem);
        $readmemh("linear_case.hex", js, 0, njob * WORDS - 1);
        $readmemh("linear_elem.hex", el, 0, nelem - 1);
        e = 0;
        @(negedge clk); rst = 1'b0;
        for (int c = 0; c < njob; c++) begin
            if (c % 37 == 5 || c == n16) repeat (6) @(negedge clk);   // Occasionally leave a gap between channels.
            for (int k = 0; k < groups(c); k++) begin
                start16 = k == 0 && c < n16;
                start8  = k == 0 && c >= n16;
                n = 12'(groups(c));
                shift8 = k == 0 ? js[c * WORDS + 5][3:0] : 4'hf;   // Junk outside start.
                x = el[e][255:0];
                w = el[e][511:256];
                bias_now = k == groups(c) - 1 ? js[c * WORDS + 1][47:0] : 48'hdeadbeef0bad;
                mult_now = k == groups(c) - 1 ? js[c * WORDS + 2][39:0] : 40'h5a5a5a5a5a;
                if (k == 0) start_cycle[c] = cycle;
                e++;
                @(negedge clk);
            end
            start16 = 1'b0; start8 = 1'b0;
            bias_now = 48'hdeadbeef0bad; mult_now = 40'h5a5a5a5a5a;
        end
        repeat (8) @(negedge clk);
        if (done_count[0] + done_count[1] != njob || acc_count[0] + acc_count[1] != njob)
            $fatal(1, "FAIL %0d / %0d of %0d channels finished", acc_count[0] + acc_count[1], done_count[0] + done_count[1], njob);
        $display("PASS %0d channels (AW 16) and %0d (AW 8), %0d groups, 16 products per cycle, first channel (%0d groups) start to done %0d cycles",
                 n16, njob - n16, nelem, groups(0), first_latency);
        $finish;
    end
endmodule
