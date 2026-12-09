/* lwIP options for eth_pico: IPv4, ARP and ICMP only; no DHCP, no TCP.
   Copied over pico_eth's lwipopts.h by the build. */
#ifndef _LWIPOPTS_H
#define _LWIPOPTS_H
#define NO_SYS                      1
#define LWIP_SOCKET                 0
#define LWIP_NETCONN                0
#define MEM_LIBC_MALLOC             1
#define MEM_ALIGNMENT               4
#define MEM_SIZE                    8192
#define PBUF_POOL_SIZE              8
#define ARP_TABLE_SIZE              4
#define MEMP_NUM_ARP_QUEUE          4
#define LWIP_ARP                    1
#define LWIP_ETHERNET               1
#define LWIP_IPV4                   1
#define LWIP_IPV6                   0
#define LWIP_ICMP                   1
#define LWIP_RAW                    1
#define LWIP_UDP                    1
#define LWIP_TCP                    0
#define LWIP_DHCP                   0
#define LWIP_AUTOIP                 0
#define LWIP_DNS                    0
#define LWIP_IGMP                   0
#define LWIP_NETIF_HOSTNAME         1
#define LWIP_NETIF_STATUS_CALLBACK  1
#define LWIP_CHKSUM_ALGORITHM       3
#define LWIP_STATS                  0
#endif
