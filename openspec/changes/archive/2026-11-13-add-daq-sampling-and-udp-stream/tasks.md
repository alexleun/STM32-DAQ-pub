# Tasks

## 1. Baseline and CubeMX LwIP integration

- [x] 1.1 Capture a rollback baseline: copy the working `build/Debug/STM32_DAQ.elf` (or `git init` + commit) and record the verified `flash.cmd`/`monitor.cmd` behavior; verify by rebuilding and re-flashing the baseline once.
- [x] 1.2 Add the validated LwIP keys to `DAQBoard.ioc` (NO_SYS=1, DHCP off, static `192.168.1.50`, LAN8742 BSP, `VP_LWIP_VS_Enabled`) and run CubeMX headless into a scratch copy; verify `LWIP/App/lwip.c`, `LWIP/Target/ethernetif.c`, `Middlewares/Third_Party/LwIP`, and `Drivers/BSP/Components/lan8742` are generated and `Core/Src/main.c` calls `MX_LWIP_Init()`.
- [x] 1.3 Sync the generated `Core/`, `Drivers/`, `LWIP/`, and `Middlewares/` trees into the project; remove the obsolete `MX_ETH_Init`/`heth`/descriptor/TxConfig code and the duplicate `HAL_ETH_MspInit`/`MspDeInit`; set MAC `02:00:00:00:00:01` in the `ethernetif.c` USER CODE section; verify `build.cmd` links with no duplicate-symbol errors.
- [x] 1.4 Add the LwIP stack, `LWIP/App`, `LWIP/Target`, and LAN8742 sources plus include paths to `CMakeLists.txt`; verify a clean build succeeds and `compile_commands.json` contains LwIP translation units.
- [x] 1.5 Call `MX_LWIP_Process()` from the application loop and expose link state; flash and verify the existing LED/UART demo still runs and `ping 192.168.1.50` succeeds with the LAN cable connected.
- [x] 1.6 Add `scripts/cubemx.ps1` to regenerate into a scratch copy and sync generated trees without touching `App/`, `CMakeLists.txt`, `scripts/`, or `tools/`; verify a dry run reports the expected changed paths and leaves the app sources intact.

## 2. Acquisition engine

- [x] 2.1 Implement `App/Inc/acq.h` and `App/Src/acq.c` with ADC1/TIM2/DMA2 initialization (5-rank scan, 10 kHz timer pacing, circular DMA, 15/480-cycle sampling); verify the build succeeds and the boot log reports successful acquisition init.
- [x] 2.2 Implement the fixed-capacity SPSC block ring (`App/Inc/acq_ring.h`, `App/Src/acq_ring.c`) with 16 slots and drop-newest accounting; verify with a debug self-test or instrumentation that indices advance correctly and a full ring does not corrupt queued blocks.
- [x] 2.3 Implement the DMA half/full callbacks: copy each completed 64-frame block into the ring, timestamp it, and count DMA errors; verify the UART reports approximately 10,000 frames/s and the VREFINT channel stays in the 1300-1700 raw range.
- [x] 2.4 Extend the 2-second UART status line with frame rate, published blocks, drops, and DMA error flags; verify the line appears at 115200 8N1 and counters are monotonic.
- [x] 2.5 Exercise loss handling by pausing the consumer (debugger halt at the drain loop or a temporary test flag) and verify the drop counter increases, sampling continues, and the board does not reset or hang.
- [x] 2.6 Add safe failure handling for ADC/TIM/DMA init errors (serial message, LED fault pattern, no stream); verify by forcing an init failure in a scratch build and observing the fault path.

## 3. Status UI and CLI

