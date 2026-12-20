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
| 2026-12-20 | Most apps run on compute. A few small ones that should always answer may go to the edge | The edge is always on and nearly idle, with 28 GB of memory free, but it also carries DNS and remote access |
| 2026-12-20 | On compute, one shared container for most apps, one for media, one for Immich, one for tests, and others only when an app needs it | Fewer files per app. The details wait for the list of apps |
| 2026-12-20 | One level of care for the whole repository, with no formal zones | Critical parts already get more attention |
| 2026-12-20 | Agents keep broad freedom, and trying the state of the art with them is part of the fun | The lab holds very little personal data today, so the worst case is mostly rebuilding it. To look at again when real photos or documents arrive |
| 2026-12-20 | The small fixes from the repository review are approved | They matter for a lab left alone for months |

Compute drew 147 W on average over the 9 hours it was on from 19 to 20 December 2026. At an assumed 0.20 € per kWh that is about 0.70 € a day or 21 € a month when it never stops, and about 7 € a month at 8 hours a day.

## Already settled before this review

- The simplest solution wins, close to the official configuration of each project.
- A solution that works on only one operating system is rejected.
- Compute apps stay reachable from the LAN, with no firewall in front of them.
- Admin pages stay private. Public exposure is a deliberate choice per app.
- No real photos in Immich before its backup works.

## Timeline

The order matters more than the dates. One subject at a time is open for a decision, while the next ones are being prepared. "Prepared" means options with a recommendation, never a change on the servers.

| # | Subject | Question to answer | State | Needed from Noé |
| --- | --- | --- | --- | --- |
| 1 | Purpose | What is the lab for, and for whom | Decided on 2026-12-20 | |
| 2 | Repository review | Is the base simple and healthy | Reviewed on 2026-12-20, approved fixes in progress | Merge the fixes |
| 3 | Long term | What could the lab become in one to three years, and what is missing or wrong in the current shape | Options ready, waiting for a decision | Reaction to the options |
| 4 | Agents and development | How agents work here, what `AGENTS.md` must say, what the devbox is for, who deploys | Options ready, waiting for a decision | Level of freedom |
| 5 | Apps | What is worth installing among the GitHub stars and [services.md](services.md), and where it runs | After 3 | Wishes and daily needs |
| 6 | Data | What would hurt to lose, where it lives and how it is saved | After 5, since the apps decide the data | What cannot be replaced |
| 7 | Security | What changes once personal data arrives | With 6 | Accepted risks |
| 8 | Monitoring and comfort | What is missing in daily use | After a few weeks with real apps | What gets annoying |
| 9 | Move | What to redo with another router or provider | When a date is known | The date |

### Done so far

| When | What |
| --- | --- |
| October 2026 | Network on `192.168.7.0/24`, compute hardware tested |
| 2026-12-13 | Compute on its final system, alerts through ntfy on the VPS |
| 2026-12-19 | Storage pools, quiet fans, Immich for testing |
| 2026-12-20 | HTTPS, GPU and single login for Immich, wg-easy VPN, dashboard, automatic edge updates, backup checks, devbox for agents |

## Result of the repository review

Two reviewers read the whole repository separately in December 2026. Both keep the architecture as it is, with the edge, Caddy, Restic, SOPS, ntfy on the VPS, Incus with Docker inside and the fan and power code of the ML350.

Approved fixes, all small.

- Run the local and the OVH backup of the edge separately. Today a failed local backup also stops the offsite copy.
- Update Debian and Docker automatically inside the app containers, like on the devbox.
- Make disk self-tests and snapper cleanup work on a server that stays off for weeks.
- Run all the offline tests in CI and validate OpenTofu and Compose files there.
- Remove leftovers, such as the old `unbound` and `wireguard` roles (the second one after a week of wg-easy), the unused Docker network `edge` and stale lines in the docs.

Still open.

- OpenTofu keeps its state in local files on one PC. A bucket on the OVH S3 storage already in use would fix that, separate from the backups and encrypted by OpenTofu. Locking has to be checked with OVH first.
- Both reviewers call Authentik heavy for one user but do not ask to remove it. Use it for an app only when the app supports it natively.

## Options waiting for a decision

### Long term

- A quiet lab. The edge runs alone and compute is turned on for a film or a project.
- A small shared service. Family or friends really use it, so compute stays on more and data needs real backups.
- A workshop for infrastructure and AI, where environments are made to be deleted.

Recommended is the first as a base and the third as the playground. The second only comes if someone asks for it. Apps are added one at a time and kept only when they are used.

### Agents

- As today. Agents prepare, Noé merges, deploys run from the workstation that holds the keys.
- The same, plus a test container on compute where agents deploy on their own.
- Agents also merge and deploy alone on every server.

Recommended is the second. The devbox stays without the main keys in every case.

## Open questions

- With Google Photos kept as the original, may real photos go into Immich before its backup works?
- Compute can be off for weeks. Backups, updates and alerts must catch up when it starts and stay quiet while it is off. The review found gaps in the disk self-tests, the snapshot cleanup, the updates inside app containers and the missing compute backup.
- Dedicated router, VLANs and IPv6 have been in the TODO for a long time. Keep them for after the move, or drop them?
