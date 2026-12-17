/**
 * @file    app.c
 * @brief   Application orchestration for the STM32-DAQ.
 *
 * main.c (CubeMX) initialises the clocks, GPIO, USART3 and LwIP. This file
 * starts the acquisition engine, the UDP service and the status UI, then
 * runs the cooperative main loop.
 */
#include "app.h"

#include "acq.h"
#include "clock_sync.h"
#include "dio.h"
#include "lwip.h"
#include "main.h"
#include "net_udp.h"
#include "sig_gen.h"
#include "ui.h"

#include <stdio.h>

static UART_HandleTypeDef *s_uart;
static AcqBlock s_last_block;
static bool s_have_block;
static uint32_t s_test_stall_until;

/* newlib retarget: printf() -> _write() -> __io_putchar() */
int __io_putchar(int ch)
{
    if (s_uart == NULL)
    {
        return ch;
    }

    uint8_t byte = (uint8_t)ch;
    (void)HAL_UART_Transmit(s_uart, &byte, 1u, 20u);
    return ch;
}

void App_Init(UART_HandleTypeDef *huart)
{
    s_uart = huart;

    /* Unbuffered stdout so log lines appear immediately on the VCP. */
    (void)setvbuf(stdout, NULL, _IONBF, 0);

    /* The role decides the trigger source, so it is applied before the ADC
       and timer start. */
    (void)ClockSync_Init();

    /* CubeMX has configured PE0-PE15 as pull-down inputs; sync the DIO shadow
       and latch to the safe state. */
    Dio_Init();

    (void)Acq_Init();

    const bool net_ok = Net_Init();

    UI_Init(huart);

    /* UI_Init() clears the external-fault slot, so report a network-init
       failure after it. Acquisition already started above and keeps running;
       only the network fault state is shown. */
    if (!net_ok)
    {
        UI_SetFault("NET init");
    }

    if (!SigGen_Init())
    {
        printf("SIG init failed\r\n");
    }

    if (Acq_HasFault())
    {
        printf("ACQ FAULT: %s\r\n",
               (Acq_GetFaultReason() != NULL) ? Acq_GetFaultReason() : "unknown");
    }
}

void App_Loop(void)
{
    /* Poll LwIP: receive control packets, run timers, check the PHY link. */
    MX_LWIP_Process();

    /* Drain a few blocks per pass. At 250 blocks/s (40-frame blocks) a single
       block per iteration lets the ring overflow, so send up to four and let
       the next pass finish any remainder. */
    if (!App_TestStalled())
    {
        for (uint32_t n = 0u; n < 4u; n++)
        {
            if (!Acq_PopBlock(&s_last_block))
            {
                break;
            }
            s_have_block = true;
            Net_SendBlock(&s_last_block);
        }
    }

    if (Acq_HasFault())
    {
        SigGen_Stop();
    }

    ClockSync_Loop();
    UI_Loop();
}

const AcqBlock *App_GetLastBlock(void)
{
    return s_have_block ? &s_last_block : NULL;
}

void App_TestStall(uint32_t ms)
{
    s_test_stall_until = HAL_GetTick() + ms;
}

bool App_TestStalled(void)
{
    return (int32_t)(HAL_GetTick() - s_test_stall_until) < 0;
}
