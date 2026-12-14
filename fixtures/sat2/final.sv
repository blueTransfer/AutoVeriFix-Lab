module sat2(input wire clk, rst, en, up, output reg [1:0] q);
    always @(posedge clk) begin
        if (rst) begin
            q <= 2'd0;
        end else if (en) begin
            if (up) begin
                if (q != 2'd3) q <= q + 2'd1;
                else q <= 2'd3;
            end else begin
                if (q != 2'd0) q <= q - 2'd1;
                else q <= 2'd0;
            end
        end else begin
            q <= q;
        end
    end
endmodule
