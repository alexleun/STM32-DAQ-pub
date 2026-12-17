/**
 * @file    ui.c
 * @brief   LED state machine, serial dashboard, and line-based CLI.
 */
#include "ui.h"

#include "app.h"
#include "acq.h"
#include "clock_sync.h"
#include "dio.h"
#include "main.h"
#include "net_udp.h"
#include "num_parse.h"
#include "sig_gen.h"
#include "lan8742.h"

/* PHY object owned by LWIP/Target/ethernetif.c (CubeMX-generated). */
extern lan8742_Object_t LAN8742;

static const char *ui_phy_link(void)
{
    switch (LAN8742_GetLinkState(&LAN8742))
    {
    case LAN8742_STATUS_100MBITS_FULLDUPLEX: return "100F";
    case LAN8742_STATUS_100MBITS_HALFDUPLEX: return "100H";
    case LAN8742_STATUS_10MBITS_FULLDUPLEX:  return "10F";
    case LAN8742_STATUS_10MBITS_HALFDUPLEX:  return "10H";
    case LAN8742_STATUS_LINK_DOWN:           return "DOWN";
    default:                                 return "?";
    }
}

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#define RX_RING_SIZE        128u
#define CMD_MAX             64u
#define STATUS_MS           2000u
#define HEARTBEAT_MS        500u
#define ACQ_LED_MS          250u
#define LINK_LED_MS         500u
#define FAULT_LED_MS        100u
#define FAULT_REPORT_MS     1000u
#define BUTTON_SAMPLE_MS    5u
#define BUTTON_DEBOUNCE_MS  30u
#define LONG_PRESS_MS       2000u
#define SHORT_PRESS_MAX_MS  1000u
#define DEBUG_MAX_MS        3600000u

/* B1 is on PC13 (SB173 ON / SB180 OFF). PA0 belongs to the shared clock bus, so
   it is not polled as a button any more. */
#define UI_BTN_PC13_PORT    GPIOC
#define UI_BTN_PC13_PIN     GPIO_PIN_13

static UART_HandleTypeDef *s_uart;
static uint8_t s_rx_byte;
static volatile uint8_t s_rx_ring[RX_RING_SIZE];
static volatile uint16_t s_rx_head;
static volatile uint16_t s_rx_tail;

static char s_cmd[CMD_MAX];
static uint16_t s_cmd_len;

static bool s_dashboard;
static const char *s_external_fault;

static uint32_t s_last_status_ms;
static uint32_t s_last_fault_ms;
static uint32_t s_last_produced;
static uint32_t s_led1_ms;
static uint32_t s_led2_ms;
static uint32_t s_led3_ms;
static uint32_t s_fault_led_ms;

static uint32_t s_btn_sample_ms;
static uint32_t s_btn_change_ms;
static uint32_t s_btn_press_ms;
static bool s_btn_raw;
static bool s_btn_stable;
static bool s_btn_long_fired;
static uint32_t s_btn_press_count;

static void ui_leds_off(void)
{
    HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_RESET);
}

static bool ui_button_down(void)
{
    /* B1 on this board is active-high: CubeMX configures PC13 as EXTI rising
       with no pull, and the board provides an external pull-down. */
    return (HAL_GPIO_ReadPin(UI_BTN_PC13_PORT, UI_BTN_PC13_PIN) == GPIO_PIN_SET);
}

static const char *ui_fault_reason(void)
{
    if (Acq_HasFault())
    {
        return Acq_GetFaultReason();
    }
    return s_external_fault;
}

