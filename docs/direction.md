# Direction

Working page for the review started in December 2026. It keeps the decisions and the open questions about where this lab goes. The principles stay in the [README](../README.md#philosophy--goals) and concrete tasks stay in [todo.md](todo.md). Once a subject is settled, its result moves to the doc it belongs to and only the decision stays here.

## Decisions

| Date | Decision | Why |
| --- | --- | --- |
| | None yet | |

## Already settled before this review

- The simplest solution wins, close to the official configuration of each project.
- A solution that works on only one operating system is rejected.
- Compute apps stay reachable from the LAN, with no firewall in front of them.
- Admin pages stay private. Public exposure is a deliberate choice per app.
- No real photos in Immich before its backup works.

## Subjects

Discussed in this order, since each one feeds the next. Nothing here is started.

| # | Subject | Expected result | State |
| --- | --- | --- | --- |
| 1 | Purpose. For whom, for what, and what is refused | A few rules that settle later choices | Discussing |
| 2 | Review of the code, the docs and past choices. Simplicity, upkeep, consistency, room to grow | A list of what to keep, simplify or remove | To do |
| 3 | Work with AI agents. `AGENTS.md`, the devbox, reviews, who may deploy | One light workflow, with more care only for risky changes | To do |
| 4 | Data and backup | Where each kind of data lives, what may be lost, and a budget | To do |
| 5 | Apps. Sort the GitHub stars and the list in [services.md](services.md) | Yes, maybe or no for each, and a standard way to add one | To do |
| 6 | Security | The real risks, and the ones accepted on purpose | To do |
| 7 | Monitoring, development and comfort | Only what is missed in daily use | To do |

## Open questions

- The README says the lab runs family services, and those apps are planned on compute. Compute is also meant to be off when unused. Either it stays on, or these apps accept being away, or the essential ones move.
- Who else will rely on the lab, and who can help when something breaks and nobody is home?
- How much money and time per month is fine once things are in place?
- Dedicated router, VLANs and IPv6 have been in the TODO for a long time. Keep or drop?
- The fan control, power and iLO roles of the ML350 are about a third of the Ansible code. Is that worth its upkeep?
