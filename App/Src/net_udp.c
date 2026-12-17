/**
 * @file    net_udp.c
 * @brief   Raw-API UDP control plane and sample stream.
 *
 * Control: UDP port 5000, ASCII START/STOP/STATUS/HELLO/RATE/SYNC/SIG/DIO,
 *          replies to the sender. Data: 32-byte header + one 40-frame x
 *          17-channel analog block + 40-word DIO trailer (protocol v6, 1472 B),
 *          sent to <sender>:5001.
 */
#include "net_udp.h"

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include "clock_sync.h"
#include "dio.h"
#include "main.h"
#include "num_parse.h"
#include "sig_gen.h"
#include "lwip/ip_addr.h"
#include "lwip/netif.h"
#include "lwip/pbuf.h"
#include "lwip/udp.h"

extern struct netif gnetif;

typedef struct __attribute__((packed))
{
    char     magic[4];
    uint8_t  version;
    uint8_t  header_len;
    uint16_t flags;
    uint32_t sequence;
    uint32_t timestamp_ms;
    uint32_t sample_rate_hz;
    uint16_t channels;
    uint16_t frames;
    uint16_t payload_bytes;
    uint16_t crc16;
    uint32_t sync_tick;     /* v5: trigger count of the block's last frame */
} DaqHeader;

_Static_assert(sizeof(DaqHeader) == 32u, "DAQ header must be 32 bytes");
_Static_assert(offsetof(AcqBlock, dio) == sizeof(((AcqBlock *)0)->samples),
               "AcqBlock DIO trailer must follow the analog samples");
_Static_assert(sizeof(DaqHeader) + sizeof(((AcqBlock *)0)->samples) +
                   sizeof(((AcqBlock *)0)->dio) == 1472u,
               "DAQ datagram must be exactly one Ethernet frame without IP fragmentation");

#define NET_PROTOCOL_VERSION    6u
#define NET_FIRMWARE_VERSION    "1.0.0"

/* flags: bit 0 = streaming, bit 1 = sync_tick valid, bits 2-3 = clock role. */
#define NET_FLAG_STREAMING      0x0001u
#define NET_FLAG_TICK_VALID     0x0002u
#define NET_FLAG_ROLE_SHIFT     2u

/* HELLO is one datagram: an identity line, one line per channel and CHEND.
   17 short lines fit comfortably; the builder truncates rather than emitting a
   partial line. Static so the reply does not sit on the main-loop stack. */
#define NET_HELLO_MAX           640u
static char s_hello[NET_HELLO_MAX];

static struct udp_pcb *s_pcb;
static ip_addr_t s_dest;
static uint16_t s_dest_port = NET_DATA_PORT;
static bool s_streaming;
static uint32_t s_sequence;
static uint32_t s_tx_packets;
static uint32_t s_skipped;
static uint32_t s_test_skip;
static uint32_t s_pbuf_alloc_fail;
static uint32_t s_udp_send_fail;
static uint32_t s_link_unavailable;
static uint32_t s_start_rejects;
static uint32_t s_test_skip_until;
static bool s_test_link_down;

static void udp_recv_cb(void *arg, struct udp_pcb *pcb, struct pbuf *p,
                        const ip_addr_t *addr, u16_t port);

/* CRC-16/CCITT-FALSE, table driven. The bit-by-bit version cost several
   hundred microseconds per 1400-byte block, which at 250 blocks/s is a large
   fraction of the main loop. */
