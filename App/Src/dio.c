/**
 * @file    dio.c
 * @brief   16-bit digital I/O on GPIOE (PE0-PE15 = DIO0-DIO15).
 *
 * The initial pin configuration is owned by CubeMX (all 16 pins as inputs
 * with pull-down). This module keeps the shadow state and reconfigures the
 * selected pins with HAL when a command changes direction or pull mode. The
 * output latch is written before pins are switched to outputs so a newly
 * enabled output drives its intended value.
 */
#include "dio.h"

#include "main.h"

#include <stdio.h>
#include <string.h>
#include <strings.h>

#define DIO_PORT GPIOE

static uint16_t s_dir;  /* 1 = output, 0 = input */
static uint16_t s_out;  /* output latch (one bit per pin) */
static DioPull s_pull = DIO_PULL_DOWN;

static const char *dio_pull_name(DioPull pull)
{
    switch (pull)
    {
    case DIO_PULL_DOWN: return "down";
    case DIO_PULL_UP:   return "up";
    case DIO_PULL_NONE: return "none";
    default:            return "down";
    }
}

static bool dio_pull_from_name(const char *name, DioPull *pull)
{
    if (strcasecmp(name, "down") == 0)
    {
        *pull = DIO_PULL_DOWN;
    }
    else if (strcasecmp(name, "up") == 0)
    {
        *pull = DIO_PULL_UP;
    }
    else if (strcasecmp(name, "none") == 0)
    {
        *pull = DIO_PULL_NONE;
    }
    else
    {
        return false;
    }
    return true;
}

static uint32_t dio_hal_pull(DioPull pull)
{
    switch (pull)
    {
    case DIO_PULL_DOWN: return GPIO_PULLDOWN;
    case DIO_PULL_UP:   return GPIO_PULLUP;
    case DIO_PULL_NONE: return GPIO_NOPULL;
    default:            return GPIO_PULLDOWN;
    }
}

static uint16_t dio_read_pins(void)
{
    return (uint16_t)(DIO_PORT->IDR & DIO_MASK_ALL);
}

static void dio_apply_hw(void)
{
    GPIO_InitTypeDef init = {0};
    const uint32_t output_mask = (uint32_t)s_dir;
    const uint32_t input_mask = (uint32_t)(~s_dir) & DIO_MASK_ALL;

    /* Turn newly disabled outputs into inputs first, then update the latch
       while those pins are high impedance, and only then enable outputs so a
       newly enabled output drives its requested value without a stale value
       or a low-going transient. */
    if (input_mask != 0u)
    {
        init.Pin = input_mask;
        init.Mode = GPIO_MODE_INPUT;
        init.Pull = dio_hal_pull(s_pull);
        HAL_GPIO_Init(DIO_PORT, &init);
    }

    DIO_PORT->ODR = (uint32_t)s_out;

    if (output_mask != 0u)
    {
        init.Pin = output_mask;
        init.Mode = GPIO_MODE_OUTPUT_PP;
        init.Pull = GPIO_NOPULL;
        init.Speed = GPIO_SPEED_FREQ_LOW;
        HAL_GPIO_Init(DIO_PORT, &init);
    }
}

static void dio_reset_state(void)
{
    s_dir = 0u;
    s_out = 0u;
    s_pull = DIO_PULL_DOWN;
    dio_apply_hw();
}

void Dio_Init(void)
{
    dio_reset_state();
}

static bool dio_parse_mask(const char *text, uint16_t *out)
{
    const char *p = text;
    uint32_t value = 0u;
    unsigned digits = 0u;

    if ((p == NULL) || (*p == '\0'))
    {
        return false;
    }
    if ((p[0] == '0') && ((p[1] == 'x') || (p[1] == 'X')))
    {
        p += 2;
    }
    if (*p == '\0')
    {
        return false;
    }

    while (*p != '\0')
    {
        const char c = *p;
        uint32_t digit;

        if ((c >= '0') && (c <= '9'))
        {
            digit = (uint32_t)(c - '0');
        }
        else if ((c >= 'a') && (c <= 'f'))
        {
            digit = (uint32_t)(c - 'a') + 10u;
        }
        else if ((c >= 'A') && (c <= 'F'))
        {
            digit = (uint32_t)(c - 'A') + 10u;
        }
        else
        {
            return false;
        }

        if (++digits > 4u)
        {
            return false;
        }
        value = (value << 4) | digit;
        p++;
    }

    *out = (uint16_t)(value & DIO_MASK_ALL);
    return true;
}

