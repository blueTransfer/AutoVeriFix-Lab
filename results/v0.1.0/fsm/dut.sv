module fsm (
    input  wire IN,
    input  wire CLK,
    input  wire RST,
    output wire MATCH
);

    localparam [2:0] S0 = 3'd0,  // no prefix
                     S1 = 3'd1,  // 1
                     S2 = 3'd2,  // 10
                     S3 = 3'd3,  // 100
                     S4 = 3'd4;  // 1001

    reg [2:0] state;
    reg [2:0] next_state;

    always @(*) begin
        next_state = state;
        case (state)
            S0: next_state = IN ? S1 : S0;
            S1: next_state = IN ? S1 : S2;
            S2: next_state = IN ? S1 : S3;
            S3: next_state = IN ? S4 : S0;
            S4: next_state = IN ? S1 : S2;
            default: next_state = S0;
        endcase
    end

    always @(posedge CLK or posedge RST) begin
        if (RST)
            state <= S0;
        else
            state <= next_state;
    end

    assign MATCH = (!RST) && (state == S4) && IN;

endmodule