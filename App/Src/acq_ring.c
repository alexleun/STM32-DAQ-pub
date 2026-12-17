/**
 * @file    acq_ring.c
 * @brief   Single-producer/single-consumer block ring implementation.
 */
#include "acq_ring.h"

#include <string.h>

#include "stm32f7xx_hal.h"

void AcqRing_Init(AcqRing *ring)
{
    memset(ring, 0, sizeof(*ring));
}

bool AcqRing_Push(AcqRing *ring, const uint16_t *samples, const uint16_t *dio,
                  uint32_t sync_tick, uint32_t timestamp_ms)
{
    const uint32_t head = ring->head;
    const uint32_t next = (head + 1u) % ACQ_RING_BLOCKS;

    if (next == ring->tail)
    {
        ring->dropped++;
        return false;
    }

    AcqBlock *block = &ring->blocks[head];
    memcpy(block->samples, samples, sizeof(block->samples));
    memcpy(block->dio, dio, sizeof(block->dio));
    block->timestamp_ms = timestamp_ms;
    block->sequence = ring->produced;
    block->sync_tick = sync_tick;

    __DMB();
    ring->head = next;
    ring->produced++;
    return true;
}

bool AcqRing_Pop(AcqRing *ring, AcqBlock *out)
{
    __DMB();
    const uint32_t tail = ring->tail;
    if (tail == ring->head)
    {
        return false;
    }

    /* Copy before freeing the slot so the producer can never overwrite data
       while the consumer still reads it. */
    memcpy(out, &ring->blocks[tail], sizeof(*out));
    __DMB();
    ring->tail = (tail + 1u) % ACQ_RING_BLOCKS;
    ring->consumed++;
    return true;
}

void AcqRing_GetCounters(AcqRing *ring, AcqRingCounters *out)
{
    __DMB();
    const uint32_t head = ring->head;
    const uint32_t tail = ring->tail;

    out->produced = ring->produced;
    out->consumed = ring->consumed;
    out->dropped = ring->dropped;
    out->used = (head + ACQ_RING_BLOCKS - tail) % ACQ_RING_BLOCKS;
}