static void ui_print_help(void)
{
    printf("\r\nCommands:\r\n");
    printf("  help                      this list\r\n");
    printf("  status                    detailed snapshot\r\n");
    printf("  stream start [ip] [port]  start UDP stream (default %s:%u)\r\n",
           NET_DEFAULT_IP, (unsigned)NET_DATA_PORT);
    printf("  stream stop               stop UDP stream\r\n");
    printf("  ui compact|dashboard      select display mode\r\n");
    printf("  rate <hz>                 set trigger rate (10000/5000/2000/1000)\r\n");
    printf("  sync [status]             shared clock role, tick and latch\r\n");
    printf("  sync role <r>             standalone, master or slave\r\n");
    printf("  sync arm                  emit one SYNC pulse (master only)\r\n");
    printf("  sync rate <hz>            rate label on a slave\r\n");
    printf("  reset                     reset visible counters\r\n");
    printf("  debug fault               inject acquisition fault (reset to recover)\r\n");
    printf("  debug stall <ms>          pause acquisition drain (ring overflow test)\r\n");
    printf("  debug txskip <ms>         simulate UDP TX backpressure\r\n");
    printf("  debug linkdown            simulate link down (control path stays up)\r\n");
    printf("  debug linkup              restore simulated link state\r\n");
    printf("  debug sig on|off          alias for the 122 Hz ramp on PA4\r\n");
    printf("  sig [status]              signal generator state\r\n");
    printf("  sig on|off                enable or disable the PA4 output\r\n");
    printf("  sig wave <name>           sine, triangle, ramp, square, saw or dc\r\n");
    printf("  sig freq <hz>             frequency 1.000-10000.000 Hz\r\n");
    printf("  sig amp <counts>          peak amplitude 0-2047\r\n");
    printf("  sig offset <counts>       offset 0-4095\r\n");
    printf("  sig reset                 sine 1 kHz, output off\r\n");
    printf("  dio [status]              DIO0-DIO15 state (PE0-PE15)\r\n");
    printf("  dio dir <mask>            1=output, 0=input (16-bit hex)\r\n");
    printf("  dio out <mask>            write the output latch\r\n");
    printf("  dio set|clr <mask>        set or clear output latch bits\r\n");
    printf("  dio read                  sample all 16 pin levels\r\n");
    printf("  dio pull <down|up|none>   input pull mode\r\n");
    printf("  dio reset                 all inputs, pull-down, latch 0\r\n");
}

static void ui_print_banner(void)
{
    NetStats n;
    Net_GetStats(&n);

    printf("\r\n============================================================\r\n");
    printf(" STM32-DAQ  NUCLEO-F746ZG  STM32F746ZGTx\r\n");
    printf(" Clock 72 MHz | UART 115200 | IP %u.%u.%u.%u\r\n",
           n.board_ip[0], n.board_ip[1], n.board_ip[2], n.board_ip[3]);
    printf(" ACQ %lu Hz x %u ch (A0-A14,VREF,TEMP) | UDP %u/%u\r\n",
           (unsigned long)Acq_GetRate(), (unsigned)ACQ_CHANNELS,
           (unsigned)NET_CONTROL_PORT, (unsigned)NET_DATA_PORT);
    printf(" Clock bus CLK=PA0 SYNC=PF14 | role %s\r\n",
           ClockSync_RoleName(ClockSync_Role()));
    printf(" LEDs: LD1 life  LD2 acquisition  LD3 link/stream\r\n");
    printf(" Type 'help' for commands.\r\n");
    printf("============================================================\r\n");

    if (!Acq_IsRunning())
    {
        printf("ACQ: not running (%s)\r\n",
               (ui_fault_reason() != NULL) ? ui_fault_reason() : "unknown");
    }
}

