module JC_counter (
    input wire clk,     // Clock signal
    input wire rst_n,   // Active-low reset signal
    output reg [63:0] Q // 64-bit register representing the current count value
);

    // Sequential logic to update the counter on clock edge or reset
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            // Reset condition: set Q to 0
            Q <= 64'b0;
        end else begin
            if (Q[0] == 0) begin
                // Shift right and append 1 at MSB if LSB is 0
                Q <= {1'b1, Q[63:1]};
            end else begin
                // Shift right and append 0 at MSB if LSB is 1
                Q <= {1'b1, Q[63:1]};
            end
        end
    end

endmodule
