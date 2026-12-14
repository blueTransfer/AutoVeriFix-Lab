// Independent oracle: compare the last five bits directly, without the Python FSM.
module testbench;
    reg IN, CLK, RST;
    wire MATCH;
    integer word, i, count, errors;
    reg [4:0] window_bits;
    fsm dut(.CLK(CLK), .IN(IN), .RST(RST), .MATCH(MATCH));
    initial begin
        CLK = 0; count = 0; errors = 0;
        for (word = 0; word < 1024; word = word + 1) begin
            RST = 1; IN = 0; window_bits = 0;
            #5; CLK = 1; #5; CLK = 0; RST = 0;
            for (i = 9; i >= 0; i = i - 1) begin
                IN = word[i];
                window_bits = {window_bits[3:0], IN};
                #4;
                if (MATCH !== (window_bits == 5'b10011)) begin
                    if (errors == 0)
                        $display("First difference word=%010b position=%0d MATCH=%b",word[9:0],10-i,MATCH);
                    errors = errors + 1;
                end
                count = count + 1;
                #1; CLK = 1; #5; CLK = 0;
            end
        end
        $display("Mismatches: %0d in %0d samples",errors,count);
        $finish;
    end
endmodule