static void ui_print_detailed(void)
{
    AcqStats a;
    NetStats n;
    const AcqBlock *b = App_GetLastBlock();
    const uint32_t now = HAL_GetTick();

    Acq_GetStats(&a);
    Net_GetStats(&n);

    printf("\r\nuptime : %lu.%03lu s\r\n",
           (unsigned long)(now / 1000u), (unsigned long)(now % 1000u));
    printf("acq    : %s  produced=%lu consumed=%lu dropped=%lu ring=%lu errors=%lu\r\n",
           Acq_IsRunning() ? "running" : "stopped",
           (unsigned long)a.produced, (unsigned long)a.consumed,
           (unsigned long)a.dropped, (unsigned long)a.ring_used,
           (unsigned long)a.dma_errors);
    printf("rate   : %lu Hz (presets 10000/5000/2000/1000)\r\n",
           (unsigned long)Acq_GetRate());
    printf("net    : link=%s stream=%s tx=%lu skip=%lu test_skip=%lu "
           "pbuf_alloc_fail=%lu udp_send_fail=%lu link_unavailable=%lu "
           "dst=%u.%u.%u.%u:%u\r\n",
           n.link_up ? "up" : "down", n.streaming ? "on" : "off",
           (unsigned long)n.tx_packets, (unsigned long)n.skipped,
           (unsigned long)n.test_skip, (unsigned long)n.pbuf_alloc_fail,
           (unsigned long)n.udp_send_fail, (unsigned long)n.link_unavailable,
           n.dest_ip[0], n.dest_ip[1], n.dest_ip[2], n.dest_ip[3],
           (unsigned)n.dest_port);
    printf("button : presses=%lu PC13=%d\r\n",
           (unsigned long)s_btn_press_count,
           (HAL_GPIO_ReadPin(UI_BTN_PC13_PORT, UI_BTN_PC13_PIN) == GPIO_PIN_SET) ? 1 : 0);
    {
        char sync[160];
        (void)ClockSync_Execute("status", sync, sizeof(sync));
        printf("clock  : %s\r\n", sync + 5);
    }
    {
        char sig[96];
        (void)SigGen_Status(sig, sizeof(sig));
        printf("sig    : %s\r\n", sig + 4);
    }
    {
        char dio[96];
        (void)Dio_Status(dio, sizeof(dio));
        printf("dio    : %s\r\n", dio + 4);
    }

    if (b != NULL)
    {
        printf("last   : seq=%lu t=%lu ms  A0=%u A1=%u A2=%u A3=%u A4=%u A5=%u\r\n",
               (unsigned long)b->sequence, (unsigned long)b->timestamp_ms,
               b->samples[0], b->samples[1], b->samples[2],
               b->samples[3], b->samples[4], b->samples[5]);
        printf("         A6=%u A7=%u A8=%u A9=%u A10=%u A11=%u\r\n",
               b->samples[6], b->samples[7], b->samples[8],
               b->samples[9], b->samples[10], b->samples[11]);
        printf("         A12=%u A13=%u A14=%u\r\n",
               b->samples[12], b->samples[13], b->samples[14]);
        printf("         vref=%u temp=%u\r\n",
               b->samples[ACQ_CH_VREF], b->samples[ACQ_CH_TEMP]);
    }

    if (ui_fault_reason() != NULL)
    {
        printf("fault  : %s\r\n", ui_fault_reason());
    }
}

