# Direction

This page keeps track of the review started in December 2026. The goal is to decide what this lab should become, then bring the code and the docs in line with it. The principles stay in the [README](../README.md#philosophy--goals) and the detailed tasks in [todo.md](todo.md).

Each subject has points to discuss. A decision is written here when it is taken, and its work goes to the actions. A subject can stay partly open when a point is long or depends on another one, and several can move at the same time.

Current subject is 2, the architecture.

## Points to discuss

States are open, decided, later (with what it waits for) and dropped.

### 1. Purpose

| Point | State |
| --- | --- |
| What the lab is for, and for whom | Decided |
| When compute runs | Decided, on demand |
| Money and time | Decided, no fixed budget |
| Main direction for the next year. A quiet lab, a service shared with others, or a workshop for infrastructure and AI | Decided, a workshop on top of a small quiet base |
| What this direction changes in practice | Decided, see below |
| Which old goals are still wanted, and which become a distant "maybe one day" | Decided, sorted in [todo.md](todo.md#maybe-one-day) |

### 2. Architecture

| Point | State |
| --- | --- |
| Edge, compute and VPS as the overall shape | Reviewed, both reviewers keep it |
| The other tools. Ansible, Incus with Docker inside, Caddy, AdGuard with Unbound, Restic, SOPS, ntfy | Reviewed, both reviewers keep them |
| Which apps run on the edge and which on compute | Decided in principle, the list comes with subject 4 |
| How containers are grouped on compute | Decided in principle, the list comes with subject 4 |
| Whether OpenTofu stays, and where its state lives. Today it is in local files on one PC, a separate encrypted bucket on OVH S3 is the candidate | Open |
| Whether new apps use Authentik by default | Open |
| What still works when the edge or the workstation is dead, and how compute is repaired when the devbox on it is down | Open |
| Compute after weeks off. Updates, backups and alerts catch up when it starts and stay quiet while it is off | Open, partly done with #58 |
| Age of the hardware. The compute disks have 50,000 to 62,000 hours | Open |
| What is too complex in the code and the docs, seen as a whole | Open |
| Network. Dedicated router, VLANs, IPv6 | Later, after a move |
| Home addresses written in about twenty files | Dropped, the new router gets the same `192.168.7.0/24` |

### 3. Working with agents

| Point | State |
| --- | --- |
| How free agents are. As today, with a test container where they deploy alone, or alone everywhere | Open |
| A shorter `AGENTS.md`, and which rules are checked by CI instead | Open, a draft exists |
| The role of the devbox, and where the keys live | Open |
| Which changes need a review, and how heavy it is | Open |
| How decisions, running work and waiting work are followed | Started with this page |

### 4. Apps

| Point | State |
| --- | --- |
| How an app is chosen, tried, kept or removed | Open |
| Sorting the 356 GitHub stars and the list in [services.md](services.md) | Later, needs the direction from subject 1 |
| A simple standard way to add one | Later, with the first new app |
| Media, and whether it needs the GPU | Later, with the choice of apps |

### 5. Data and security

| Point | State |
| --- | --- |
| What cannot be replaced, and what may be lost | Open |
| Where the SOPS age key and the SSH keys are kept, and how they come back after the loss of the workstation | Open |
| Real photos in Immich before its backup works, with Google Photos kept as the original | Open |
| Backup of compute, second local copy, offsite copy | Later, needs the apps and their data |
| What agents and the workstation can reach | Later, with subject 3 |
| Public exposure | Later, per app |

### 6. Comfort

| Point | State |
| --- | --- |
| Metrics and logs | Later, after some weeks of real use |
| Dashboard widgets and Home Assistant dashboards | Later |
| Development tools on the devbox | Later, with subject 3 |

### Kept in mind

- A move to another place, with its router and provider.
- Opening the lab to family and friends.
- Kubernetes to learn.
- A local AI setup on the RTX 3060.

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
| 2026-12-20 | The direction for the next year is a workshop, to try, break and compare things, on top of a small base that rarely changes | This is mostly how the lab already works. The edge is stable and the experiments happen mainly on compute |
| 2026-12-20 | The edge and the VPS are the base that is always on. They mostly change to repair, update or simplify, and a new app goes there when it should always answer, with some freedom | A problem there affects DNS, the VPN and the house |
| 2026-12-20 | Compute is the workshop, and it can also hold stable apps. Experiments go in the test container, and an app worth keeping moves to a stable one | Stable does not mean always on. Without this there is no place for an app that must work well but only when compute runs |
| 2026-12-20 | Preferences and not rules. Start an app from a real wish, remove what is not used, and avoid building for needs that do not exist yet | Trying something only because it is fun stays a good reason |
| 2026-12-20 | The old goals are all kept. The ones not planned go to a "maybe one day" list, sorted by priority and by what makes them worth doing | Nothing there is wrong, it is only not for now |

Compute drew 147 W on average over the 9 hours it was on from 19 to 20 December 2026. At an assumed 0.20 € per kWh that is about 0.70 € a day or 21 € a month when it never stops, and about 7 € a month at 8 hours a day.

Settled before this review.

- The simplest solution wins, close to the official configuration of each project.
- A solution that works on only one operating system is rejected.
- Compute apps stay reachable from the LAN, with no firewall in front of them.
- Admin pages stay private. Public exposure is a deliberate choice per app.
- No real photos in Immich before its backup works.

## Actions

| Action | From | State |
| --- | --- | --- |
| Create the test container on compute | 1 | To do, its shape comes with subject 2 and its agent access with subject 3 |
| Remove the old `wireguard` role | 2 | After a week of wg-easy, around 2026-12-27 |
| Check the first automatic update of the edge | 2 | After the night of 2026-12-21 |

## Done

| When | What |
| --- | --- |
| October 2026 | Network on `192.168.7.0/24`, compute hardware tested |
| 2026-12-13 | Compute on its final system, alerts through ntfy on the VPS |
| 2026-12-19 | Storage pools, quiet fans, Immich for testing |
| 2026-12-20 | HTTPS, GPU and single login for Immich, wg-easy VPN, dashboard, automatic edge updates, backup checks, devbox for agents, all tests in CI with unused parts removed, independent edge backups, automatic updates in the Immich container, Authentik without Docker access |
