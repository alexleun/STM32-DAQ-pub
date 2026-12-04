/**
 * @file    sig_gen.h
 * @brief   On-board bench signal source (DAC1 OUT1 triangle).
 *
 * For loopback and timing measurements the board can drive PA4 with a
 * hardware-generated triangle from DAC1, stepped by TIM6. The slope is
 * 1 count per microsecond (TIM6 at 1 MHz, triangle amplitude 4095), so a
 * sample-instant difference between two channels shows up directly as a count
 * difference. The DAC and TIM6 are configured by CubeMX in DAQBoard.ioc; this
 * module only starts and stops them.
 *
 * Default state is off; enable with `debug sig on` on the serial console.
 */
#ifndef SIG_GEN_H
#define SIG_GEN_H

#include <stdbool.h>

/** Start the DAC triangle and its TIM6 trigger. Idempotent. */
bool SigGen_Start(void);

/** Stop the DAC and TIM6. Idempotent. */
void SigGen_Stop(void);

/** True while the signal source is running. */
bool SigGen_IsRunning(void);

#endif /* SIG_GEN_H */