static void ui_print_status(void)
{
    AcqStats a;
    NetStats n;
    const AcqBlock *b = App_GetLastBlock();
    const uint32_t now = HAL_GetTick();
    const uint32_t dt = now - s_last_status_ms;

    Acq_GetStats(&a);
    Net_GetStats(&n);

    const uint32_t frames = (a.produced - s_last_produced) * ACQ_BLOCK_FRAMES;
    const uint32_t rate = (dt != 0u) ? ((frames * 1000u) / dt) : 0u;
    const unsigned vref = (b != NULL) ? b->samples[ACQ_CH_VREF] : 0u;
    const unsigned temp = (b != NULL) ? b->samples[ACQ_CH_TEMP] : 0u;
    char sig[48];
    char clk[48];
    (void)SigGen_StatusShort(sig, sizeof(sig));
    if (ClockSync_Role() == CLOCK_ROLE_STANDALONE)
    {
        clk[0] = '\0';
    }
    else
    {
        (void)snprintf(clk, sizeof(clk), " clock=%s tick=%lu",
                       ClockSync_RoleName(ClockSync_Role()),
                       (unsigned long)ClockSync_Tick());
    }

    if (s_dashboard)
    {
        printf("\033[2J\033[H");
        printf("STM32-DAQ  NUCLEO-F746ZG                 uptime %lu.%03lu s\r\n",
               (unsigned long)(now / 1000u), (unsigned long)(now % 1000u));
        printf("------------------------------------------------------------\r\n");
        printf("ACQ   %5lu Hz   %u ch   blocks %lu   drops %lu   errors %lu\r\n",
               (unsigned long)rate, (unsigned)ACQ_CHANNELS,
               (unsigned long)a.produced, (unsigned long)a.dropped,
               (unsigned long)a.dma_errors);
        printf("NET   %-4s      %u.%u.%u.%u   stream %-3s  tx %lu   skip %lu\r\n",
               n.link_up ? "UP" : "DOWN",
               n.board_ip[0], n.board_ip[1], n.board_ip[2], n.board_ip[3],
               n.streaming ? "ON" : "OFF",
               (unsigned long)n.tx_packets, (unsigned long)n.skipped);
        printf("LEDs  LD1 life   LD2 acquisition   LD3 link/stream\r\n");
        if (clk[0] != '\0')
        {
            printf("CLK   %s\r\n", clk + 1);
        }
        printf("      vref %u  temp %u   %s\r\n", vref, temp, sig);
        printf("> \r\n");
    }
    else
    {
        printf("[%5lu.%03lu] ACQ %5luHz blk=%lu drop=%lu err=%lu | "
               "NET %s stream=%s tx=%lu skip=%lu | vref=%u temp=%u phy=%s%s | %s\r\n",
               (unsigned long)(now / 1000u), (unsigned long)(now % 1000u),
               (unsigned long)rate, (unsigned long)a.produced,
               (unsigned long)a.dropped, (unsigned long)a.dma_errors,
               n.link_up ? "up" : "down", n.streaming ? "on" : "off",
               (unsigned long)n.tx_packets, (unsigned long)n.skipped,
               vref, temp, ui_phy_link(), clk, sig);
    }

    s_last_status_ms = now;
    s_last_produced = a.produced;
}

static void ui_toggle_mode(void)
{
    s_dashboard = !s_dashboard;
    if (!s_dashboard)
    {
        printf("\r\n");
    }
    printf("UI mode: %s\r\n", s_dashboard ? "dashboard" : "compact");
}

