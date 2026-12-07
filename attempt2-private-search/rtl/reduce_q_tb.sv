// Stream one x % q golden vector per cycle from reduce_q_vec.py through reduce_q. Compare outputs and count latency.
// English output because the gate decodes vvp with system encoding.
module reduce_q_tb;
    localparam int ROW = 3;           // Vector fields: modulus selector, x, x % q.
    localparam int CAP = 1 << 16;     // Maximum number of words to read.
    localparam int MAX_LATENCY = 8;   // Treat a missing expected output after this many cycles as a failure.

    logic [31:0] head [0:3];          // Q1, Q2, MU, and vector count.
    logic [63:0] mem [0:CAP-1];       // Use 64-bit words for the 56-bit x.
    logic        clk = 1'b0;
    logic        sel;
    logic [55:0] x;
    logic [27:0] y_q;
    int          n, lat;

    reduce_q dut (.clk(clk), .sel(sel), .x(x), .y_q(y_q));

    always #1 clk = ~clk;

    task automatic drive(int k);
        sel = mem[k * ROW + 0][0];
        x   = mem[k * ROW + 1][55:0];
    endtask

    function automatic bit ok(int k);
        return y_q === mem[k * ROW + 2][27:0];
    endfunction

    initial begin
        $readmemh("reduce_q_head.hex", head);
        if (head[0] !== dut.Q1 || head[1] !== dut.Q2 || head[2] !== dut.MU)
            $fatal(1, "FAIL constants differ from params.py: module %0d %0d %0d, params %0d %0d %0d",
                   dut.Q1, dut.Q2, dut.MU, head[0], head[1], head[2]);
        n = head[3];
        if (n < 1 || n * ROW > CAP)
            $fatal(1, "FAIL vector count %0d is empty or exceeds the bench capacity", n);
        $readmemh("reduce_q.hex", mem, 0, n * ROW - 1);

        @(negedge clk);
        drive(0);
        lat = 0;
        while (!ok(0)) begin
            @(negedge clk);
            lat++;
            if (lat > MAX_LATENCY) $fatal(1, "FAIL no correct output within %0d cycles", MAX_LATENCY);
        end
        for (int s = 0; s < n + lat; s++) begin
            @(negedge clk);
            if (s >= lat && !ok(s - lat))
                $fatal(1, "FAIL vector %0d: x %h got %h, want %h", s - lat, mem[(s - lat) * ROW + 1],
                       y_q, mem[(s - lat) * ROW + 2]);
            if (s < n) drive(s);
        end
        $display("PASS %0d latency %0d cycles", n, lat);
        $finish;
    end
endmodule