static const uint16_t s_crc16_table[256] = {
    0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
    0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF,
    0x1231, 0x0210, 0x3273, 0x2252, 0x52B5, 0x4294, 0x72F7, 0x62D6,
    0x9339, 0x8318, 0xB37B, 0xA35A, 0xD3BD, 0xC39C, 0xF3FF, 0xE3DE,
    0x2462, 0x3443, 0x0420, 0x1401, 0x64E6, 0x74C7, 0x44A4, 0x5485,
    0xA56A, 0xB54B, 0x8528, 0x9509, 0xE5EE, 0xF5CF, 0xC5AC, 0xD58D,
    0x3653, 0x2672, 0x1611, 0x0630, 0x76D7, 0x66F6, 0x5695, 0x46B4,
    0xB75B, 0xA77A, 0x9719, 0x8738, 0xF7DF, 0xE7FE, 0xD79D, 0xC7BC,
    0x48C4, 0x58E5, 0x6886, 0x78A7, 0x0840, 0x1861, 0x2802, 0x3823,
    0xC9CC, 0xD9ED, 0xE98E, 0xF9AF, 0x8948, 0x9969, 0xA90A, 0xB92B,
    0x5AF5, 0x4AD4, 0x7AB7, 0x6A96, 0x1A71, 0x0A50, 0x3A33, 0x2A12,
    0xDBFD, 0xCBDC, 0xFBBF, 0xEB9E, 0x9B79, 0x8B58, 0xBB3B, 0xAB1A,
    0x6CA6, 0x7C87, 0x4CE4, 0x5CC5, 0x2C22, 0x3C03, 0x0C60, 0x1C41,
    0xEDAE, 0xFD8F, 0xCDEC, 0xDDCD, 0xAD2A, 0xBD0B, 0x8D68, 0x9D49,
    0x7E97, 0x6EB6, 0x5ED5, 0x4EF4, 0x3E13, 0x2E32, 0x1E51, 0x0E70,
    0xFF9F, 0xEFBE, 0xDFDD, 0xCFFC, 0xBF1B, 0xAF3A, 0x9F59, 0x8F78,
    0x9188, 0x81A9, 0xB1CA, 0xA1EB, 0xD10C, 0xC12D, 0xF14E, 0xE16F,
    0x1080, 0x00A1, 0x30C2, 0x20E3, 0x5004, 0x4025, 0x7046, 0x6067,
    0x83B9, 0x9398, 0xA3FB, 0xB3DA, 0xC33D, 0xD31C, 0xE37F, 0xF35E,
    0x02B1, 0x1290, 0x22F3, 0x32D2, 0x4235, 0x5214, 0x6277, 0x7256,
    0xB5EA, 0xA5CB, 0x95A8, 0x8589, 0xF56E, 0xE54F, 0xD52C, 0xC50D,
    0x34E2, 0x24C3, 0x14A0, 0x0481, 0x7466, 0x6447, 0x5424, 0x4405,
    0xA7DB, 0xB7FA, 0x8799, 0x97B8, 0xE75F, 0xF77E, 0xC71D, 0xD73C,
    0x26D3, 0x36F2, 0x0691, 0x16B0, 0x6657, 0x7676, 0x4615, 0x5634,
    0xD94C, 0xC96D, 0xF90E, 0xE92F, 0x99C8, 0x89E9, 0xB98A, 0xA9AB,
    0x5844, 0x4865, 0x7806, 0x6827, 0x18C0, 0x08E1, 0x3882, 0x28A3,
    0xCB7D, 0xDB5C, 0xEB3F, 0xFB1E, 0x8BF9, 0x9BD8, 0xABBB, 0xBB9A,
    0x4A75, 0x5A54, 0x6A37, 0x7A16, 0x0AF1, 0x1AD0, 0x2AB3, 0x3A92,
    0xFD2E, 0xED0F, 0xDD6C, 0xCD4D, 0xBDAA, 0xAD8B, 0x9DE8, 0x8DC9,
    0x7C26, 0x6C07, 0x5C64, 0x4C45, 0x3CA2, 0x2C83, 0x1CE0, 0x0CC1,
    0xEF1F, 0xFF3E, 0xCF5D, 0xDF7C, 0xAF9B, 0xBFBA, 0x8FD9, 0x9FF8,
    0x6E17, 0x7E36, 0x4E55, 0x5E74, 0x2E93, 0x3EB2, 0x0ED1, 0x1EF0
};

static uint16_t crc16_ccitt(const uint8_t *data, uint32_t len)
{
    uint16_t crc = 0xFFFFu;

    for (uint32_t i = 0u; i < len; i++)
    {
        crc = (uint16_t)((crc << 8) ^ s_crc16_table[((crc >> 8) ^ data[i]) & 0xFFu]);
    }
    return crc;
}

/* Token-safe fault name for STATUS; the host watches for sync-clock. */
static const char *net_fault_name(void)
{
    const char *reason;

    if (!Acq_HasFault())
    {
        return "none";
    }

    reason = Acq_GetFaultReason();
    return ((reason != NULL) && (strcmp(reason, "SYNC CLOCK") == 0)) ? "sync-clock"
                                                                     : "acq";
}