static void ui_execute_command(void)
{
    s_cmd[s_cmd_len] = '\0';

    char *cmd = s_cmd;
    while ((*cmd == ' ') || (*cmd == '\t'))
    {
        cmd++;
    }

    if (cmd[0] == '\0')
    {
        return;
    }

    if (strcasecmp(cmd, "help") == 0)
    {
        ui_print_help();
    }
    else if (strcasecmp(cmd, "status") == 0)
    {
        ui_print_detailed();
    }
    else if (strcasecmp(cmd, "rate") == 0)
    {
        printf("OK rate %lu Hz\r\n", (unsigned long)Acq_GetRate());
    }
    else if (strncasecmp(cmd, "rate ", 5u) == 0)
    {
        char *save = NULL;
        char *arg = strtok_r(cmd + 5, " \t", &save);
        char *extra = strtok_r(NULL, " \t", &save);
        uint32_t hz = 0u;

        if (ClockSync_Role() == CLOCK_ROLE_SLAVE)
        {
            printf("ERR rate (the master owns the rate; use sync rate)\r\n");
        }
        else if (Net_IsStreaming())
        {
            printf("ERR rate busy (stop the stream first)\r\n");
        }
        else if ((arg == NULL) || (extra != NULL) || !Num_ParseU32(arg, &hz) ||
                 !Acq_SetRate(hz))
        {
            printf("ERR rate expects 10000, 5000, 2000 or 1000\r\n");
        }
        else
        {
            printf("OK rate %lu Hz\r\n", (unsigned long)Acq_GetRate());
        }
    }
    else if (strcasecmp(cmd, "reset") == 0)
    {
        Acq_ResetStats();
        Net_ResetStats();
        s_last_produced = 0u;
        s_last_status_ms = HAL_GetTick();
        printf("OK reset\r\n");
    }
    else if (strncasecmp(cmd, "ui ", 3u) == 0)
    {
        const char *mode = cmd + 3;
        if (strcasecmp(mode, "compact") == 0)
        {
            s_dashboard = false;
            printf("OK ui compact\r\n");
        }
        else if (strcasecmp(mode, "dashboard") == 0)
        {
            s_dashboard = true;
            printf("OK ui dashboard\r\n");
        }
        else
        {
            printf("ERR ui expects compact or dashboard\r\n");
        }
    }
    else if (strncasecmp(cmd, "stream ", 7u) == 0)
    {
        char *save = NULL;
        char *sub = strtok_r(cmd + 7, " \t", &save);
        if ((sub != NULL) && (strcasecmp(sub, "start") == 0))
        {
            char *ip = strtok_r(NULL, " \t", &save);
            char *port = strtok_r(NULL, " \t", &save);
            char *extra = strtok_r(NULL, " \t", &save);
            uint32_t port_value = NET_DATA_PORT;
            bool port_ok = (extra == NULL);

            if (port_ok && (port != NULL) &&
                (!Num_ParseU32(port, &port_value) ||
                 (port_value < 1024u) || (port_value > 65535u)))
            {
                port_ok = false;
            }

            if (!port_ok)
            {
                printf("ERR stream start port 1024-65535\r\n");
            }
            else if (Net_Start(ip, (uint16_t)port_value))
            {
                printf("OK stream -> %s:%u\r\n",
                       (ip != NULL) ? ip : NET_DEFAULT_IP, (unsigned)port_value);
            }
            else
            {
                printf("ERR stream start failed (link down or bad IP)\r\n");
            }
        }
        else if ((sub != NULL) && (strcasecmp(sub, "stop") == 0))
        {
            Net_Stop();
            printf("OK stream stopped\r\n");
        }
        else
        {
            printf("ERR stream expects start or stop\r\n");
        }
    }
    else if ((strcasecmp(cmd, "sync") == 0) ||
             (strncasecmp(cmd, "sync ", 5u) == 0))
    {
        char reply[200];
        (void)ClockSync_Execute((cmd[4] == '\0') ? "" : (cmd + 5), reply,
                                sizeof(reply));
        printf("%s\r\n", reply);
    }
    else if ((strcasecmp(cmd, "sig") == 0) ||
             (strncasecmp(cmd, "sig ", 4u) == 0))
    {
        char reply[160];
        (void)SigGen_Execute((cmd[3] == '\0') ? "" : (cmd + 4),
                             reply, sizeof(reply));
        printf("%s\r\n", reply);
    }
    else if ((strcasecmp(cmd, "dio") == 0) ||
             (strncasecmp(cmd, "dio ", 4u) == 0))
    {
        char reply[96];
        (void)Dio_Execute((cmd[3] == '\0') ? "" : (cmd + 4),
                          reply, sizeof(reply));
        printf("%s\r\n", reply);
    }
    else if (strncasecmp(cmd, "debug ", 6u) == 0)
    {
        char *save = NULL;
        char *sub = strtok_r(cmd + 6, " \t", &save);

        if ((sub != NULL) && (strcasecmp(sub, "fault") == 0))
        {
            Acq_TestFault("TEST fault");
            printf("OK debug fault injected; reset the board to recover\r\n");
        }
        else if ((sub != NULL) &&
                 ((strcasecmp(sub, "stall") == 0) || (strcasecmp(sub, "txskip") == 0)))
        {
            char *arg = strtok_r(NULL, " \t", &save);
            char *extra = strtok_r(NULL, " \t", &save);
            uint32_t ms = 1000u;
            bool valid = (extra == NULL);

            if (valid && (arg != NULL) &&
                (!Num_ParseU32(arg, &ms) || (ms > DEBUG_MAX_MS)))
            {
                valid = false;
            }

            if (!valid)
            {
                printf("ERR debug stall/txskip expects 0-%lu ms\r\n",
                       (unsigned long)DEBUG_MAX_MS);
            }
            else if (strcasecmp(sub, "stall") == 0)
            {
                App_TestStall(ms);
                printf("OK debug stall %lu ms\r\n", (unsigned long)ms);
            }
            else
            {
                Net_TestSkip(ms);
                printf("OK debug txskip %lu ms\r\n", (unsigned long)ms);
            }
        }
        else if ((sub != NULL) && (strcasecmp(sub, "linkdown") == 0))
        {
            Net_TestLinkDown(true);
            printf("OK debug linkdown (simulated)\r\n");
        }
        else if ((sub != NULL) && (strcasecmp(sub, "linkup") == 0))
        {
            Net_TestLinkDown(false);
            printf("OK debug linkup\r\n");
        }
        else if ((sub != NULL) && (strcasecmp(sub, "sig") == 0))
        {
            char *arg = strtok_r(NULL, " \t", &save);

            if ((arg != NULL) && (strcasecmp(arg, "on") == 0))
            {
                SigGen_SkewPreset();
                if (SigGen_Start())
                {
                    printf("OK sig on (triangle 122.07 Hz, 1 count/us)\r\n");
                }
                else
                {
                    printf("ERR sig start failed\r\n");
                }
            }
            else if ((arg != NULL) && (strcasecmp(arg, "off") == 0))
            {
                SigGen_Stop();
                printf("OK sig off\r\n");
            }
            else
            {
                printf("ERR debug sig expects on or off\r\n");
            }
        }
        else
        {
            printf("ERR debug expects fault, stall <ms>, txskip <ms>, linkdown, "
                   "linkup, or sig on|off\r\n");
        }
    }
    else
    {
        printf("ERR unknown command. Type 'help'.\r\n");
    }
}

