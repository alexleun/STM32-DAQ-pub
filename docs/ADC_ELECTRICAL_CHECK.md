# ADC electrical check on NUCLEO-F746ZG

Bench procedure and results for verifying the analog front end with a jumper
wire, plus the STM32 configuration knowledge learned from it.

Related documents: [ADC_CONFIG.md](ADC_CONFIG.md) (CubeMX settings),
[DEVELOPMENT.md](DEVELOPMENT.md) (workflow), [PINOUT.md](PINOUT.md) (pin map).

---

## 1. Purpose

The UDP stream proves the software path (ADC → DMA → ring → UDP), but it does
not prove that a given header pin is really the sampled channel. This check
injects known potentials at the Arduino analog header and confirms, per
channel:

- the physical pin maps to the expected ADC channel,
- the GPIO is in analog mode (no pull resistor fighting the source),
- full scale equals VDDA and the reference is healthy,
- the five-rank order is preserved (A0, A1, A2, VREFINT, temperature),
- adjacent channels do not load or bleed into each other.

## 2. Bench setup

| Signal | Connector | Pin | Notes |
|---|---|---|---|
| A0 (PA3, ADC1_IN3) | CN9 | 1 | |
| A1 (PC0, ADC1_IN10) | CN9 | 3 | |
| A2 (PC3, ADC1_IN13) | CN9 | 5 | |
| GND | CN9 | 23 | also CN8 11/13, CN10 5 |
| AGND | CN10 | 3 | analog ground |
| +3V3 | CN8 | 7 | 3.3 V, same rail as VDDA |
| +5V | CN8 | 9 | **never connect to an analog input** |

NUCLEO-144 headers are female on top and male on the bottom; female Dupont
jumpers on the bottom pins are the easiest connection.

Rules used for every step:

1. One potential per pin at a time; never bridge +3V3 to GND.
2. Never apply 5 V. The analog input range is VSSA..VDDA (0..3.3 V); the
   STM32 pins are **not** 5 V tolerant in analog mode.
3. Change wiring with the board powered only because these are 3.3 V signals;
   keep jumpers short and away from the Ethernet pins.

## 3. Measurement method

`tools/adc_check.py` streams the normal data plane for a few seconds and
reports per-channel min/average/max, peak-to-peak and standard deviation.

```bat
python tools\adc_check.py --board 192.168.1.51 --seconds 3 --label "A0 -> GND"
```

Voltage is derived ratiometrically, without trusting the 3.3 V rail:

```text
VDDA    = 1.210 V * 4095 / VREFINT_raw
channel = raw * VDDA / 4095
```

`1.210 V` is the STM32F7 VREFINT typical value. Because both the channel and
VREFINT are measured against the same reference, a wrong rail cancels out and
the voltage estimate stays valid.

## 4. Results (2026-11-19)

### T0 — no jumpers, all inputs floating (DAQ-02)

```text
A0   930..966   avg 948    pp  36
A1   913..1073  avg 966    pp 160
A2   937..1033  avg 987    pp  96
VREF 1488..1494 avg 1491   pp   6
```

### S1 — A0 → GND

| Board | A0 avg | A0 max | pp | Voltage |
|---|---:|---:|---:|---:|
| DAQ-02 `.51` | 1.9 | 12 | 12 | 0.002 V |
| DAQ-01 `.50` | 1.8 | 9 | 9 | 0.001 V |

### S2 — A0 → +3V3

| Board | A0 min | avg | max | Voltage | VDDA |
|---|---:|---:|---:|---:|---:|
| DAQ-02 `.51` | 4085 | 4093.2 | 4095 | 3.322 V | 3.323 V |
| DAQ-01 `.50` | 4084 | 4092.9 | 4095 | 3.313 V | 3.315 V |

### S3 — A1 and A2 → GND

| Board | A1 avg | A1 max | A2 avg | A2 max |
|---|---:|---:|---:|---:|
| DAQ-02 `.51` | 1.7 | 17 | 1.9 | 9 |
| DAQ-01 `.50` | 1.7 | **41** | 1.5 | 16 |

