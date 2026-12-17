/**
 * @file    dio.h
 * @brief   General-purpose 16-bit digital I/O port on GPIOE (PE0-PE15).
 *
 * DIO0-DIO15 map to PE0-PE15. Boot/reset state is all inputs with pull-down
 * and a zero output latch. The port is controlled from the shared DIO command
 * parser used by the UDP control plane and the serial console.
 */
#ifndef DIO_H
#define DIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define DIO_PIN_COUNT 16u
#define DIO_MASK_ALL  0xFFFFu

typedef enum
{
    DIO_PULL_DOWN = 0,
    DIO_PULL_UP,
    DIO_PULL_NONE,
} DioPull;

/** Put the port in the safe state (all inputs, pull-down, latch zero). */
void Dio_Init(void);

/** Sample all 16 physical pin levels (direct IDR read; ISR-safe). */
uint16_t Dio_ReadPins(void);

/**
 * Execute a `dio` subcommand ("", "status", "dir <mask>", "out <mask>",
 * "set <mask>", "clr <mask>", "read", "pull <mode>", "reset") and build the
 * reply. Returns the reply length, like snprintf.
 */
size_t Dio_Execute(const char *args, char *reply, size_t len);

/** Full status line: "DIO dir=.... out=.... in=.... pull=....". */
size_t Dio_Status(char *reply, size_t len);

#endif /* DIO_H */
