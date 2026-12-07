// Stream golden vectors from mont_mul_pipe_vec.py (model/montgomery.py mont_mul) through mont_mul_pipe
// at S = 1 (the synthesized configuration, CP10) and S = 3 (the source default), W = 64 for both.
// As in the source bench: inputs enter as fast as in_ready allows and each result is checked by its tag.
// English output because the gate decodes vvp with system encoding.
module mont_mul_pipe_tb;
    localparam int W = 64;              // Word width of every synthesized multiplier run.
    localparam int ROW = 3;             // Vector fields: a, b, y.
    localparam int NMAX = 4096;         // Vector capacity of the source bench.

    logic [255:0] head [0:2];           // P, NP, vector count.
    logic [255:0] mem [0:ROW*NMAX-1];
    logic         clk = 1'b0;
    int           n = 0;

    always #1 clk = ~clk;

    for (genvar g = 0; g < 2; g++) begin : run
        localparam int S = (g == 0) ? 1 : 3;

        logic         rst_n = 1'b0, in_valid = 1'b0, in_ready, out_valid;
        logic [255:0] a = '0, b = '0, y;
        logic [15:0]  in_tag = '0, out_tag;
        bit           seen [0:NMAX-1];
        bit           take, finished = 1'b0;
        int           edges = 0, sent = 0, got = 0, cycles = 0, t0 = 0, latency = 0;

        mont_mul_pipe #(.W(W), .S(S)) dut (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .in_ready(in_ready),
            .a(a), .b(b), .in_tag(in_tag), .out_valid(out_valid), .y(y), .out_tag(out_tag));

        // Rising-edge count, read by the checker and driver before it advances.
        always @(posedge clk) edges <= edges + 1;

        always @(posedge clk) if (rst_n && out_valid) begin
            if (out_tag >= n || seen[out_tag] || y !== mem[out_tag * ROW + 2])
                $fatal(1, "FAIL S=%0d tag %0d: got %h want %h", S, out_tag, y, mem[out_tag * ROW + 2]);
            seen[out_tag] = 1'b1;
            if (out_tag == 0) latency = edges - t0;
            got++;
        end

        initial begin
            wait (n > 0);
            repeat (3) @(posedge clk);
            rst_n = 1'b1;
            while (got < n) begin
                @(negedge clk);
                if (sent < n) begin
                    in_valid = 1'b1; a = mem[sent * ROW]; b = mem[sent * ROW + 1]; in_tag = sent[15:0];
                end else in_valid = 1'b0;
                take = in_valid && in_ready;  // in_ready depends only on registered state, settled since the last edge.
                @(posedge clk);
                if (take) begin
                    if (sent == 0) t0 = edges;
                    sent++;
                end
                cycles++;
                if (cycles > 100 * n + 1000) $fatal(1, "FAIL S=%0d timeout: sent=%0d got=%0d", S, sent, got);
            end
            $display("S=%0d W=%0d vectors=%0d cycles_per_mul=%0.2f latency=%0d cycles", S, W, n,
                     real'(cycles) / n, latency);
            finished = 1'b1;
        end
    end

    initial begin
        $readmemh("mont_mul_pipe_head.hex", head);
        if (head[0] !== run[0].dut.P || head[1] !== run[0].dut.NP_FULL)
            $fatal(1, "FAIL constants differ from params.py: module %h %h, params %h %h",
                   run[0].dut.P, run[0].dut.NP_FULL, head[0], head[1]);
        if (head[2] < 1 || head[2] > NMAX)
            $fatal(1, "FAIL vector count %0d is empty or exceeds the bench capacity", head[2]);
        $readmemh("mont_mul_pipe.hex", mem, 0, int'(head[2]) * ROW - 1);
        n = int'(head[2]);
        wait (run[0].finished && run[1].finished);
        $display("PASS %0d", n);
        $finish;
    end
endmodule