size_t Dio_Status(char *reply, size_t len)
{
    return (size_t)snprintf(reply, len,
                            "DIO dir=%04x out=%04x in=%04x pull=%s",
                            (unsigned)s_dir, (unsigned)s_out,
                            (unsigned)dio_read_pins(),
                            dio_pull_name(s_pull));
}

static size_t dio_reply_ok(char *reply, size_t len)
{
    char status[80];

    (void)Dio_Status(status, sizeof(status));
    return (size_t)snprintf(reply, len, "OK %s", status);
}

static size_t dio_reply_err(char *reply, size_t len)
{
    return (size_t)snprintf(reply, len, "ERR DIO");
}

size_t Dio_Execute(const char *args, char *reply, size_t len)
{
    char work[64];
    char *save = NULL;
    char *action;
    char *arg;
    char *extra;
    size_t n = (args != NULL) ? strlen(args) : 0u;

    if (n >= sizeof(work))
    {
        return dio_reply_err(reply, len);
    }
    memcpy(work, (args != NULL) ? args : "", n + 1u);

    action = strtok_r(work, " \t", &save);
    if (action == NULL)
    {
        return Dio_Status(reply, len);
    }
    if (strcasecmp(action, "status") == 0)
    {
        if (strtok_r(NULL, " \t", &save) != NULL)
        {
            return dio_reply_err(reply, len);
        }
        return Dio_Status(reply, len);
    }
    if (strcasecmp(action, "read") == 0)
    {
        if (strtok_r(NULL, " \t", &save) != NULL)
        {
            return dio_reply_err(reply, len);
        }
        return (size_t)snprintf(reply, len, "DIO in=%04x",
                                (unsigned)dio_read_pins());
    }

    if (strcasecmp(action, "reset") == 0)
    {
        if (strtok_r(NULL, " \t", &save) != NULL)
        {
            return dio_reply_err(reply, len);
        }
        dio_reset_state();
        return dio_reply_ok(reply, len);
    }

    arg = strtok_r(NULL, " \t", &save);
    extra = strtok_r(NULL, " \t", &save);
    if (arg == NULL || extra != NULL)
    {
        return dio_reply_err(reply, len);
    }

    if (strcasecmp(action, "dir") == 0)
    {
        uint16_t mask;
        if (!dio_parse_mask(arg, &mask))
        {
            return dio_reply_err(reply, len);
        }
        s_dir = mask;
        dio_apply_hw();
        return dio_reply_ok(reply, len);
    }
    if (strcasecmp(action, "out") == 0)
    {
        uint16_t mask;
        if (!dio_parse_mask(arg, &mask))
        {
            return dio_reply_err(reply, len);
        }
        s_out = mask;
        DIO_PORT->ODR = (uint32_t)s_out;
        return dio_reply_ok(reply, len);
    }
    if (strcasecmp(action, "set") == 0)
    {
        uint16_t mask;
        if (!dio_parse_mask(arg, &mask))
        {
            return dio_reply_err(reply, len);
        }
        s_out |= mask;
        DIO_PORT->BSRR = (uint32_t)mask;
        return dio_reply_ok(reply, len);
    }
    if (strcasecmp(action, "clr") == 0)
    {
        uint16_t mask;
        if (!dio_parse_mask(arg, &mask))
        {
            return dio_reply_err(reply, len);
        }
        s_out &= (uint16_t)~mask;
        DIO_PORT->BSRR = (uint32_t)mask << 16;
        return dio_reply_ok(reply, len);
    }
    if (strcasecmp(action, "pull") == 0)
    {
        DioPull pull;
        if (!dio_pull_from_name(arg, &pull))
        {
            return dio_reply_err(reply, len);
        }
        s_pull = pull;
        dio_apply_hw();
        return dio_reply_ok(reply, len);
    }

    return dio_reply_err(reply, len);
}
