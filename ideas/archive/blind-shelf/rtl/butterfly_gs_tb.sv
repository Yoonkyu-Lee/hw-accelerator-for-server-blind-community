// Stream one golden vector per cycle from butterfly_gs_vec.py (model/ntt.py butterfly_gs) through butterfly_gs. Compare outputs and count latency.
// English output because the gate decodes vvp with system encoding.
module butterfly_gs_tb;
    localparam int ROW = 6;           // Vector fields: modulus selector, u, v, w, sum, difference.
    localparam int CAP = 1 << 16;     // Maximum number of words to read.
    localparam int MAX_LATENCY = 8;   // Treat a missing expected output after this many cycles as a failure.

    // Keep 32 bits so a params.py modulus wider than 28 bits fails the comparison without truncation.
    logic [31:0] head [0:2];          // Q1, Q2, and vector count.
    logic [31:0] mem [0:CAP-1];
    logic        clk = 1'b0;
    logic        sel;
    logic [27:0] u, v, w;
    logic [27:0] plus_q, minus_q;
    int          n, lat;

    butterfly_gs dut (.clk(clk), .sel(sel), .u(u), .v(v), .w(w), .plus_q(plus_q), .minus_q(minus_q));

    always #1 clk = ~clk;

    task automatic drive(int k);
        sel = mem[k * ROW + 0][0];
        u   = mem[k * ROW + 1][27:0];
        v   = mem[k * ROW + 2][27:0];
        w   = mem[k * ROW + 3][27:0];
    endtask

    function automatic bit ok(int k);
        return plus_q === mem[k * ROW + 4] && minus_q === mem[k * ROW + 5];
    endfunction

    initial begin
        $readmemh("butterfly_gs_head.hex", head);
        if (head[0] !== dut.Q1 || head[1] !== dut.Q2)
            $fatal(1, "FAIL moduli differ from params.py: module %0d %0d, params %0d %0d",
                   dut.Q1, dut.Q2, head[0], head[1]);
        n = head[2];
        if (n < 1 || n * ROW > CAP)
            $fatal(1, "FAIL vector count %0d is empty or exceeds the bench capacity", n);
        $readmemh("butterfly_gs.hex", mem, 0, n * ROW - 1);

        // Measure cycles from the first vector to its expected output.
        @(negedge clk);
        drive(0);
        lat = 0;
        while (!ok(0)) begin
            @(negedge clk);
            lat++;
            if (lat > MAX_LATENCY) $fatal(1, "FAIL no correct output within %0d cycles", MAX_LATENCY);
        end

        // Feed one vector per cycle and compare the output after the measured latency.
        for (int s = 0; s < n + lat; s++) begin
            @(negedge clk);
            if (s >= lat && !ok(s - lat))
                $fatal(1, "FAIL vector %0d: got %h %h, want %h %h", s - lat,
                       plus_q, minus_q, mem[(s - lat) * ROW + 4], mem[(s - lat) * ROW + 5]);
            if (s < n) drive(s);
        end
        $display("PASS %0d latency %0d cycles", n, lat);
        $finish;
    end
endmodule
