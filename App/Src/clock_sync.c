/**
 * @file    clock_sync.c
 * @brief   Shared sample clock: role state, trigger tick and SYNC arming.
 *
 * PA0 is the CLK line and PF14 the SYNC line. CubeMX configures both as rising
 * edge EXTI inputs with pull-downs at priority 3; a master switches PA0 to TIM2
 * channel 1 alternate function and drives PF14 as a push-pull output at run
 * time. That runtime switch is deliberate: the .ioc can only describe one
 * signal per pin, and every slave needs the EXTI configuration.
 *
 * The tick is a free-running count of accepted triggers. It is never reset by a
 * pulse, so a missed SYNC only invalidates that arm; the host compares epochs to
 * reject a stale latch.
 */
#include "clock_sync.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include "acq.h"
#include "main.h"
#include "net_udp.h"
#include "num_parse.h"

extern TIM_HandleTypeDef htim2;

#define CLOCK_LOSS_MS       10u
#define CLOCK_RATE_WINDOW   1000u

/* The role survives a reset in the RTC backup registers, which are powered by
   the backup domain and are not cleared by NVIC_SystemReset or the debugger's
   reset. A magic value rejects an uninitialised domain. */
#define CLOCK_ROLE_MAGIC    0x53434B31u /* "SCK1" */

static volatile uint8_t s_role;
static volatile uint32_t s_tick;
static volatile uint32_t s_latched;
static volatile uint32_t s_epoch;
static volatile uint32_t s_last_edge_ms;
static volatile bool s_sync_pending;
static volatile bool s_sync_active;
static volatile uint32_t s_sync_release_ms;
static volatile bool s_fault;

static uint32_t s_nominal_rate = ACQ_TRIGGER_HZ;
static uint32_t s_meas_rate;
static uint32_t s_meas_tick;
static uint32_t s_meas_ms;

/* ---- Role persistence --------------------------------------------------- */

static void clock_backup_unlock(void)
{
    __HAL_RCC_PWR_CLK_ENABLE();
    PWR->CR1 |= PWR_CR1_DBP;
    __HAL_RCC_RTC_ENABLE();
}

static uint8_t clock_role_load(void)
{
    uint32_t stored;

    clock_backup_unlock();
    if (RTC->BKP1R != CLOCK_ROLE_MAGIC)
    {
        return (uint8_t)CLOCK_ROLE_STANDALONE;
    }

    stored = RTC->BKP0R;
    return (stored <= (uint32_t)CLOCK_ROLE_SLAVE) ? (uint8_t)stored
                                                  : (uint8_t)CLOCK_ROLE_STANDALONE;
}

static void clock_role_store(uint8_t role)
{
    clock_backup_unlock();
    RTC->BKP0R = (uint32_t)role;
    RTC->BKP1R = CLOCK_ROLE_MAGIC;
}

/* ---- Pins --------------------------------------------------------------- */

static void clock_pins_input(void)
{
    GPIO_InitTypeDef gpio = {0};

    gpio.Mode = GPIO_MODE_IT_RISING;
    gpio.Pull = GPIO_PULLDOWN;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;

    gpio.Pin = CLK_Pin;
    HAL_GPIO_Init(CLK_GPIO_Port, &gpio);

    gpio.Pin = SYNC_Pin;
    HAL_GPIO_Init(SYNC_GPIO_Port, &gpio);
}

static void clock_pins_master(void)
{
    GPIO_InitTypeDef gpio = {0};

    HAL_GPIO_WritePin(SYNC_GPIO_Port, SYNC_Pin, GPIO_PIN_RESET);
    gpio.Pin = SYNC_Pin;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(SYNC_GPIO_Port, &gpio);

    /* PA0 = TIM2_CH1 on AF1. */
    gpio.Pin = CLK_Pin;
    gpio.Mode = GPIO_MODE_AF_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    gpio.Alternate = GPIO_AF1_TIM2;
    HAL_GPIO_Init(CLK_GPIO_Port, &gpio);
}

/* TIM2_CH1 as a 50 % PWM output, phase-locked to the timer update event that
   also triggers the master's own ADC sequence. */