### S4 — A1 and A2 → +3V3

| Board | A1 avg | A1 volts | A2 avg | A2 volts |
|---|---:|---:|---:|---:|
| DAQ-02 `.51` | 4094.1 | 3.322 | 4094.2 | 3.322 |
| DAQ-01 `.50` | 4093.8 (min 4055) | 3.314 | 4094.5 | 3.315 |

### S5 — mixed: A0 = GND, A1 = 3V3, A2 = GND

| Board | A0 | A1 | A2 | VREF |
|---|---:|---:|---:|---:|
| DAQ-02 `.51` | 2.2 | 4093.5 | 2.9 | 1491 |
| DAQ-01 `.50` | 2.4 | 4093.5 | 2.5 | 1494 |

All 30 results are consistent: grounded channels ≤ 3 counts on average,
3.3 V channels at 4093–4095, and the derived voltage matches VDDA within
1–2 mV.

### S6 — ADC3 channels: A3 → GND, A4 → +3V3, A5 floating (2026-11-30)

Run after the add-adc3-channels firmware, on DAQ-02 `.51`, with the ADC at
36 MHz and the internal channels at 480 cycles:

```bat
python tools\adc_check.py --board 192.168.1.51 --seconds 3 --label "A3 GND, A4 3V3"
```

```text
ch       min      avg    max    pp    std    volts  state
A0       927    943.2    957    30    4.3    0.765  mid / floating
A1       907    957.2   1066   159    7.4    0.776  mid / floating
A2       937    975.1   1028    91   10.1    0.791  mid / floating
A3         0      1.3      6     6    1.0    0.001  near GND
A4      4087   4092.6   4095     8    1.2    3.320  near VDDA
A5      3118   3194.8   3251   133   21.4    2.591  mid / floating
VREF    1489   1491.8   1495     6    0.7    1.210  mid / floating
TEMP     930    933.4    937     7    0.9    0.757  mid / floating
```

This confirms the three ADC3 channels and the merged frame layout:

- A3 (PF3, ADC3_IN9) at 1.3 counts proves the GND jumper reaches it.
- A4 (PF5, ADC3_IN15) at 4092.6 proves the 3V3 jumper reaches it.
- A5 (PF10, ADC3_IN8) floats as expected with no jumper.
- Each channel appears in its own frame slot: no two columns carry the same
  signal, so the ADC1/ADC3 interleave is correct.

### S7 — A2/A3 sample-instant skew, DAC loopback (2026-11-30)

PA4 (DAC1 triangle, 1 count/µs) wired to both A2 and A3, `debug sig on`, then:

```bat
python tools\adc_skew.py --board 192.168.1.51 --seconds 10
```

```text
frames 100096 (10.0 s), ramp samples 98278, sample period 100 us
skew         : -1.719 us  (std 10.34, 95% CI +/-0.065)
positive     : A3 samples later than A2
verdict      : PASS (-1.78 .. -1.65 us vs limit +/-5.0)
```

A3 (ADC3) samples 1.72 µs before A2 (ADC1). That is expected: the TIM2 ISR
writes `SWSTART` to ADC3 before ADC1. The requirement is ≤ 5 µs.

The single-sample standard deviation is large (10.3 µs) because one ADC count
of differential noise is worth about 1 µs against a 1 count/µs ramp; averaging
98,278 samples shrinks the confidence interval to 0.065 µs.

### S8 — Expanded channels: A6 → GND, A7 → +3V3, A8 → GND (2026-12-01)

Re-run after the project was rebuilt following a disk failure, on DAQ-02 `.51`:

```bat
python tools\adc_check.py --board 192.168.1.51 --seconds 3 --label "A6 GND, A7 3V3, A8 GND"
```

```text
ch       min      avg    max    pp    std    volts  state
A6         0      1.3      7     7    0.8    0.001  near GND
A7      4083   4093.4   4095    12    1.7    3.320  near VDDA
A8         0      2.7     10    10    1.1    0.002  near GND
VREF    1489   1491.9   1495     6    0.7    1.210  mid / floating
```

