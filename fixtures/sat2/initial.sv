module sat2(input clk, rst, en, up, output reg [1:0] q);
    always @(posedge clk) begin
        if (rst) q <= 0;
        else if (en && up) q <= q + 1'b1;
        else if (en && !up && q != 0) q <= q - 1'b1;
    end
endmodule