static void clock_pwm_start(void)
{
    TIM_OC_InitTypeDef oc = {0};
    const uint32_t period = __HAL_TIM_GET_AUTORELOAD(&htim2);

    /* HAL_TIM_PWM_Start refuses a channel that is not READY, and
       HAL_TIM_Base_Stop does not reset the channel state. A previous master run
       therefore leaves channel 1 BUSY; stop it first so a role change back to
       master really re-enables CLK. The stop also clears CCxE, so a stale high
       level cannot persist. */
    (void)HAL_TIM_PWM_Stop(&htim2, TIM_CHANNEL_1);

    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = (period + 1u) / 2u;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    oc.OCFastMode = TIM_OCFAST_DISABLE;

    if (HAL_TIM_PWM_ConfigChannel(&htim2, &oc, TIM_CHANNEL_1) == HAL_OK)
    {
        (void)HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);
    }
}

/* ---- Public state ------------------------------------------------------- */

bool ClockSync_Init(void)
{
    const uint32_t now = HAL_GetTick();

    s_role = clock_role_load();
    s_tick = 0u;
    s_latched = 0u;
    s_epoch = 0u;
    s_sync_pending = false;
    s_sync_active = false;
    s_sync_release_ms = 0u;
    s_fault = false;
    s_nominal_rate = ACQ_TRIGGER_HZ;
    s_meas_rate = 0u;
    s_meas_tick = 0u;
    s_meas_ms = now;
    s_last_edge_ms = now;

    if (s_role == (uint8_t)CLOCK_ROLE_MASTER)
    {
        clock_pins_master();
    }
    else
    {
        clock_pins_input();
    }

    return true;
}

ClockRole ClockSync_Role(void)
{
    return (ClockRole)s_role;
}

const char *ClockSync_RoleName(ClockRole role)
{
    switch (role)
    {
    case CLOCK_ROLE_MASTER: return "master";
    case CLOCK_ROLE_SLAVE:  return "slave";
    default:                return "standalone";
    }
}

uint32_t ClockSync_Tick(void)
{
    return s_tick;
}

uint32_t ClockSync_Epoch(void)
{
    return s_epoch;
}

bool ClockSync_HasFault(void)
{
    return s_fault;
}

bool ClockSync_SetRole(ClockRole role, char *reply, size_t len)
{
    if ((role != CLOCK_ROLE_STANDALONE) && (role != CLOCK_ROLE_MASTER) &&
        (role != CLOCK_ROLE_SLAVE))
    {
        (void)snprintf(reply, len, "ERR SYNC ROLE (standalone|master|slave)");
        return false;
    }

    /* A trigger source change while conversions are in flight would leave a
       mismatched half, so the stream and the ADC stop first. */
    Net_Stop();
    Acq_Stop();

    clock_role_store((uint8_t)role);
    s_role = (uint8_t)role;
    s_tick = 0u;
    s_latched = 0u;
    s_epoch = 0u;
    s_sync_pending = false;
    s_sync_active = false;
    s_sync_release_ms = 0u;
    s_fault = false;
    s_last_edge_ms = HAL_GetTick();
    s_nominal_rate = Acq_GetRate();

    if (role == CLOCK_ROLE_MASTER)
    {
        clock_pins_master();
    }
    else
    {
        clock_pins_input();
    }

    if (!Acq_Start())
    {
        (void)snprintf(reply, len, "ERR SYNC ROLE %s: acquisition failed",
                       ClockSync_RoleName(role));
        return false;
    }

    (void)snprintf(reply, len, "OK SYNC ROLE %s counters reset",
                   ClockSync_RoleName(role));
    return true;
}

bool ClockSync_Arm(char *reply, size_t len)
{
    if (s_role != (uint8_t)CLOCK_ROLE_MASTER)
    {
        (void)snprintf(reply, len, "ERR SYNC ARM (only the master can arm)");
        return false;
    }

    if (!Acq_IsRunning())
    {
        (void)snprintf(reply, len, "ERR SYNC ARM (acquisition not running)");
        return false;
    }

    s_sync_pending = true;
    (void)snprintf(reply, len, "OK SYNC ARM pending");
    return true;
}

