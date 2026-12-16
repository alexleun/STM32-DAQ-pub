/**
 * @file    clock_sync.h
 * @brief   Shared sample clock: roles, tick counter and the SYNC arm event.
 *
 * One board may drive a 10 kHz clock on PA0 (master) and pulse PF14 to mark a
 * common sample instant. Every board counts accepted triggers in a free-running
 * 32-bit counter; the host reads each board's latched count after an arm and
 * computes the per-board offset. No counter is reset by the pulse, so a missed
 * pulse only fails that arm.
 */
#ifndef CLOCK_SYNC_H
#define CLOCK_SYNC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum
{
    CLOCK_ROLE_STANDALONE = 0, /* own TIM2 trigger, ignores the bus */
    CLOCK_ROLE_MASTER = 1,     /* drives CLK and SYNC */
    CLOCK_ROLE_SLAVE = 2       /* triggers from CLK */
} ClockRole;

/** Apply the stored role and configure the CLK/SYNC pins. Call before Acq_Init. */
bool ClockSync_Init(void);

/** Poll for clock loss and refresh the measured rate. Call from App_Loop. */
void ClockSync_Loop(void);

ClockRole ClockSync_Role(void);
const char *ClockSync_RoleName(ClockRole role);

/** Stop acquisition, switch the role, reset the counters and restart. */
bool ClockSync_SetRole(ClockRole role, char *reply, size_t len);

/** Request one SYNC pulse at the next trigger (master only). */
bool ClockSync_Arm(char *reply, size_t len);

/** Handle `SYNC [status|role <r>|arm|rate <hz>]`; always fills reply. */
bool ClockSync_Execute(const char *args, char *reply, size_t len);

/** Free-running count of accepted triggers, modulo 2^32. */
uint32_t ClockSync_Tick(void);

/** Count of SYNC latch events since reset (0 = never latched). */
uint32_t ClockSync_Epoch(void);

/** True once a slave has lost the clock and faulted. */
bool ClockSync_HasFault(void);

/** Called from the trigger ISR after one trigger is accepted. */
void ClockSync_OnTrigger(void);

/** Called from the CLK EXTI ISR (slave role only). */
void ClockSync_OnClockEdge(void);

/** Called from the SYNC EXTI ISR (slave role only). */
void ClockSync_OnSyncEdge(void);

/** Called when acquisition (re)starts, to (re)start the master clock output. */
void ClockSync_AcquisitionStarted(void);

/** Called when acquisition stops, to stop the master clock output. */
void ClockSync_AcquisitionStopped(void);

/** Rate change hook: follows on a master and updates the nominal label. */
void ClockSync_OnRateChanged(uint32_t hz);

#endif /* CLOCK_SYNC_H */