static void send_reply(const ip_addr_t *addr, uint16_t port, const char *msg)
{
    const size_t len = strlen(msg);
    struct pbuf *p = pbuf_alloc(PBUF_TRANSPORT, (u16_t)len, PBUF_RAM);
    if (p == NULL)
    {
        return;
    }

    if (pbuf_take(p, msg, (u16_t)len) == ERR_OK)
    {
        (void)udp_sendto(s_pcb, p, addr, port);
    }
    pbuf_free(p);
}

/* Build the HELLO reply and return its length. Line oriented so it stays
   readable from netcat and needs no parser state on the host. */
static uint16_t hello_build(void)
{
    const AcqChannelDesc *desc = Acq_ChannelDescriptors();
    size_t off;
    int n;

    n = snprintf(s_hello, sizeof(s_hello),
                 "HELLO stm32-daq fw=%s proto=%u ch=%u frames=%u rate=%lu "
                 "dio=%u board=%s clock=%s up=%lus",
                 NET_FIRMWARE_VERSION, (unsigned)NET_PROTOCOL_VERSION,
                 (unsigned)ACQ_CHANNELS, (unsigned)ACQ_BLOCK_FRAMES,
                 (unsigned long)Acq_GetRate(), (unsigned)ACQ_DIO_BITS,
                 ip4addr_ntoa(netif_ip4_addr(&gnetif)),
                 ClockSync_RoleName(ClockSync_Role()),
                 (unsigned long)(HAL_GetTick() / 1000u));
    if (n < 0)
    {
        s_hello[0] = '\0';
        return 0u;
    }
    off = (size_t)n;
    if (off >= sizeof(s_hello))
    {
        off = sizeof(s_hello) - 1u;
    }

    for (uint32_t i = 0u; i < ACQ_CHANNELS; i++)
    {
        if ((sizeof(s_hello) - off) < 12u)
        {
            break;
        }
        n = snprintf(&s_hello[off], sizeof(s_hello) - off, "\nCH %lu %s %s %u",
                     (unsigned long)i, desc[i].name, desc[i].unit,
                     (unsigned)desc[i].scale_uv);
        if (n < 0)
        {
            break;
        }
        if ((size_t)n >= (sizeof(s_hello) - off))
        {
            off = sizeof(s_hello) - 1u;
            break;
        }
        off += (size_t)n;
    }

    if ((sizeof(s_hello) - off) >= 8u)
    {
        n = snprintf(&s_hello[off], sizeof(s_hello) - off, "\nCHEND");
        if ((n > 0) && ((size_t)n < (sizeof(s_hello) - off)))
        {
            off += (size_t)n;
        }
    }

    return (uint16_t)off;
}

bool Net_Init(void)
{
    if (s_pcb != NULL)
    {
        return true;
    }

    s_pcb = udp_new();
    if (s_pcb == NULL)
    {
        return false;
    }

    if (udp_bind(s_pcb, IP_ADDR_ANY, NET_CONTROL_PORT) != ERR_OK)
    {
        udp_remove(s_pcb);
        s_pcb = NULL;
        return false;
    }

    udp_recv(s_pcb, udp_recv_cb, NULL);

    IP4_ADDR((ip4_addr_t *)&s_dest, 192, 168, 1, 106);
    s_dest_port = NET_DATA_PORT;
    return true;
}

bool Net_IsLinkUp(void)
{
    return !s_test_link_down && netif_is_link_up(&gnetif);
}

void Net_TestLinkDown(bool down)
{
    s_test_link_down = down;
}

bool Net_IsStreaming(void)
{
    return s_streaming && Net_IsLinkUp();
}

bool Net_Start(const char *ip, uint16_t port)
{
    if (!Net_IsLinkUp())
    {
        s_start_rejects++;
        return false;
    }

    if ((ip != NULL) && (ip[0] != '\0'))
    {
        ip4_addr_t parsed;
        if (ip4addr_aton(ip, &parsed) != 1)
        {
            return false;
        }
        memcpy(&s_dest, &parsed, sizeof(parsed));
    }

    if (port != 0u)
    {
        s_dest_port = port;
    }
    else if (s_dest_port == 0u)
    {
        s_dest_port = NET_DATA_PORT;
    }

    s_streaming = true;
    return true;
}

void Net_Stop(void)
{
    s_streaming = false;
}