/* ---- ISR hooks ---------------------------------------------------------- */

void ClockSync_OnTrigger(void)
{
    s_tick++;

    if (s_role != (uint8_t)CLOCK_ROLE_MASTER)
    {
        return;
    }

    if (s_sync_pending)
    {
        s_sync_pending = false;
        s_sync_active = true;
        s_latched = s_tick;
        s_epoch++;
        /* The rising edge must be on the trigger so every board latches the
           same sample. A fixed width keeps the pulse independent of the
           trigger rate. */
        s_sync_release_ms = HAL_GetTick() + 5u;
        HAL_GPIO_WritePin(SYNC_GPIO_Port, SYNC_Pin, GPIO_PIN_SET);
    }
}

void ClockSync_OnClockEdge(void)
{
    if (s_role != (uint8_t)CLOCK_ROLE_SLAVE)
    {
        return;
    }

    s_last_edge_ms = HAL_GetTick();
    if (s_fault)
    {
        return;
    }

    Acq_TriggerFromISR();
}

void ClockSync_OnSyncEdge(void)
{
    if (s_role != (uint8_t)CLOCK_ROLE_SLAVE)
    {
        return;
    }

    s_latched = s_tick;
    s_epoch++;
}

void ClockSync_AcquisitionStarted(void)
{
    if (s_role == (uint8_t)CLOCK_ROLE_MASTER)
    {
        clock_pwm_start();
    }
}

void ClockSync_AcquisitionStopped(void)
{
    if (s_role == (uint8_t)CLOCK_ROLE_MASTER)
    {
        (void)HAL_TIM_PWM_Stop(&htim2, TIM_CHANNEL_1);
    }
}

void ClockSync_OnRateChanged(uint32_t hz)
{
    s_nominal_rate = hz;

    if (s_role == (uint8_t)CLOCK_ROLE_MASTER)
    {
        const uint32_t period = __HAL_TIM_GET_AUTORELOAD(&htim2);
        __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, (period + 1u) / 2u);
    }
}

/* ---- Runtime checks ----------------------------------------------------- */

void ClockSync_Loop(void)
{
    /* Read the ISR-updated timestamp before the tick snapshot: if the edge ISR
       runs between the two reads, s_last_edge_ms can be newer than now and the
       unsigned difference would wrap to a huge value and look like a loss. */
    const uint32_t last_edge = s_last_edge_ms;
    const uint32_t now = HAL_GetTick();

    /* Release SYNC from the main loop so its width does not depend on the
       trigger rate. */
    if (s_sync_active && ((int32_t)(now - s_sync_release_ms) >= 0))
    {
        s_sync_active = false;
        HAL_GPIO_WritePin(SYNC_GPIO_Port, SYNC_Pin, GPIO_PIN_RESET);
    }

    if ((s_role == (uint8_t)CLOCK_ROLE_SLAVE) && !s_fault &&
        ((uint32_t)(now - last_edge) > CLOCK_LOSS_MS))
    {
        /* Do not overwrite an acquisition fault: if the ADC stopped first, that
           reason is the root cause and must stay visible. */
        if (!Acq_HasFault())
        {
            s_fault = true;
            Acq_RaiseFault("SYNC CLOCK");
        }
        else
        {
            s_fault = true;
        }
    }

    if ((uint32_t)(now - s_meas_ms) >= CLOCK_RATE_WINDOW)
    {
        const uint32_t elapsed = now - s_meas_ms;
        const uint32_t delta = s_tick - s_meas_tick;

        s_meas_rate = (uint32_t)(((uint64_t)delta * 1000u) / elapsed);
        s_meas_tick = s_tick;
        s_meas_ms = now;
    }
}

/* ---- Commands ----------------------------------------------------------- */

