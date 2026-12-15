// Candidate state relation for the LibreLane one-hot encoding of pe_mac.rtag.
// The SAT miter checks reset from all 8 x 64 initial code pairs and preservation
// from every related pair. Each gate D must equal its encoding of the RTL D.
module gates_eq_rtag(
    input [2:0] binary, input [5:0] powerup, input startup, rst_in,
    input [2:0] gold_d, input [5:0] gate_d,
    output [2:0] gold_q, output [5:0] gate_q, output rst_out,
    output [6:0] gold_next, gate_next
);
    function [5:0] encode(input [2:0] value);
        case (value)
            0: encode = 6'b000001;
            4: encode = 6'b000010;
            2: encode = 6'b000100;
            1: encode = 6'b001000;
            5: encode = 6'b010000;
            3: encode = 6'b100000;
            default: encode = 6'b000000;
        endcase
    endfunction
    assign rst_out = rst_in && !startup;
    assign gold_q = startup || binary < 6 ? binary : 3'd0;
    assign gate_q = startup ? powerup : encode(gold_q);
    assign gold_next = {gold_d < 6, encode(gold_d)};
    assign gate_next = {1'b1, gate_d};
endmodule
