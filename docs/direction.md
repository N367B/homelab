# Direction

Working page for the review started in December 2026. It keeps the decisions and the open questions about where this lab goes. The principles stay in the [README](../README.md#philosophy--goals) and concrete tasks stay in [todo.md](todo.md). Once a subject is settled, its result moves to the doc it belongs to and only the decision stays here.

## Decisions

| Date | Decision | Why |
| --- | --- | --- |
| 2026-12-20 | The lab is a playground first. Replacing a commercial service is welcome when the self-hosted one is better, but it is not a goal | Google Photos, for example, stays next to Immich. A Netflix replacement is more likely |
| 2026-12-20 | One user for now. Family and friends may come later, as a convenience and with nothing critical for them | No need to design for uptime or support today |
| 2026-12-20 | Compute runs on demand. It is turned on and off by hand, with no schedule | The noise that started this is mostly solved by the fan work and the new place of the server. A schedule only makes sense later, if other people use it and noise or power still matter |
| 2026-12-20 | Custom code is fine when the problem needs it, as long as it stays simple and easy to maintain | Writing it is cheap today. Keeping it understandable is the real cost |
| 2026-12-20 | The lab must run for months without attention | Time comes in bursts, with long evenings and then three months of nothing |
| 2026-12-20 | No fixed budget. Upgrades are decided one by one | Power cost is secondary, see below |

Compute drew 147 W on average over the 9 hours it was on from 19 to 20 December 2026. At an assumed 0.20 € per kWh that is about 0.70 € a day or 21 € a month when it never stops, and about 7 € a month at 8 hours a day.

## Already settled before this review

- The simplest solution wins, close to the official configuration of each project.
- A solution that works on only one operating system is rejected.
- Compute apps stay reachable from the LAN, with no firewall in front of them.
- Admin pages stay private. Public exposure is a deliberate choice per app.
- No real photos in Immich before its backup works.

## Subjects

Discussed in this order, since each one feeds the next.

| # | Subject | Expected result | State |
| --- | --- | --- | --- |
| 1 | Purpose. For whom, for what, and what is refused | A few rules that settle later choices | Settled, see above |
| 2 | Review of the code, the docs and past choices. Simplicity, upkeep, consistency, room to grow | A list of what to keep, simplify or remove | Done, results below wait for a decision |
| 3 | Work with AI agents. `AGENTS.md`, the devbox, reviews, who may deploy | One light workflow, with more care only for risky changes | To do |
| 4 | Data and backup | Where each kind of data lives, what may be lost, and a budget | To do |
| 5 | Apps. Sort the GitHub stars and the list in [services.md](services.md) | Yes, maybe or no for each, and a standard way to add one | To do |
| 6 | Security | The real risks, and the ones accepted on purpose | To do |
| 7 | Monitoring, development and comfort | Only what is missed in daily use | To do |

## Result of the repository review

Two reviewers read the whole repository separately in December 2026. Both keep the architecture as it is, with the edge, Caddy, Restic, SOPS, ntfy on the VPS, Incus with Docker inside and the fan and power code of the ML350. Nothing below is decided or done yet.

Proposed fixes, all small.

- Run the local and the OVH backup of the edge separately. Today a failed local backup also stops the offsite copy.
- Update Debian and Docker automatically inside the app containers, like on the devbox.
- Make disk self-tests and snapper cleanup work on a server that stays off for weeks.
- Run all the offline tests in CI and validate OpenTofu and Compose files there.
- Remove leftovers, such as the old `unbound` and `wireguard` roles (the second one after a week of wg-easy), the unused Docker network `edge` and stale lines in the docs.

Choices to make.

- Small apps together in one Incus container, with a dedicated one only for Immich, the GPU or risky experiments. A new app then takes a few files instead of 9 to 15.
- OpenTofu. One reviewer keeps it, the other would replace it with a short Ansible role because its two local state files per container can be lost. With few containers it matters less.
- Authentik. Both call it heavy for one user but do not ask to remove it. The choice is whether new apps use it by default.
- The addresses of the home network are in about twenty files outside the docs. Either read them from the inventory or keep the same subnet after a move, with a checklist in both cases.

## Open questions

- With Google Photos kept as the original, may real photos go into Immich before its backup works?
- Compute can be off for weeks. Backups, updates and alerts must catch up when it starts and stay quiet while it is off. The review found gaps in the disk self-tests, the snapshot cleanup, the updates inside app containers and the missing compute backup.
- A move is likely. The lab depends on the Freebox for its subnet, port forwarding and second DNS. What has to change with another router, provider or a shared public address?
- Dedicated router, VLANs and IPv6 have been in the TODO for a long time. Keep them for after the move, or drop them?
