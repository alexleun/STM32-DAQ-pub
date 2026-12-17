/**
 * @file    acq_ring.h
 * @brief   Lock-free single-producer/single-consumer block ring.
 *
 * The producer is the DMA completion ISR; the consumer is the main loop.
 * A full ring discards the incoming block (drop-newest), which keeps every
 * queued block internally consistent and avoids moving the consumer index.
 */
#ifndef ACQ_RING_H
#define ACQ_RING_H

#include <stdbool.h>
#include <stdint.h>

#include "acq.h"

typedef struct
{
    AcqBlock blocks[ACQ_RING_BLOCKS];
    volatile uint32_t head;    /* producer index */
    volatile uint32_t tail;    /* consumer index */
    volatile uint32_t produced;
    volatile uint32_t consumed;
    volatile uint32_t dropped;
} AcqRing;

typedef struct
{
    uint32_t produced;
    uint32_t consumed;
    uint32_t dropped;
    uint32_t used;
} AcqRingCounters;

void AcqRing_Init(AcqRing *ring);

/** Producer side; safe to call from the DMA ISR. */
bool AcqRing_Push(AcqRing *ring, const uint16_t *samples, const uint16_t *dio,
                  uint32_t sync_tick, uint32_t timestamp_ms);

/** Consumer side; copies the oldest block and frees its slot. */
bool AcqRing_Pop(AcqRing *ring, AcqBlock *out);

void AcqRing_GetCounters(AcqRing *ring, AcqRingCounters *out);

#endif /* ACQ_RING_H */
