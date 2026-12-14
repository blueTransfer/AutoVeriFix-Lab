module fsm(input wire IN, CLK, RST, output reg MATCH);
    localparam [2:0] S0=3'd0, S1=3'd1, S2=3'd2, S3=3'd3, S4=3'd4;
    reg [2:0] s, n;
    always @(posedge CLK or posedge RST) begin
        if (RST) s <= S0;
        else s <= n;
    end
    always @(*) begin
        n = s;
        case (s)
            S0: n = IN ? S1 : S0;
            S1: n = IN ? S1 : S2;
            S2: n = IN ? S1 : S3;
            S3: n = IN ? S4 : S0;
            S4: n = IN ? S1 : S2;
            default: n = S0;
        endcase
    end
    always @(*) begin
        MATCH = (s == S4) && IN;
    end
endmodule
