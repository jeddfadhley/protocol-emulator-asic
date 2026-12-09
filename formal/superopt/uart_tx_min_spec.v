// SPDX-License-Identifier: Apache-2.0
// Compile the optimized ROM against the same v5 engine interface, registered
// instruction fetch and 8N1 monitor as the shipping six-word UART.
`define UART_TX_MIN
`include "prog/uart_tx_spec.v"
`undef UART_TX_MIN
