/**
 * @file    num_parse.h
 * @brief   Checked unsigned decimal parsing shared by the serial/UDP commands.
 *
 * Only ASCII digits are accepted: no sign, whitespace or trailing junk. The
 * value must fit in uint32_t. Range checks remain with the caller so each
 * command can enforce its own limits.
 */
#ifndef NUM_PARSE_H
#define NUM_PARSE_H

#include <stdbool.h>
#include <stdint.h>

static inline bool Num_ParseU32(const char *text, uint32_t *out)
{
    if ((text == NULL) || (out == NULL) || (*text == '\0'))
    {
        return false;
    }

    uint32_t value = 0u;
    for (const char *p = text; *p != '\0'; p++)
    {
        if ((*p < '0') || (*p > '9'))
        {
            return false;
        }
        const uint32_t digit = (uint32_t)(*p - '0');
        if (value > (0xFFFFFFFFu - digit) / 10u)
        {
            return false;
        }
        value = (value * 10u) + digit;
    }

    *out = value;
    return true;
}

#endif /* NUM_PARSE_H */
