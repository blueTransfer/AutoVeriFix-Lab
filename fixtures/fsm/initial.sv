module fsm (
    input wire IN,
    input wire CLK,
    input wire RST,
    output reg MATCH
);

    // State encoding
    typedef enum reg [2:0] {
        S0, // Initial state
        S1, // Detected "1"
        S2, // Detected "10"
        S3, // Detected "100"
        S4, // Detected "1001"
        S5  // Detected "10011"
    } state_t;

    // Current and next state variables
    reg [2:0] current_state, next_state;

    // Sequential logic for state transitions
    always @(posedge CLK or posedge RST) begin
        if (RST) begin
            current_state <= S0;
            MATCH <= 0;
        end else begin
            current_state <= next_state;
        end
    end

    // Combinational logic for state transitions and output
    always @(*) begin
        // Default values
        next_state = current_state;
        MATCH = 0;

        case (current_state)
            S0: begin
                if (IN)
                    next_state = S1;
            end
            S1: begin
                if (~IN)
                    next_state = S2;
            end
            S2: begin
                if (~IN)
                    next_state = S3;
            end
            S3: begin
                if (IN)
                    next_state = S4;
                else
                    next_state = S0;
            end
            S4: begin
                if (IN) begin
                    next_state = S5;
                    MATCH = 1; // Match detected
                end else
                    next_state = S2;
            end
            S5: begin
                if (IN)
                    next_state = S1; // Allow overlap, start a new detection
                else
                    next_state = S2; // Continue checking for overlap
            end
            default: begin
                next_state = S0;
            end
        endcase
    end

endmodule