static void ui_process_rx(void)
{
    while (s_rx_tail != s_rx_head)
    {
        const uint8_t c = s_rx_ring[s_rx_tail];
        s_rx_tail = (uint16_t)((s_rx_tail + 1u) % RX_RING_SIZE);

        if ((c == '\r') || (c == '\n'))
        {
            printf("\r\n");
            ui_execute_command();
            s_cmd_len = 0u;
        }
        else if ((c == 8u) || (c == 127u))
        {
            if (s_cmd_len > 0u)
            {
                s_cmd_len--;
                printf("\b \b");
            }
        }
        else if (isprint((int)c) && (s_cmd_len < (CMD_MAX - 1u)))
        {
            s_cmd[s_cmd_len++] = (char)c;
            printf("%c", c);
        }
    }
}

static void ui_process_button(uint32_t now)
{
    if ((uint32_t)(now - s_btn_sample_ms) < BUTTON_SAMPLE_MS)
    {
        return;
    }
    s_btn_sample_ms = now;

    const bool raw = !ui_button_down();
    if (raw != s_btn_raw)
    {
        s_btn_raw = raw;
        s_btn_change_ms = now;
    }

    if (((uint32_t)(now - s_btn_change_ms) >= BUTTON_DEBOUNCE_MS) &&
        (s_btn_stable != s_btn_raw))
    {
        s_btn_stable = s_btn_raw;
        if (!s_btn_stable)
        {
            s_btn_press_ms = now;
            s_btn_long_fired = false;
            s_btn_press_count++;
        }
        else
        {
            const uint32_t held = now - s_btn_press_ms;
            if (!s_btn_long_fired && (held < SHORT_PRESS_MAX_MS))
            {
                ui_toggle_mode();
            }
            s_btn_long_fired = false;
        }
    }

    if (!s_btn_stable && !s_btn_long_fired &&
        ((uint32_t)(now - s_btn_press_ms) >= LONG_PRESS_MS))
    {
        s_btn_long_fired = true;
        ui_print_help();
    }
}