A6 (PA5), A7 (PA6) and A8 (PB1) each land in their own slot with the expected
level, so the expanded channel map and the A0-A8 packet order are correct. A2
and A3 read floating here because they were tied to PA4 with the DAC idle.

The A2/A3 skew was re-measured the same session and reproduced the earlier
result: **-1.83 µs** (95 % CI ±0.063 µs) versus -1.72 µs before the rebuild.

## 5. What each result proves

| Observation | Conclusion |
|---|---|
| A0 → 0 only when PA3 is grounded | PA3 is really ADC1_IN3 and rank 1 |
| A1 → 0 only when PC0 is grounded | PC0 is really ADC1_IN10 and rank 2 |
| A2 → 0 only when PC3 is grounded | PC3 is really ADC1_IN13 and rank 3 |
| Full-scale equals VREFINT-derived VDDA | VREF+ is tied to VDDA; no divider or clamp |
| A2 stays ~2.5 counts while A1 is at 3.3 V | no channel crosstalk; rank order is correct |
| A2 (converted right after full-scale A1) settles | 15-cycle sampling is sufficient for a low-impedance source |
| Grounded input reads 1.5–2.4, not 0 | normal offset/noise; 12-bit LSB is 0.8 mV |
| VREFINT stays 1488–1498 in every test | ADC core and reference are healthy |

## 6. Findings

### F1 — Floating analog inputs are not "zero"

With no jumper, A0/A1/A2 sat near mid-scale (948, 966, 987) with 36–160 counts
peak-to-peak, while VREFINT stayed within 6 counts.

Lesson: an unconnected ADC pin holds charge and follows nearby fields. It is
not a valid reference and cannot be used to judge whether the ADC works. Any
electrical check must tie the input to a defined potential.

### F2 — 10 Hz single-sample spikes on PC0 (A1), caused by PHY polling

On DAQ-01 only, A1 showed occasional single-sample excursions of 31–41 counts
(≈ 25–33 mV), in both directions (down to 4055 at 3.3 V, up to 41 at 0 V).
Average and standard deviation stayed at 1.7 and 2.0, so this is not a mapping
or wiring fault.

Evidence chain:

1. 6 events in 79,936 samples (0.0075 %).
2. Each event lasted exactly one sample (0.1 ms) with 0–5 counts on both sides.
3. All six aligned to the same 100 ms phase (±1 ms).
4. The only 100 ms activity is `Ethernet_Link_Periodic_Handle()` in
   `LWIP/App/lwip.c:128`, which calls `ethernet_link_check_state()` and reads
   PHY registers over MDC/MDIO.
5. PC0 is package position 26; PC1 (RMII_MDC) is position 27 — physically
   adjacent on LQFP144.
6. Controlled experiment: changing the poll to 1000 ms moved the same
   35-count spike to the 1 s boundary (phases 0 and 1 ms mod 1000, 2 events in
   100,032 samples). The generated file was then restored with `cubemx.cmd`.

Root cause: the link poll toggles MDC on PC1; a short burst couples into the
adjacent high-impedance analog node PC0. It is board/wiring dependent —
DAQ-02 did not show it, so jumper routing and local grounding matter.

Impact: one sample out of ~13,000 at 10 Hz, 1 % of full scale. Harmless for
rate, RMS and averaged measurements; visible only as a rare max/min outlier.

Mitigation options:

| Option | Effect | Cost |
|---|---|---|
| Accept and filter | median-of-3 or IIR in the consumer removes it completely | one line of app code |
| Increase sampling time (15 → 28/56 cycles) | may reduce sensitivity, does not remove the coupling | lower max sample rate headroom |
| Prefer A2 (PC3) for low-level precision signals | PC3 is farther from MDC and showed 2× lower pickup | channel remap |
| Poll the PHY less often | moves the artifact to a lower rate; slows link detection | 100 → 500/1000 ms |
| Hardware RC filter on the analog input | removes the burst at the source | extra components |

This is the same class of issue as the earlier "one initial sequence gap is
ARP" finding: a real board-level effect that looks like a software bug until
it is correlated with a periodic hardware event.

