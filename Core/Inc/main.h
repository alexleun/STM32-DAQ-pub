/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f7xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define DIO2_Pin GPIO_PIN_2
#define DIO2_GPIO_Port GPIOE
#define DIO3_Pin GPIO_PIN_3
#define DIO3_GPIO_Port GPIOE
#define DIO4_Pin GPIO_PIN_4
#define DIO4_GPIO_Port GPIOE
#define DIO5_Pin GPIO_PIN_5
#define DIO5_GPIO_Port GPIOE
#define DIO6_Pin GPIO_PIN_6
#define DIO6_GPIO_Port GPIOE
#define USER_Btn_Pin GPIO_PIN_13
#define USER_Btn_GPIO_Port GPIOC
#define USER_Btn_EXTI_IRQn EXTI15_10_IRQn
#define A3_Pin GPIO_PIN_3
#define A3_GPIO_Port GPIOF
#define A10_Pin GPIO_PIN_4
#define A10_GPIO_Port GPIOF
#define A4_Pin GPIO_PIN_5
#define A4_GPIO_Port GPIOF
#define A11_Pin GPIO_PIN_6
#define A11_GPIO_Port GPIOF
#define A12_Pin GPIO_PIN_7
#define A12_GPIO_Port GPIOF
#define A13_Pin GPIO_PIN_8
#define A13_GPIO_Port GPIOF
#define A14_Pin GPIO_PIN_9
#define A14_GPIO_Port GPIOF
#define A5_Pin GPIO_PIN_10
#define A5_GPIO_Port GPIOF
#define MCO_Pin GPIO_PIN_0
#define MCO_GPIO_Port GPIOH
#define A1_Pin GPIO_PIN_0
#define A1_GPIO_Port GPIOC
#define RMII_MDC_Pin GPIO_PIN_1
#define RMII_MDC_GPIO_Port GPIOC
#define A9_Pin GPIO_PIN_2
#define A9_GPIO_Port GPIOC
#define A2_Pin GPIO_PIN_3
#define A2_GPIO_Port GPIOC
#define CLK_Pin GPIO_PIN_0
#define CLK_GPIO_Port GPIOA
#define CLK_EXTI_IRQn EXTI0_IRQn
#define RMII_REF_CLK_Pin GPIO_PIN_1
#define RMII_REF_CLK_GPIO_Port GPIOA
#define RMII_MDIO_Pin GPIO_PIN_2
#define RMII_MDIO_GPIO_Port GPIOA
#define A0_Pin GPIO_PIN_3
#define A0_GPIO_Port GPIOA
#define A6_Pin GPIO_PIN_5
#define A6_GPIO_Port GPIOA
#define A7_Pin GPIO_PIN_6
#define A7_GPIO_Port GPIOA
#define RMII_CRS_DV_Pin GPIO_PIN_7
#define RMII_CRS_DV_GPIO_Port GPIOA
#define RMII_RXD0_Pin GPIO_PIN_4
#define RMII_RXD0_GPIO_Port GPIOC
#define RMII_RXD1_Pin GPIO_PIN_5
#define RMII_RXD1_GPIO_Port GPIOC
#define LD1_Pin GPIO_PIN_0
#define LD1_GPIO_Port GPIOB
#define A8_Pin GPIO_PIN_1
#define A8_GPIO_Port GPIOB
#define SYNC_Pin GPIO_PIN_14
#define SYNC_GPIO_Port GPIOF
#define SYNC_EXTI_IRQn EXTI15_10_IRQn
#define DIO7_Pin GPIO_PIN_7
#define DIO7_GPIO_Port GPIOE
#define DIO8_Pin GPIO_PIN_8
#define DIO8_GPIO_Port GPIOE
#define DIO9_Pin GPIO_PIN_9
#define DIO9_GPIO_Port GPIOE
#define DIO10_Pin GPIO_PIN_10
#define DIO10_GPIO_Port GPIOE
#define DIO11_Pin GPIO_PIN_11
#define DIO11_GPIO_Port GPIOE
#define DIO12_Pin GPIO_PIN_12
#define DIO12_GPIO_Port GPIOE
#define DIO13_Pin GPIO_PIN_13
#define DIO13_GPIO_Port GPIOE
#define DIO14_Pin GPIO_PIN_14
#define DIO14_GPIO_Port GPIOE
#define DIO15_Pin GPIO_PIN_15
#define DIO15_GPIO_Port GPIOE
#define RMII_TXD1_Pin GPIO_PIN_13
#define RMII_TXD1_GPIO_Port GPIOB
#define LD3_Pin GPIO_PIN_14
#define LD3_GPIO_Port GPIOB
#define STLK_RX_Pin GPIO_PIN_8
#define STLK_RX_GPIO_Port GPIOD
#define STLK_TX_Pin GPIO_PIN_9
#define STLK_TX_GPIO_Port GPIOD
#define USB_PowerSwitchOn_Pin GPIO_PIN_6
#define USB_PowerSwitchOn_GPIO_Port GPIOG
#define USB_OverCurrent_Pin GPIO_PIN_7
#define USB_OverCurrent_GPIO_Port GPIOG
#define USB_SOF_Pin GPIO_PIN_8
#define USB_SOF_GPIO_Port GPIOA
#define USB_VBUS_Pin GPIO_PIN_9
#define USB_VBUS_GPIO_Port GPIOA
#define USB_ID_Pin GPIO_PIN_10
#define USB_ID_GPIO_Port GPIOA
#define USB_DM_Pin GPIO_PIN_11
#define USB_DM_GPIO_Port GPIOA
#define USB_DP_Pin GPIO_PIN_12
#define USB_DP_GPIO_Port GPIOA
#define TMS_Pin GPIO_PIN_13
#define TMS_GPIO_Port GPIOA
#define TCK_Pin GPIO_PIN_14
#define TCK_GPIO_Port GPIOA
#define RMII_TX_EN_Pin GPIO_PIN_11
#define RMII_TX_EN_GPIO_Port GPIOG
#define RMII_TXD0_Pin GPIO_PIN_13
#define RMII_TXD0_GPIO_Port GPIOG
#define SW0_Pin GPIO_PIN_3
#define SW0_GPIO_Port GPIOB
#define LD2_Pin GPIO_PIN_7
#define LD2_GPIO_Port GPIOB
#define DIO0_Pin GPIO_PIN_0
#define DIO0_GPIO_Port GPIOE
#define DIO1_Pin GPIO_PIN_1
#define DIO1_GPIO_Port GPIOE

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
