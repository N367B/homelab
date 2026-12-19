# TODO

Ordered by what comes next. Delete an item when it is done, git keeps the history. A decision goes to the doc it belongs to.

## In progress

- [ ] Shut the ML350 down for real from Home Assistant and check that it ends powered off
- [ ] Test Docker on Incus custom volumes, then deploy a test Immich on the CPU without real photos
- [ ] Make a failed database dump fail its Restic snapshot too, then check the next nightly run
- [ ] Finish the small fixes: false 0 W reading, age key left on the edge, empty `bulk/media` dataset, edge reboot

## Next

- [ ] Stop the fan floor from flipping at idle. On 2026-12-19 the hottest disk moved between 48 and 49 °C and the floor between 16 and 40 about every 16 minutes. Adjust the disk curve in `ml350_fans`
- [ ] Check the edge from the VPS, its public services and their certificates included, and alert through ntfy. Nothing reports a dead edge today
- [ ] Alert when the latest Restic snapshot is too old, and run `restic check` every week (see [recovery.md](recovery.md))
- [ ] Send the `[crit]` lines and iLO failures of the ML350 fan agent through `homelab-notify`
- [ ] Update the edge automatically like compute. It needs the Docker repository in `unattended_upgrades_extra_origins`, `snapper_root`, and a reboot after the nightly backup with a notification. Until then Docker packages wait for a manual upgrade
- [ ] Move AdGuard to v1.0.2 with its approval box in [Renovate issue #1](https://github.com/N367B/homelab/issues/1). Leave the Postgres box alone (see [apps/README.md](../apps/README.md))
- [ ] Stop the AdGuard restart on every deploy. AdGuard rewrites its config when it starts, so the Ansible template always sees a change
- [ ] Run `mirror.sh sync` automatically after GRUB and shim updates on compute. They install by themselves, but the second SSD keeps the old boot files

## Before real photos go into Immich

- [ ] Decide where the data lives, where its second copy goes (USB disk) and what goes offsite, then set up and test the compute backup (see [backup.md](backup.md))
- [ ] Create the family accounts and groups in Authentik and choose the MFA policy

## Later

- [ ] Immich on the GPU, with Authentik login
- [ ] Power schedule for compute. The on and off times and the trigger are missing. The evening backup runs before the shutdown
- [ ] Rework the Home Assistant dashboards and move them to code where possible
- [ ] Clean shutdown of compute when the UPS battery runs low, with compute as a NUT client. Start with a battery test (see [ups.md](ups.md))
- [ ] Rebuild the edge on a blank machine from git and the OVH copy, and time it. Only the restore of the files and the database has been tested
- [ ] Turn off PXE and the option ROMs of the unused ML350 network ports at the next visit to the BIOS
