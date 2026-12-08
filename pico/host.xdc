## Basys 3 Pmod JC7, JC8, JC9, JC10 in physical connector order.
set_property -dict { PACKAGE_PIN L17 IOSTANDARD LVCMOS33 PULLTYPE PULLUP } [get_ports host_cs_n]
set_property -dict { PACKAGE_PIN M19 IOSTANDARD LVCMOS33 PULLTYPE PULLDOWN } [get_ports host_sck]
set_property -dict { PACKAGE_PIN P17 IOSTANDARD LVCMOS33 } [get_ports host_mosi]
set_property -dict { PACKAGE_PIN R18 IOSTANDARD LVCMOS33 } [get_ports host_miso]