static void clock_status(char *reply, size_t len)
{
    char latched[16];

    if (s_epoch > 0u)
    {
        (void)snprintf(latched, sizeof(latched), "%lu", (unsigned long)s_latched);
    }
    else
    {
        (void)strcpy(latched, "no");
    }

    (void)snprintf(reply, len,
                   "SYNC role=%s tick=%lu latched=%s epoch=%lu armed=%s rate=%lu "
                   "meas=%lu lost=%s",
                   ClockSync_RoleName((ClockRole)s_role), (unsigned long)s_tick,
                   latched, (unsigned long)s_epoch,
                   (s_epoch > 0u) ? "yes" : "no",
                   (unsigned long)s_nominal_rate, (unsigned long)s_meas_rate,
                   s_fault ? "yes" : "no");
}

bool ClockSync_Execute(const char *args, char *reply, size_t len)
{
    while ((args != NULL) && ((*args == ' ') || (*args == '\t')))
    {
        args++;
    }

    if ((args == NULL) || (*args == '\0') || (strcasecmp(args, "status") == 0))
    {
        clock_status(reply, len);
        return true;
    }

    if (strncasecmp(args, "role ", 5u) == 0)
    {
        const char *name = args + 5;

        while (*name == ' ')
        {
            name++;
        }

        if (strcasecmp(name, "standalone") == 0)
        {
            return ClockSync_SetRole(CLOCK_ROLE_STANDALONE, reply, len);
        }
        if (strcasecmp(name, "master") == 0)
        {
            return ClockSync_SetRole(CLOCK_ROLE_MASTER, reply, len);
        }
        if (strcasecmp(name, "slave") == 0)
        {
            return ClockSync_SetRole(CLOCK_ROLE_SLAVE, reply, len);
        }

        (void)snprintf(reply, len, "ERR SYNC ROLE (standalone|master|slave)");
        return false;
    }

    if (strcasecmp(args, "arm") == 0)
    {
        return ClockSync_Arm(reply, len);
    }

    if (strncasecmp(args, "rate ", 5u) == 0)
    {
        const char *p = args + 5;
        while ((*p == ' ') || (*p == '\t'))
        {
            p++;
        }
        const char *token_end = p;
        while ((*token_end != '\0') && (*token_end != ' ') && (*token_end != '\t'))
        {
            token_end++;
        }
        const size_t token_len = (size_t)(token_end - p);
        while ((*token_end == ' ') || (*token_end == '\t'))
        {
            token_end++;
        }

        char work[24];
        uint32_t hz = 0u;
        if ((token_len == 0u) || (token_len >= sizeof(work)) ||
            (*token_end != '\0'))
        {
            (void)snprintf(reply, len, "ERR SYNC RATE <hz>");
            return false;
        }
        memcpy(work, p, token_len);
        work[token_len] = '\0';
        if (!Num_ParseU32(work, &hz) || (hz == 0u))
        {
            (void)snprintf(reply, len, "ERR SYNC RATE <hz>");
            return false;
        }

        if (s_role == (uint8_t)CLOCK_ROLE_SLAVE)
        {
            /* The slave does not own the rate; this only labels its status and
               packet header. */
            s_nominal_rate = hz;
            (void)snprintf(reply, len, "OK SYNC RATE %lu (slave label)",
                           (unsigned long)s_nominal_rate);
            return true;
        }

        if (Net_IsStreaming())
        {
            (void)snprintf(reply, len, "ERR SYNC RATE BUSY");
            return false;
        }

        if (!Acq_SetRate(hz))
        {
            (void)snprintf(reply, len, "ERR SYNC RATE (10000, 5000, 2000, 1000)");
            return false;
        }

        (void)snprintf(reply, len, "OK SYNC RATE %lu", (unsigned long)Acq_GetRate());
        return true;
    }

    (void)snprintf(reply, len, "ERR SYNC (status|role|arm|rate)");
    return false;
}

/* ---- EXTI dispatch ------------------------------------------------------ */

void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
    if (GPIO_Pin == CLK_Pin)
    {
        ClockSync_OnClockEdge();
    }
    else if (GPIO_Pin == SYNC_Pin)
    {
        ClockSync_OnSyncEdge();
    }
    /* B1 on PC13 is polled by the UI; its EXTI line is ignored here. */
}