- [x] 3.1 Implement the LED state machine in `App/Src/ui.c` / `App/Inc/ui.h`: LD1 1 Hz heartbeat, LD2 ~2 Hz acquisition activity, LD3 off/1 Hz/solid for link down/link up/streaming, and a 5 Hz all-LED fault pattern; verify each state on hardware.
- [x] 3.2 Implement the boot banner and default compact status line with uptime, acquisition, network, stream, and error counters; verify the banner and a 2-second status cadence on USART3.
- [x] 3.3 Implement the non-blocking USART3 RX ring and line parser with echo/backspace; support `help`, `status`, `ui compact`, `ui dashboard`, and `reset`; verify each command and an unknown-command error on hardware.
- [x] 3.4 Implement the opt-in ANSI dashboard (fixed five-line redraw at 2 s) and verify it switches cleanly from/to compact mode without corrupting the scrolling log.
- [x] 3.5 Implement the B1 debounce/button behavior: short press toggles compact/dashboard, long press of at least 2 s prints `help`; verify both gestures and that acquisition continues.
- [x] 3.6 Add a fault-state display path that prints the failed subsystem at least once per second and suspends normal LED patterns; verify with a forced acquisition initialization failure.

## 4. UDP streaming and host tool

- [x] 4.1 Implement the UDP control plane in `App/Src/net_udp.c` and `App/Inc/net_udp.h`: bind port 5000, parse `START`/`STOP`/`STATUS`, store the sender destination on 5001, and gate streaming on link state; verify each command receives the expected ASCII reply.
- [x] 4.2 Implement the 28-byte data header, CRC-16/CCITT payload checksum, sequence counter, timestamp, and one-block-per-datagram send path; verify a host decodes magic/version/channel/frame/payload fields and sees about 156 packets/s.
- [x] 4.3 Implement TX allocation failure and backpressure handling (`skip` counter, no blocking, no partial packets); verify that pausing the host increments `skip` while acquisition counters keep advancing.
- [x] 4.4 Add `stream start [ip] [port]` and `stream stop` to the serial CLI, defaulting to `192.168.1.106:5001`; verify the CLI and UDP `START` paths control the same stream state.
- [x] 4.5 Add `tools/udp_receiver.py` with START/STOP, header/CRC/sequence validation, rate and loss reporting, and CSV output; verify a 10-second capture shows no invalid packets, no unexpected sequence gaps, and a plausible VREFINT value.
- [x] 4.6 Verify stream lifecycle: `START` while the cable is unplugged is refused, `STOP` halts within one packet, and a second host's `START` replaces the destination; record the observed behavior.
- [x] 4.7 Add link/IP/stream/packet/skip fields to the status UI and dashboard; verify the fields update when the cable is unplugged and when streaming starts/stops.

## 5. Integration verification and documentation

- [x] 5.1 Run a clean build (`build.cmd -Clean`), flash, and capture 60 seconds of UDP data; verify the packet rate, sequence continuity, VREFINT range, RAM/FLASH usage, and absence of DMA/LwIP error counters.
- [x] 5.2 Test link loss and recovery: unplug and replug the Ethernet cable, verify link-down reporting, `STATUS` refusal/stream stop, ping recovery, and a successful new `START`.
- [x] 5.3 Update `README.md`, `AGENTS.md`, `docs/DEVELOPMENT.md`, and `docs/PINOUT.md` with the acquisition BSP, LwIP/UDP architecture, LED legend, CLI commands, IP/ports, packet format, host command, and new scripts; verify every documented command runs as written.
- [x] 5.4 Add a short host capture example and a sample CLI session to the documentation and verify them against the board.
- [x] 5.5 Review the linker map and confirm the LwIP heap (`0x20048000-0x2004BFFF`), ETH descriptors, `.bss`, and stack do not overlap; verify with `arm-none-eabi-size` and the map file.
- [x] 5.6 Run `openspec validate add-daq-sampling-and-udp-stream --strict` and resolve all warnings; verify the command passes.
- [x] 5.7 Add a per-board static IP build option and host-IP helper; verify a `.51` build responds and streams, then restore `.50`.
- [x] 5.8 Derive the MAC from the MCU UID and add ST-LINK SN selection; verify two boards on one LAN respond at `.50` and `.51` with different MACs.

## Workflow follow-up

- Archive the OpenSpec change after hardware sign-off and review.
- Tag or snapshot the verified firmware and document how to roll back to the bring-up baseline.