## 7. STM32 configuration knowledge

1. **Analog pins must be `GPIO_MODE_ANALOG` with no pull.** An input with a
   pull-up reads a divider against the source. CubeMX configures this from the
   `ADCx_INy` signal; in this project it is generated, not hand-written.
2. **Full scale is VREF+, which is VDDA on the NUCLEO-144.** 12-bit code =
   `VIN * 4095 / VDDA`. There is no internal 3.3 V reference unless VREF+ is
   driven externally.
3. **VREFINT is the built-in calibration point.** Nominal 1.21 V, read on
   ADC1_IN17 with a long sampling time. `VDDA ≈ 1.21 * 4095 / VREFINT_raw`
   gives a rail estimate accurate enough to catch a wrong supply.
4. **Sample time is a function of source impedance.** 15 cycles at 18 MHz ADC
   clock is 0.83 µs and is fine for a jumper or a low-impedance divider. A high
   value divider (for example 100 kΩ) needs a longer sampling time or the
   reading droops.
5. **Internal channels need long sampling.** VREFINT and the temperature sensor
   use 480 cycles (26.7 µs at 18 MHz). They dominate the scan time: two
   internal channels are ~53 µs of the 100 µs trigger period.
6. **Rank order is fixed by the `.ioc`.** The five ranks are A0, A1, A2,
   VREFINT, temperature. The host decodes slots by position, so a rank change
   is a protocol change.
7. **`ADCx_INy` is a shared signal.** On the F7, `ADCx_IN3` is routed to
   `ADC1_IN3` by the `SH.ADCx_IN3` entry in `DAQBoard.ioc`. Selecting the
   wrong ADC instance silently samples nothing.
8. **F7 uses `ADC_SCAN_ENABLE`, not `ENABLE`, in the `.ioc`.** `ENABLE`
   imports once but is rejected on the next load (see `AGENTS.md`).
9. **Expected accuracy.** A grounded channel reads 1.5–2.4 counts (1–2 mV) with
   ~10 counts peak-to-peak. Do not expect 0, and do not calibrate offset from a
   single sample.
10. **Never apply 5 V.** Analog pins are not 5 V tolerant in analog mode, even
    when the same pin is FT in digital mode.

## 8. Troubleshooting matrix

| Symptom | Likely cause | Check |
|---|---|---|
| Channel stays ~0 with 3.3 V applied | wrong header pin, open jumper, or pin not analog | move the jumper to the other channel and compare |
| Channel stays ~4095 with GND applied | short to 3V3, or mapped to an internal channel | check the `.ioc` rank/channel and the `SH.ADCx_INy` entry |
| Two channels always equal | pins shorted, or both ranks use the same channel | inspect the `.ioc` channels and the PCB |
| Channel reads ~half of the applied voltage | resistive divider or 5 V logic level | measure with a DMM at the pin |
| Reading drifts with no jumper | floating input — normal | tie the pin to GND or 3V3 |
| Rare single-sample spikes | periodic coupling (see F2) | correlate with the 100 ms link poll |
| All channels wrong but VREFINT stable | pin/channel mapping, not the ADC core | rerun the GND/3V3 matrix per pin |
| VREFINT out of 1480–1500 | VDDA wrong or ADC clock misconfigured | check the rail and `ClockPrescaler` |

## 9. Reproducing the check

```bat
build.cmd -BoardIp 192.168.1.51
flash.cmd -StlinkSn <SN>
python tools\adc_check.py --board 192.168.1.51 --seconds 3 --label "A0 -> GND"
```

Repeat for A0/A1/A2 against GND and +3V3, then the mixed configuration. Remove
all jumpers afterwards and confirm the inputs return to floating values.

## 10. References

- UM1974, STM32 Nucleo-144 boards: connector tables (CN9 analog header,
  CN8 power header).
- STM32F746 datasheet: VREFINT 1.21 V typical, analog input range VSSA..VDDA.
- `docs/ADC_CONFIG.md`: CubeMX settings and generated-code evidence.
- `tools/adc_check.py`: measurement tool used for every row above.
