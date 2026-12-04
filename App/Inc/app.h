/**
 * @file    app.h
 * @brief   Application entry points for the STM32-DAQ.
 */
#ifndef APP_H
#define APP_H

#include <stdint.h>
#include "stm32f7xx_hal.h"
#include "acq.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Initialise acquisition, networking and the status UI after MX_*_Init(). */
void App_Init(UART_HandleTypeDef *huart);

/** Run one non-blocking iteration. Call from the main loop. */
void App_Loop(void);

/** Most recent acquisition block, or NULL before the first block arrives. */
const AcqBlock *App_GetLastBlock(void);

/** Test hook: stop draining acquisition blocks for the given duration. */
void App_TestStall(uint32_t ms);

/** Test hook: true while the acquisition drain is deliberately stalled. */
bool App_TestStalled(void);

#ifdef __cplusplus
}
#endif

#endif /* APP_H */
