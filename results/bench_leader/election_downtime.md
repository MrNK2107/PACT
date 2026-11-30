# leader_elect: election downtime after the hub dies (s1_hub_loss, Decision 26)

30 seeds, 900 s, kill_service(central_hub) at 180 s. Seconds after the kill. "Reference" = the never-failing hub (`central_full`) on the same seed: how long until the next dispatch / claim would have come anyway (a dispatch needs an idle drone and an open task). Mean with 95 % bootstrap CI; n = runs where the event happened.

| Measure | Median s | Mean s [95 % CI] | n |
|---|---|---|---|
| kill -> first leader elected | 4.35 | 6.59 [5.02, 8.50] | 30/30 |
| kill -> first leader dispatch (ASSIGN sent) | 47.98 | 58.08 [44.20, 73.14] | 30/30 |
| kill -> first claim (leader_elect) | 52.80 | 61.45 [47.34, 76.43] | 30/30 |
| reference: kill -> next hub dispatch (central_full) | 47.00 | 53.73 [40.73, 67.87] | 30/30 |
| reference: kill -> next claim (central_full) | 47.10 | 53.83 [40.81, 67.96] | 30/30 |

Per run: elections started 5.8 [3.8, 7.9], leaders elected 1.2 [1.1, 1.5], step-downs 0.2 [0.1, 0.5], stale-leader assignments 0.00.
