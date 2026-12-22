# Team-size round: results (2026-12-21)

Task: ProgramBench `stathissideris__ditaa.f2286c4`, 45 minutes per run, one run after another (16:27 to 19:36 UTC).
Codex 0.179.0 only, Java for everyone (brief rule 5, checked by `gate.py --java`), gpt-5.4-mini at medium effort in
Foundry **Sweden Central** (780K capacity), behind Azure AI Gateway alias `chat`. Each run had its own key with the
same limit: 800K tokens/min. Why Sweden and why 800K: [load test](../../docs/TEAM-SIZE-PLAN.md#what-the-load-test-found-2026-12-21).

| Agents | Score at 15 min | at 30 min | Final (45 min) | Tests passed | Model cost | Cost per passed test | Calls refused | Agent-minutes waiting after a refusal | Agents that pushed code |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 17.90% | 17.90% | **17.90%** | 109 / 609 | $2.61 | $0.024 | 0 / 372 | 0 of 45 | 1 of 1 |
| 2 | 19.05% | 13.46% | **17.24%** | 105 / 609 | $3.20 | $0.030 | 30 / 450 | 4 of 90 | 1 of 2 |
| 4 | nothing merged | 22.99% | **22.99%** | 140 / 609 | $4.27 | $0.030 | 253 / 779 | 60 of 180 | 1 of 4 |
| 8 | nothing merged | no score | **no score** | – | $5.34 | – | 586 / 1,323 | 205 of 360 | 3 of 8 |

- Score: ProgramBench's canonical score (`pbench_score_report.py`), after the integrity gate. All submissions PASS the
  gate and are Java. Per-checkpoint score files: [`scores/`](scores/). Machine-readable: [`report.json`](report.json).
- 15 and 30 minutes: what the team had merged to `main` at that minute, scored the same way (`sweep.py`). The 1-agent
  run has no separate 30-minute file because `main` didn't change after minute 15.
- Cost: input, cached input and output tokens from Agensh's egress proxy at list price ($0.75, $0.075 and $4.50 per 1M).
  The VM isn't included. Whole round, with the load test and VM: about $20.
- "Pushed code": any `git push` by that agent, from `agensh/worker_report.py` (`workers-N.txt` in this folder).

## Why the 8-agent run has no score

Its program renders correctly but waits about 20 seconds before exiting, on every drawing (21 s wall, 2 s CPU on a
three-line input; the 1- and 4-agent programs exit in 4 s and 1.3 s). Across 609 tests that is hours, so the evaluator's
test branch timed out twice (more than an hour each). 77 tests ran before that, and 54 of them passed. It is reported as
no score, the rule every other run was held to, not re-run with a longer limit.

## What it says

- **More agents didn't mean more shipped work.** Only one agent pushed code in the 2- and 4-agent runs, and three in the
  8-agent run. The rest explored, tested and wrote code that never reached `main`.
- **One agent was fastest to a result:** it pushed at minute 5 and held 17.90% from minute 15 on. The 4-agent team had
  nothing on `main` at minute 15 and reached its best score by minute 30.
- **4 agents scored highest,** 5 points above 1 agent, at about 1.3 times the cost per passed test.
- **The model quota was the ceiling.** With 800K tokens/min per run, the 4-agent run spent a third of its agent time
  waiting and the 8-agent run more than half. 8 agents on this quota measures this quota, not 8 agents.
- **One run each.** A 5-point difference on one task is a direction, not a result. Repeats are planned after January 10.

Merge-conflict time was 0 agent-minutes in every run: agents that didn't push never had to merge.
