module testbench;
    reg clk, rst, en, up;
    wire [1:0] q;
    integer start_state, command, i, expected, n;
    sat2 dut(.clk(clk),.rst(rst),.en(en),.up(up),.q(q));
    task tick;
        begin #4; clk=1; #1; clk=0; #5; end
    endtask
    initial begin
        clk=0; n=0;
        for (start_state=0; start_state<4; start_state=start_state+1)
            for (command=0; command<8; command=command+1) begin
                {rst,en,up}=3'b100; tick;
                {rst,en,up}=3'b011;
                for (i=0; i<start_state; i=i+1) tick;
                if (q !== start_state[1:0]) begin $display("FAIL setup"); $finish; end
                {rst,en,up}=command;
                expected = rst ? 0 : start_state + (en ? (up ? 1 : -1) : 0);
                if (expected<0) expected=0;
                if (expected>3) expected=3;
                tick;
                if(q !== expected[1:0]) begin $display("FAIL transition"); $finish; end
                n=n+1;
            end
        $display("Mismatches: 0 in %0d samples", n);
        $finish;
    end
endmodule