static void ui_process_leds(uint32_t now)
{
    const char *fault = ui_fault_reason();

    if (fault != NULL)
    {
        if ((uint32_t)(now - s_fault_led_ms) >= FAULT_LED_MS)
        {
            s_fault_led_ms = now;
            const GPIO_PinState state =
                (HAL_GPIO_ReadPin(LD1_GPIO_Port, LD1_Pin) == GPIO_PIN_SET)
                    ? GPIO_PIN_RESET : GPIO_PIN_SET;
            HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, state);
            HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, state);
            HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, state);
        }
        return;
    }

    if ((uint32_t)(now - s_led1_ms) >= HEARTBEAT_MS)
    {
        s_led1_ms = now;
        HAL_GPIO_TogglePin(LD1_GPIO_Port, LD1_Pin);
    }

    if (Acq_IsRunning())
    {
        if ((uint32_t)(now - s_led2_ms) >= ACQ_LED_MS)
        {
            s_led2_ms = now;
            HAL_GPIO_TogglePin(LD2_GPIO_Port, LD2_Pin);
        }
    }
    else
    {
        HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
    }

    if (!Net_IsLinkUp())
    {
        HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_RESET);
    }
    else if (Net_IsStreaming())
    {
        HAL_GPIO_WritePin(LD3_GPIO_Port, LD3_Pin, GPIO_PIN_SET);
    }
    else if ((uint32_t)(now - s_led3_ms) >= LINK_LED_MS)
    {
        s_led3_ms = now;
        HAL_GPIO_TogglePin(LD3_GPIO_Port, LD3_Pin);
    }
}

void UI_Init(UART_HandleTypeDef *huart)
{
    GPIO_InitTypeDef gpio = {0};

    s_uart = huart;
    s_rx_head = 0u;
    s_rx_tail = 0u;
    s_cmd_len = 0u;
    s_dashboard = false;
    s_external_fault = NULL;

    ui_leds_off();

    /* The .ioc configures B1 as PC13 EXTI rising with no pull; the board has
       an external pull-down, so B1 is active-high. PA0 is the clock input and
       is owned by clock_sync.c. */
    gpio.Mode = GPIO_MODE_INPUT;

    gpio.Pull = GPIO_NOPULL;
    gpio.Pin = UI_BTN_PC13_PIN;
    HAL_GPIO_Init(UI_BTN_PC13_PORT, &gpio);

    s_btn_raw = !ui_button_down();
    s_btn_stable = s_btn_raw;

    const uint32_t now = HAL_GetTick();
    s_last_status_ms = now;
    s_last_produced = 0u;
    s_last_fault_ms = now;
    s_led1_ms = now;
    s_led2_ms = now;
    s_led3_ms = now;
    s_fault_led_ms = now;
    s_btn_sample_ms = now;
    s_btn_change_ms = now;
    s_btn_press_count = 0u;

    (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);

    HAL_NVIC_SetPriority(USART3_IRQn, 6u, 0u);
    HAL_NVIC_EnableIRQ(USART3_IRQn);

    ui_print_banner();
}

void UI_Loop(void)
{
    const uint32_t now = HAL_GetTick();

    ui_process_rx();
    ui_process_button(now);
    ui_process_leds(now);

    const char *fault = ui_fault_reason();
    if (fault != NULL)
    {
        if ((uint32_t)(now - s_last_fault_ms) >= FAULT_REPORT_MS)
        {
            s_last_fault_ms = now;
            printf("FAULT: %s\r\n", fault);
        }
        return;
    }

    if ((uint32_t)(now - s_last_status_ms) >= STATUS_MS)
    {
        ui_print_status();
    }
}

void UI_SetFault(const char *reason)
{
    s_external_fault = reason;
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart == s_uart)
    {
        const uint16_t next = (uint16_t)((s_rx_head + 1u) % RX_RING_SIZE);
        if (next != s_rx_tail)
        {
            s_rx_ring[s_rx_head] = s_rx_byte;
            s_rx_head = next;
        }
        (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);
    }
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
    if (huart == s_uart)
    {
        (void)HAL_UART_Receive_IT(s_uart, &s_rx_byte, 1u);
    }
}

/* CubeMX does not generate this handler because USART3 RX interrupt was not
   enabled in the .ioc; the UI owns the interrupt-driven console. */
void USART3_IRQHandler(void)
{
    if (s_uart != NULL)
    {
        HAL_UART_IRQHandler(s_uart);
    }
}
