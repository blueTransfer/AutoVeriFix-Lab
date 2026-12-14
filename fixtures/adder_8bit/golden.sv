
module testbench;
    reg [7:0] a,b;
    reg cin;
    wire [7:0] sum;
    wire cout;
    integer i;
    adder_8bit dut(.a(a),.b(b),.cin(cin),.sum(sum),.cout(cout));
    initial begin
        for(i=0; i<131072; i=i+1) begin
            {a,b,cin}=i;
            #1;
            if ({cout,sum} !== ({1'b0,a}+{1'b0,b}+cin)) begin
                $display("FAIL a=%d b=%d cin=%b got=%b",a,b,cin,{cout,sum});
                $finish;
            end
        end
        $display("Mismatches: 0 in 131072 samples");
        $finish;
    end
endmodule