void Net_SendBlock(const AcqBlock *block)
{
    if (!s_streaming || (block == NULL))
    {
        return;
    }

    if (!Net_IsLinkUp())
    {
        s_link_unavailable++;
        return;
    }

    if ((int32_t)(HAL_GetTick() - s_test_skip_until) < 0)
    {
        s_test_skip++;
        s_skipped++;
        return;
    }

    DaqHeader header;
    memset(&header, 0, sizeof(header));
    memcpy(header.magic, "DAQ1", 4u);
    header.version = NET_PROTOCOL_VERSION;
    header.header_len = (uint8_t)sizeof(header);
    header.flags = (uint16_t)(NET_FLAG_STREAMING | NET_FLAG_TICK_VALID |
                              ((uint16_t)ClockSync_Role() << NET_FLAG_ROLE_SHIFT));
    header.sequence = s_sequence;
    header.timestamp_ms = block->timestamp_ms;
    header.sample_rate_hz = Acq_GetRate();
    header.channels = ACQ_CHANNELS;
    header.frames = ACQ_BLOCK_FRAMES;
    header.payload_bytes = (uint16_t)(sizeof(block->samples) + sizeof(block->dio));
    header.crc16 = crc16_ccitt((const uint8_t *)block->samples,
                               (uint32_t)header.payload_bytes);
    header.sync_tick = block->sync_tick;

    const uint16_t total = (uint16_t)(sizeof(header) + header.payload_bytes);
    struct pbuf *p = pbuf_alloc(PBUF_TRANSPORT, total, PBUF_RAM);
    if (p == NULL)
    {
        s_pbuf_alloc_fail++;
        s_skipped++;
        return;
    }

    memcpy(p->payload, &header, sizeof(header));
    memcpy((uint8_t *)p->payload + sizeof(header), block->samples,
           header.payload_bytes);

    const err_t err = udp_sendto(s_pcb, p, &s_dest, s_dest_port);
    pbuf_free(p);

    if (err == ERR_OK)
    {
        s_sequence++;
        s_tx_packets++;
    }
    else
    {
        s_udp_send_fail++;
        s_skipped++;
    }
}

void Net_GetStats(NetStats *out)
{
    out->link_up = Net_IsLinkUp();
    out->streaming = s_streaming && out->link_up;
    out->tx_packets = s_tx_packets;
    out->skipped = s_skipped;
    out->test_skip = s_test_skip;
    out->pbuf_alloc_fail = s_pbuf_alloc_fail;
    out->udp_send_fail = s_udp_send_fail;
    out->link_unavailable = s_link_unavailable;
    out->start_rejects = s_start_rejects;
    memcpy(out->dest_ip, &s_dest, sizeof(out->dest_ip));
    memcpy(out->board_ip, netif_ip4_addr(&gnetif), sizeof(out->board_ip));
    out->dest_port = s_dest_port;
}

void Net_ResetStats(void)
{
    s_tx_packets = 0u;
    s_skipped = 0u;
    s_test_skip = 0u;
    s_pbuf_alloc_fail = 0u;
    s_udp_send_fail = 0u;
    s_link_unavailable = 0u;
    s_start_rejects = 0u;
}

void Net_TestSkip(uint32_t ms)
{
    s_test_skip_until = HAL_GetTick() + ms;
}

