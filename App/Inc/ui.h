/**
 * @file    ui.h
 * @brief   LEDs, serial status display, and command console.
 */
#ifndef UI_H
#define UI_H

#include "stm32f7xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void UI_Init(UART_HandleTypeDef *huart);
void UI_Loop(void);

/** Report a non-acquisition critical fault (for example NET init failure). */
void UI_SetFault(const char *reason);

#ifdef __cplusplus
}
#endif

#endif /* UI_H */
