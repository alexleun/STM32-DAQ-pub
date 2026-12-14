/**
 * @file    sig_gen.h
 * @brief   Controllable analog test signal on DAC1_OUT1 (PA4).
 *
 * The DAC is fed from a RAM table by TIM6 through DMA. One table holds one
 * period, so the output frequency is the table update rate divided by the
 * table length. The output is off after reset; `sig on` enables it.
 */
#ifndef SIG_GEN_H
#define SIG_GEN_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum
{
    SIG_WAVE_SINE = 0,
    SIG_WAVE_TRIANGLE,
    SIG_WAVE_RAMP,
    SIG_WAVE_SQUARE,
    SIG_WAVE_SAW,
    SIG_WAVE_DC,
} SigWave;

/** Initialise the DMA link and park PA4 at 0 V. Idempotent. */
bool SigGen_Init(void);

/** Start the configured waveform. Returns false if the DAC/DMA cannot start. */
bool SigGen_Start(void);

/** Stop the output and drive PA4 to 0 V. Idempotent. */
void SigGen_Stop(void);

/** True while a waveform is being generated. */
bool SigGen_IsRunning(void);

/** Load the 1 count/us ramp preset used by the skew tool (does not start it). */
void SigGen_RampPreset(void);

/**
 * Execute a `sig` subcommand ("", "on", "off", "wave sine", "freq 1000",
 * "amp 1200", "offset 2048", "reset", "status") and build the reply.
 * Returns the reply length, like snprintf.
 */
size_t SigGen_Execute(const char *args, char *reply, size_t len);

/** Full status line: "SIG state=... wave=... freq=... amp=... offset=...". */
size_t SigGen_Status(char *reply, size_t len);

/** Short state for the periodic line: "sig=off" or "sig=sine/1000Hz". */
size_t SigGen_StatusShort(char *reply, size_t len);

#endif /* SIG_GEN_H */
