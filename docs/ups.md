# UPS

HPE T1500 G5 INTL Tower UPS, P/N Q1F52A, S/N 3C88171030, firmware 01.04.0006. It is an Eaton 5P 1550 made by LianZheng for HPE in 2018 (line-interactive, 1550 VA / 1100 W). It was bought second hand, with new Greencell batteries added later.

## Current state

The UPS passes mains power with a permanent alarm, and the alarm is accepted (decided on 2026-12-19). Repairing it is not planned. Running on battery is unproven.

- NUT reports `ALARM OL` with the outputs on, the battery at 100 % and a load of about 10 %. The alarm has been active since 18 October 2026.
- The display shows `AVR tempera. fault` with code `0x105`. No public document defines it for this model. The service manual of the Eaton Callisto 5PX G2, on the same platform, lists it as "AVR Too Hot". The room is cool and the fault also appears with no load, so a temperature sensor or the control board is more likely than real heat.
- Earlier in October the same fault sometimes cut the outputs. A power cycle clears it for a while.
- The only recorded run on battery was on 16 October 2026, with nothing plugged in. The UPS switched itself off after a few seconds. Repeat that test before relying on the battery.

## How it is wired

The UPS powers Compute. Edge monitors it over USB with NUT (`usbhid-ups`, role `nut`). The edge is not powered by the UPS and must never shut down because of it.

- `upsmon` monitors the UPS with a power value of 0 and `MINSUPPLIES 0`, so a critical UPS never counts toward a shutdown. `SHUTDOWNCMD` only logs a line. Before this setting, the battery run of 16 October shut the edge down.
- A systemd timer writes one line per minute to the journal with the status, alarm, load, battery and input voltage. Read it with `sudo journalctl -t ups-log` on the edge.
- There is no NUT admin account. Muting the beeper or starting a battery test from the edge needs one.

## Battery test

Run `Control > Start battery test` in the front menu with nothing on the outputs, or unplug the mains. Then look for the `OB` status in `ups-log` and how long it lasted. During the fault the test can be refused. `Control > Reset fault state` clears the fault and needs a UPS restart. `Fault log` lists the stored faults.

## If it gets worse

HPE closed case 5405935426 in October 2026. The unit has been out of warranty since 2019, and only a paid diagnostic was offered. Firmware 01.04.0006 is believed to be the latest.

The next step would be to open the case and check the temperature sensor of the AVR stage, its connector and the solder joints of the control board (spare HPE 881764-001). Disconnect the mains and the battery first and wait for the capacitors to discharge. The fan is an unlikely cause. It blows strongly, and the Eaton manual gives a fan fault its own code, `0x007`.
