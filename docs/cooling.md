# Cooling (ML350 Gen9)

The compute node keeps its stock fans and heatsinks. Cooling is tuned through the modded iLO 4 firmware (v2.77, [ilo4_unlock](https://github.com/kendallgoto/ilo4_unlock)), which exposes the iLO fan controller over SSH. The Ansible role `ml350_fans` does the tuning.

## How it works

The iLO already runs a PID loop per sensor and drives the fans from the fastest one. Three things go wrong with the stock tuning on this machine.

- The CPU loops regulate the PECI margin to the throttle point (103 °C on the E5-2690 v4) with a setpoint of -6.00. The iLO lets the dies reach about 97 °C before it speeds the fans up. That is what happened when CPU 1 reached 96 °C in a stress test with the fans at 18-27 %.
- The iLO cannot see the GPU, the NVMe drives, the disks behind the LSI HBA or the X520 NIC. None of them report through OCSD.
- At idle the fans never go below about 19 %. The PCI zone loops have an output floor of 50/255, and the HD Max loop, blind behind the LSI HBA, falls back to an inlet curve that gives about 46/255.

The goal is the lowest noise that keeps every part safe. The fix has three layers. Each one keeps working when the layer above it is gone.

1. **iLO tuning.** The CPU loops (PIDs 1 and 2) get a setpoint of -20.00, which holds the dies at about 83 °C under full load. The fans stay at their minimum through moderate load. The regulation runs inside the iLO, so it keeps working when the host OS hangs, the agent dies or the network is down. Every stock loop stays active (DIMMs, VRs, chipset, PCI zones, exhaust) and the maximum speeds are never lowered.
2. **Agent on the compute node** (`ml350-fans-agent.service`). The agent reads coretemp, `nvidia-smi` and NVMe composite temperatures every 10 s and SMART every 60 s. It lowers the PCI zone floors from 50 to 16 and pins HD Max at 30 °C to disable the inlet fallback. The iLO still regulates the fans above the minimum requested by the hottest component.
3. **Last resort on the compute node.** A fresh critical reading from the same device at least 120 s after the first triggers `systemctl poweroff`. A cooler reading clears its timer. A missing reading keeps the timer for up to 5 minutes from the last critical reading but cannot trigger shutdown. Per-device timers in `/run` survive agent restarts. The cache and timers use the start of each poll. The agent checks before writing to the iLO. Slow SMART or SSH calls can delay the next check.

The edge runs `ml350-fans apply` every 5 minutes from a systemd timer. It pushes the CPU setpoints over the LAN, so they come back after an iLO reset or a power cut even when the compute node is down or its network is not working. It leaves out the quiet settings, because without the agent nothing watches the disks.

## Agent policy

This policy is deployed. The disk curve starting at 42 °C and the alerts date from 2026-12-20, and the measurements below predate them.

- A missing CPU, GPU or NVMe requests 50/255 after 30 s, or immediately if there is no previous reading. A missing disk requests 80 immediately. Each SMART read has a 5 s timeout and a failure only affects that drive. The agent tracks devices seen since startup by their paths or GPU index.
- A lost reading can keep its last higher demand for up to 5 minutes. After that the fallback applies even if the device has not recovered. A fresh hot reading from any device always wins. The normal delay before lowering the floor still applies.
- Increases of at least 4 PWM units and full speed go out on the next sample unless SSH is backing off. After 60 s continuously below the applied floor the agent lowers it in one step. A floor change sends just four commands.
- The agent sends all settings at startup and every 5 minutes regardless of floor changes. It sets the four fan minimums before lowering the PCI floors and pinning HD Max so a dropped connection cannot apply the quiet settings first. An SSH session has a 60 s deadline. After any failure the agent waits 60 s from the end of the attempt and retries all settings, even if the requested floor returned to its previous value.
- The agent sends an alert through `homelab-notify` when a part reaches its critical temperature, at most once an hour per type of part, and when it powers the host off. It also alerts when pushes to the iLO have failed for 10 minutes, then once when pushes work again. It does not wait for the alert to be delivered, so the power off alert can be lost if the network stops first.

Run `python3 -m unittest discover -s tests` with Python 3.11 or later, PyYAML and pexpect. The tests simulate sensors, time, shutdown and an interactive SSH session locally.

## iLO behaviour to know

These were checked on this machine in October 2026.

- `fan` settings live in RAM only. An iLO reset (`reset /map1`) **and a host reboot** both put the stock tuning back, within seconds. Pushing them again therefore does not wear the flash, as far as can be seen from the outside. The old controller relied on `fan g nc` to avoid flash writes, but this firmware answers `fan: unsupported.` to it.
- The `fan` commands print their output only to the first SSH session opened after an iLO reset. Any TCP connection to port 22 counts, including a port probe. Other sessions get an empty answer, which is why the tool judges success by getting the prompt back and does not read state back. A prompt only shows the command was accepted. That the values take effect was checked by reading `fan info` from a first session, and by how the fans behave under load.
- One command per non-interactive `ssh ilo '<cmd>'` call. Chaining with `;` runs only the first one. The tool uses one interactive session per round.
- PID values use hundredths: `fan pid 1 sp -2000` means -20.00. `fan t N set` takes whole degrees, and sensor 7 (HD Max) adds its offset of 50, so `fan t 7 set -20` reads 30 °C. Setting 30 there reads 80 °C, a caution state that briefly raises the fans.
- Changing a setpoint makes the PID output jump for a few seconds (derivative kick). Sending the same value again does nothing.
- At steady temperatures the agent and edge each open one SSH session every 5 minutes. The old controller opened one every 10 s with 24 commands, and the iLO stopped answering after a while.
- 4 fans are installed. PWM channels 0-3 drive fans 1-4, and 4-7 are the empty redundant bays. The CPU loops drive fans 2 and 3. The PCI zone loops drive fans 1 and 4.
- Cards by slot: 1 LSI HBA, 3 X520, 4 WD SN750, 6 RTX 3060, 9 Samsung PM9A1. Under GPU load PID 56 (PCI zone 6, setpoint 37 °C) raises fan 1. PID 51 watches the X520 zone (PCI zone 3, setpoint 37 °C) and drives fan 4.

To read the full fan state (sensors, PID table, PWMs), reset the iLO, wait for it to answer ping, wait another minute without touching port 22, then open one SSH session and run `fan info`.

## Measurements

Inlet at 21-22 °C. Rows marked quiet use the lowered floors, measured after 30 minutes idle and 15 minutes of load. The other rows used the stock floors and a CPU setpoint of -28.00. The last row is the current setup.

| Load | CPU 1 | GPU | NVMe | Disks | DIMM | VR | Fans (PWM) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Idle | 30 °C | 26 °C | 34 °C | 40 °C | 27 °C | 33 °C | 47-50 |
| stress-ng 56 threads | 75 °C | | | | 28 °C | | 50-94 |
| GPU 168 W only | 50 °C | 76 °C (own fan 57 %) | | | | | 47-50 |
| CPU + RAM + GPU + disks, 10 min | 76 °C | 76 °C | | 41 °C | 35 °C | 64 °C | 56-94 |
| NVMe 2 GB/s writes, 5 min | | | 59 °C | | | | 47-50 |
| Idle, quiet settings | 38 °C | 25 °C | 38 °C | 43 °C | 26 °C | 36 °C | 16 on all fans |
| CPU + RAM + GPU + NVMe + disks, quiet, -28.00 | 76 °C | 75 °C | 63 °C | 44 °C | 36 °C | 67 °C | 57-98 / 16-19 on fan 4 |
| Same, quiet, -20.00 | 82-84 °C | 75 °C | 66 °C | 43 °C | 37 °C | 71 °C | 62-86 / 16-20 on fan 4 |
| GPU only, quiet, -20.00 | 64 °C | 72-73 °C | 37 °C | 33 °C | | | about 70 on fan 1, 16 on the others |
| 45 min mixed cycle (CPU, GPU, disks and NVMe, then all), quiet, -20.00 | 84 °C peak | 80 °C peak | 67 °C peak | 44 °C peak | | | 6-36 % (16-92), the agent never raised the floor |

The GPU mostly cools itself. At 168 W it sits at 76 °C with the chassis fans at 19 %, and at about 70 °C with them at 63 %. Its own fan still has headroom. Its target is 83 °C and it slows down at 95 °C. Raising the PID 56 setpoint to 45 °C only lowered fan 1 from about 28 % to 24 % once the loop caught up, with the GPU a few degrees warmer, so it stays stock.

Failure tests on the test OS all passed. They covered `kill -9` of the agent, the iLO cut off from compute for 5 minutes under full load, a host reboot and iLO resets. The iLO alone held the CPUs at 74-77 °C. After a host reboot the stock tuning stays for about 3.5 minutes, until the agent starts.

## Thresholds

Defaults are in `configure/roles/ml350_fans/defaults/main.yml`. The CPU, GPU and NVMe curves start above the temperatures measured under full load.

| Part | Floor starts | Full speed | Power off after 2 min | Reference |
| --- | --- | --- | --- | --- |
| CPU (die) | 88 °C | 96 °C | 100 °C | throttle point 103 °C, held at about 83 °C by the iLO |
| GPU | 82 °C | 90 °C | 95 °C | target 83 °C, slowdown 95 °C, shutdown 98 °C |
| NVMe | 70 °C | 80 °C | 82 °C | warning 83-84 °C (Samsung PM9A1, WD SN750) |
| Disks | 42 °C | 55 °C | 60 °C | HGST He10 maximum operating 60 °C |

The disk curve starts inside the idle range on purpose. After a few hours at idle with the fans at 16 the hottest disk passes 48 °C, and the warm-up points to about 51 °C. The old curve asked for nothing at 48 °C and 40 at 49 °C, so from 13 to 20 December 2026 the floor went back and forth about every 16 minutes. Starting the same curve at 50 °C would only move the flip to 51 °C. The curve now adds 2 PWM per degree from 42 °C to 32 at 50 °C, then climbs to 160 at 52 °C, a little more steeply than before. A one degree change is below the 4 PWM minimum rise, so the floor can settle.

The tests replay this on a disk model fitted to the SMART history and the agent journal. At a 21 °C inlet the floor settles at 26 with the disk around 48 °C, close to the old average of 25. Simulated loads peak within 0.3 °C of the old curve. The floor stays still in the model up to an inlet of about 24 °C. From 25 °C, or under a long disk load, the disk reaches 51 °C and the floor can move again on the steep part.

Measured on 2026-12-20 over the first four hours, the disk stayed between 48 and 50 °C and the floor changed five times, between 28 and 32.

## Setup

The iLO account `fanctl` has no privileges. Its SSH key and password are in `secrets/ilo-fans.sops.yaml`. To recreate it after an iLO reset to factory defaults:

```sh
ssh ilo 'create /map1/accounts1 username=fanctl password=<from sops> name=fanctl'
# serve the public key over HTTP from a host the iLO can reach, then:
ssh ilo 'oemhp_loadSSHKey /map1/accounts1/fanctl -source http://<host>:<port>/fanctl.pub'
```

The public key comes from the private key in the SOPS file (`ssh-keygen -y -f <key>`). The iLO only accepts RSA keys here.

Deploy with `make deploy LIMIT=compute EXTRA="--tags fans"` (agent) and `make deploy LIMIT=edge EXTRA="--tags fans"` (apply timer).

## Operating

- State and decisions: `journalctl -u ml350-fans-agent` on the compute node. A line is logged each time the floor changes.
- Fresh readings and startup demand without agent history or the current iLO state, run on compute with `sudo ml350-fans status`.
- Push the tuning by hand, with an optional floor: `sudo ml350-fans apply --floor 120`. The agent overwrites this on the next floor change or full push.
- Go back to the stock iLO tuning: stop the agent and the edge timer, then run `sudo ml350-fans restore` on compute. The edge lacks the quiet settings needed to undo them.

## Limits

- Neither controller resets an unresponsive iLO. A network outage can look the same and a reset clears the active tuning. While SSH is down the agent can still request a clean host shutdown if fresh readings confirm a critical temperature. If the iLO itself hangs, fan response is unknown.
- If the agent cannot update its state in `/run`, it logs a warning and keeps checking temperatures with the timers in memory. Restarting it then risks losing recent timer changes.
- A kernel I/O stall can keep `smartctl` stuck even after the timeout. The watchdog requests a restart after 180 s without a heartbeat. Repeated stalls can interrupt host monitoring.
- A device that returns under a new path can leave the old path marked missing. Check that all expected devices are present and healthy before running `sudo systemctl restart ml350-fans-agent` on compute to rebuild the list.
- The LSI HBA (40 mm fan on the heatsink) and the X520 NIC have no readable temperature. They rely on the PCI zone loops of the iLO, which keep their setpoints with the quiet settings.
- If the iLO resets while both the edge and the compute agent are down, the stock tuning stays until one of them is back. The CPUs then run up to about 97 °C, which is still inside Intel limits, and throttle by themselves above that. Both controllers normally reapply the CPU settings every 5 minutes when SSH is available.
- If the agent dies while the host keeps working, the last floor and the quiet settings stay in place until the next host reboot or iLO reset. Nothing then watches the disks, the NVMe drives or the GPU. The iLO tuning still protects the CPUs and memory, and the iLO goes back to its louder stock floors at the next reset.
