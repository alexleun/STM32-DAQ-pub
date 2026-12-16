# Contributing to STM32-DAQ

Bug reports, feature requests and pull requests are welcome. This is a small
hardware/software project, so clear reproduction steps and bench notes are
especially valuable.

## Reporting a bug

1. Check the documentation in [`docs/`](docs) and the relevant OpenSpec
   capability in [`openspec/specs/`](openspec/specs).
2. Open an issue using the **Bug report** template. Include the component,
   firmware version (`HELLO` or `status`), host version (`daq --version`) or
   commit, and steps to reproduce.
3. For hardware issues, include the board, wiring, commands run, and relevant
   `monitor.cmd` or `status` output.
4. Remove probe serial numbers, MAC addresses and personal file paths from
   logs, screenshots and attachments.

Use the **Feature request** template for new capabilities or user-experience
improvements. Describing the measurement or workflow problem first helps
scope the change.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Keep each pull request focused on one behavior or small set of related
   changes. Follow the coding rules and hardware ownership notes in
   [`AGENTS.md`](AGENTS.md).
3. Add or update tests, docs, screenshots and OpenSpec artifacts when the
   behavior changes. Update the OpenSpec spec/change alongside the code.
4. Run the checks relevant to your change:

   ```bat
   python -m pip install -e "host[test]"
   python -m pytest host\tests
   build.cmd
   openspec validate --specs --strict
   ```

   Firmware changes also need a flash and bench observation (`flash.cmd`,
   `monitor.cmd`, and a UDP capture or relevant test). State clearly in the PR
   if hardware verification was not possible.
5. Complete the pull request template, including the verification checklist
   and bench notes.

Host-only pull requests run the Windows CI workflow automatically. Firmware
and documentation pull requests are reviewed and verified manually. First-time
contributors may need a maintainer to approve workflow runs on their fork.

## Development setup

- Windows with STM32CubeIDE 2.2.0 installed for the bundled toolchain and
  STM32CubeMX.
- Run `fetch-deps.cmd` once after cloning to copy the ST HAL, CMSIS, BSP and
  LwIP sources from your local STM32CubeF7 package into the git-ignored
  `Drivers/` and `Middlewares/` directories.
- Build/flash/observe with `build.cmd`, `flash.cmd`, `monitor.cmd` and
  `python tools\udp_receiver.py --seconds 10`.
- Host package: `python -m pip install -e "host[gui,test]"`; headless tests
  run with `python -m pytest host\tests`; portable build with
  `python host\packaging\build.py`.
- New behavior is planned and recorded with OpenSpec: see
  [`docs/PROGRAMMING_GUIDE.md`](docs/PROGRAMMING_GUIDE.md),
  [`openspec/specs/`](openspec/specs) and the completed changes under
  [`openspec/changes/archive/`](openspec/changes/archive).

## License

Original project code is released under the MIT License; see
[`LICENSE`](LICENSE). By contributing you agree that your contribution may be
distributed under the same license. Do not add code or media you cannot
license, and keep third-party notices with any compatible components you add.
