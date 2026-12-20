// Example DUT for the testbench generator
module alu #(
    parameter WIDTH = 32,
    parameter OPS   = 10
) (
    input  wire              clk,
    input  wire              rst_n,
    input  wire              valid_in,
    input  wire [3:0]        op,
    input  wire [WIDTH-1:0]  a, b,   // two operands
    output reg  [WIDTH-1:0]  y,
    output reg               valid_out,
    output wire              zero
);
endmodule