static void udp_recv_cb(void *arg, struct udp_pcb *pcb, struct pbuf *p,
                        const ip_addr_t *addr, u16_t port)
{
    (void)arg;
    (void)pcb;

    char cmd[64];
    u16_t len = p->len;
    if (len >= (u16_t)sizeof(cmd))
    {
        len = (u16_t)(sizeof(cmd) - 1u);
    }
    (void)pbuf_copy_partial(p, cmd, len, 0u);
    cmd[len] = '\0';

    while ((len > 0u) && ((cmd[len - 1u] == '\r') || (cmd[len - 1u] == '\n') ||
                          (cmd[len - 1u] == ' ')))
    {
        cmd[--len] = '\0';
    }

    if ((strcasecmp(cmd, "START") == 0) ||
        (strncasecmp(cmd, "START ", 6u) == 0))
    {
        uint16_t requested = NET_DATA_PORT;
        bool port_ok = true;

        if (len > 5u)
        {
            const char *p = cmd + 5;
            while ((*p == ' ') || (*p == '\t'))
            {
                p++;
            }
            uint32_t value = 0u;
            if (!Num_ParseU32(p, &value) || (value < 1024u) || (value > 65535u))
            {
                port_ok = false;
            }
            else
            {
                requested = (uint16_t)value;
            }
        }

        if (!port_ok)
        {
            send_reply(addr, port, "ERR PORT");
        }
        else if (!Net_IsLinkUp())
        {
            s_start_rejects++;
            send_reply(addr, port, "ERR LINK DOWN");
        }
        else
        {
            memcpy(&s_dest, addr, sizeof(s_dest));
            s_dest_port = requested;
            s_streaming = true;

            char reply[80];
            (void)snprintf(reply, sizeof(reply), "OK START %s:%u",
                           ip4addr_ntoa((const ip4_addr_t *)addr),
                           (unsigned)requested);
            send_reply(addr, port, reply);
        }
    }
    else if (strcasecmp(cmd, "STOP") == 0)
    {
        s_streaming = false;
        send_reply(addr, port, "OK STOP");
    }
    else if (strcasecmp(cmd, "STATUS") == 0)
    {
        char reply[320];
        (void)snprintf(reply, sizeof(reply),
                       "STATUS link=%s stream=%s tx=%lu skip=%lu "
                       "test_skip=%lu pbuf_alloc_fail=%lu udp_send_fail=%lu "
                       "link_unavailable=%lu channels=%u "
                       "rate=%lu port=%u clock=%s tick=%lu fault=%s",
                       Net_IsLinkUp() ? "up" : "down",
                       Net_IsStreaming() ? "on" : "off",
                       (unsigned long)s_tx_packets,
                       (unsigned long)s_skipped,
                       (unsigned long)s_test_skip,
                       (unsigned long)s_pbuf_alloc_fail,
                       (unsigned long)s_udp_send_fail,
                       (unsigned long)s_link_unavailable,
                       (unsigned)ACQ_CHANNELS,
                       (unsigned long)Acq_GetRate(),
                       (unsigned)s_dest_port,
                       ClockSync_RoleName(ClockSync_Role()),
                       (unsigned long)ClockSync_Tick(),
                       net_fault_name());
        send_reply(addr, port, reply);
    }
    else if ((strcasecmp(cmd, "HELLO") == 0) || (strcasecmp(cmd, "INFO") == 0))
    {
        const uint16_t len = hello_build();
        if (len != 0u)
        {
            send_reply(addr, port, s_hello);
        }
    }
    else if (strncasecmp(cmd, "RATE ", 5u) == 0)
    {
        const char *p = cmd + 5;
        while ((*p == ' ') || (*p == '\t'))
        {
            p++;
        }
        uint32_t hz = 0u;
        const bool valid = Num_ParseU32(p, &hz);

        if (ClockSync_Role() == CLOCK_ROLE_SLAVE)
        {
            send_reply(addr, port, "ERR RATE (the master owns the rate)");
        }
        else if (s_streaming)
        {
            send_reply(addr, port, "ERR RATE BUSY");
        }
        else if (!valid || !Acq_SetRate(hz))
        {
            send_reply(addr, port, "ERR RATE (10000, 5000, 2000, 1000)");
        }
        else
        {
            char reply[48];
            (void)snprintf(reply, sizeof(reply), "OK RATE %lu",
                           (unsigned long)Acq_GetRate());
            send_reply(addr, port, reply);
        }
    }
    else if ((strcasecmp(cmd, "SYNC") == 0) ||
             (strncasecmp(cmd, "SYNC ", 5u) == 0))
    {
        char reply[200];
        (void)ClockSync_Execute((cmd[4] == '\0') ? "" : (cmd + 5), reply,
                                sizeof(reply));
        send_reply(addr, port, reply);
    }
    else if ((strcasecmp(cmd, "SIG") == 0) ||
             (strncasecmp(cmd, "SIG ", 4u) == 0))
    {
        char reply[160];
        (void)SigGen_Execute((cmd[3] == '\0') ? "" : (cmd + 4),
                             reply, sizeof(reply));
        send_reply(addr, port, reply);
    }
    else if ((strcasecmp(cmd, "DIO") == 0) ||
             (strncasecmp(cmd, "DIO ", 4u) == 0))
    {
        char reply[96];
        (void)Dio_Execute((cmd[3] == '\0') ? "" : (cmd + 4),
                          reply, sizeof(reply));
        send_reply(addr, port, reply);
    }
    else if (cmd[0] != '\0')
    {
        send_reply(addr, port, "ERR UNKNOWN");
    }

    pbuf_free(p);
}
