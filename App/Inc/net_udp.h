/**
 * @file    net_udp.h
 * @brief   UDP control and sample-streaming interface.
 */
#ifndef NET_UDP_H
#define NET_UDP_H

#include <stdbool.h>
#include <stdint.h>

#include "acq.h"

#define NET_CONTROL_PORT  5000u
#define NET_DATA_PORT     5001u
#define NET_DEFAULT_IP    "192.168.1.106"

typedef struct
{
    bool     link_up;
    bool     streaming;
    uint32_t tx_packets;
    uint32_t skipped;
    uint32_t start_rejects;
    uint8_t  dest_ip[4];
    uint8_t  board_ip[4];
    uint16_t dest_port;
} NetStats;

/** Bind the UDP control socket. Call after MX_LWIP_Init(). */
bool Net_Init(void);

/** Send one acquisition block as a data packet, if streaming is active. */
void Net_SendBlock(const AcqBlock *block);

/** Start streaming to the given IPv4 string and port. NULL/0 use defaults. */
bool Net_Start(const char *ip, uint16_t port);

/** Stop streaming. */
void Net_Stop(void);

void Net_GetStats(NetStats *out);
void Net_ResetStats(void);

/** Test hook: simulate UDP TX backpressure for the given duration. */
void Net_TestSkip(uint32_t ms);

bool Net_IsStreaming(void);
bool Net_IsLinkUp(void);

/** Test hook: make the application treat the link as down while control stays up. */
void Net_TestLinkDown(bool down);

#endif /* NET_UDP_H */
