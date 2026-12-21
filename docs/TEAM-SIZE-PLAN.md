# Plan: how many agents are worth it?

Status (2026-12-21): **round done.** Results: [evidence/team-size/RESULTS.md](../evidence/team-size/RESULTS.md).
This replaces the "one agent vs a team of four" question in [PLAN.md](PLAN.md).

## Why a new round

Run 2 (2026-12-20) had one Codex agent at 16.75% and four at 20.03%. That gap can't be credited to team size:

- The solo agent wrote Java and the team wrote Python. The brief let them choose.
- It was one run each, and 20 tests out of 609 can be luck.
- The team shared one 400K tokens/min key. By `agensh/sweep.py`'s measure on the saved timeline, its agents spent
  about 79 of their 180 agent-minutes between a refused call and the next answered one. Solo spent 1.4 of 45.

## What changes

| | Run 2 | This round |
|---|---|---|
| Question | Does a team of 4 beat 1? | How many agents are worth it? |
| Team sizes | 1 and 4 | 1, 2, 4 and 8 |
| Agent CLI | Codex and Copilot | Codex only, so team size is the only difference |
| Language | agents chose | Java for everyone (rule 5 in the brief, checked by `gate.py --java`) |
| Token limit | 400K/min per run | higher, the same for every run |
| Order | at the same time | one after another, so runs don't compete for the model |

The task (ditaa), the model (gpt-5.4-mini, medium effort), 45 minutes and the hidden tests stay the same.
The Copilot result from run 2 stands as a separate finding.

## Steps

| # | Step | Estimate (USD) | Status |
|---|---|---|---|
| 1 | Stop the VM until the round starts | saves about $19/day | done (the VM stops itself after a round) |
| 2 | 10-minute load test: how many tokens per minute the model really serves | a few dollars | done |
| 3 | One round: 1, 2, 4 and 8 agents, all Codex, all Java, same prompt, 45 min each | about $35, 4 to 6 h | done: $15 of tokens, 6.5 h with scoring |
| 4 | Compare score, score over time, cost per passed test and throttling | $0 | done |
| 5 | Repeat twice if the trend looks interesting, since one run can be luck | about $70 | after January 10 |

One round now, the repeats after January 10.

| Agents | Model cost per run | Tokens/min needed | At 800K tokens/min |
|---|---|---|---|
| 1 | $2 | 0.3M | fits |
| 2 | $4 | 0.6M | fits |
| 4 | $8 | 1.2M | some throttling |
| 8 | $17 | 2.3M | probably throttled |

These estimates assume every agent works at the solo agent's pace from run 2. If 8 agents are throttled, their score says
what 8 agents do with this quota, not what 8 agents can do. The report puts waiting time beside each score for that reason.

Not in this round:

- **16 and 32 agents:** about $100 more, and probably a higher model quota.
- **64 and 128 agents:** about $400, and at Agensh's default pace agent 128 wakes after about 64 minutes, longer than the run.
  Agensh's published Pandoc result covers that range: 33.89% with 1 agent, 50.94% with 128 (6 hours).

## Run it

Azure steps, from the repo root on your machine. `<sub>` is the subscription id.

```sh
az vm deallocate --subscription <sub> -g rg-agt-agent-teams -n vm-agt-agents   # step 1: disk and data stay
az vm start      --subscription <sub> -g rg-agt-agent-teams -n vm-agt-agents   # when you're ready for step 2
ACTIVE_REGION=secondary TOKEN_LIMIT_PER_MIN=800000 COST_LIMIT_PER_MONTH=25 python3 tools/gateway.py   # four new keys, equal higher limits
```

- **800K tokens/min** sits just above the deployment's 780K capacity. See the load test below for why it isn't higher.
- **`ACTIVE_REGION=secondary`** sends `chat` to Sweden Central, with the two regions' capacities swapped (780K and 100K).
- **$25/month** replaces $10 because the 8-agent run is estimated at $17. The gateway didn't meter this model's cost in run 2,
  but if it starts to, a $10 cap would cut that run off halfway.

Then copy `agensh/` to the VM as one folder, and on the VM:

```sh
for r in codex-1 codex-2 codex-4 codex-8; do bash agensh/upstream-env.sh $r <gateway-host> <key-vault> <identity-client-id>; done
python3 agensh/harden.py brief && python3 agensh/harden.py java && python3 agensh/harden.py refhash
python3 agensh/loadtest.py                              # step 2: 10 minutes, stops at $5
nohup bash agensh/round.sh > ~/round.log 2>&1 &         # steps 3 and 4: ends with ROUND-DONE
```

`round.sh` won't start without the brief rules, the reference hash and a load test. It preflights all four sizes before the
first one runs. Results land in `~/round/report.json`, with a Markdown table at the end of `~/round.log`.
Start the dashboard with `DASH_ROUND=size DASH_LIMIT="800K tokens/min, $25/month" DASH_SINCE=<start time>` to watch it.

Deallocate the VM again when you see `ROUND-DONE`.

## What the load test found (2026-12-21)

Numbers: [`evidence/team-size/loadtest.json`](../evidence/team-size/loadtest.json).

1. **More callers, less throughput.** With the key limit out of the way (5M/min), 4 callers got 1.15M tokens/min and
   8 callers got 0.38M. When Foundry returns 429, the gateway's circuit breaker opens. With one backend in the pool,
   *every* caller then gets `503` until it closes. A key limit near the model's capacity makes the gateway refuse
   single calls instead.
2. **East US 2 was stalling.** The gateway's logs show calls hanging with no answer from about 06:00 UTC that day, and
   none the day before. 12 of 200 tiny calls through the gateway hung for more than 15 seconds. Calls straight to that
   Foundry endpoint hung too, so the gateway was not the cause. Sweden Central had no stall in 200 direct calls.
3. **So the round runs on Sweden Central.** Switching took one alias change and a capacity swap; no agent setting
   changed. It was done before the round, because agents can't change region mid-session (run 0 in
   [RESULTS.md](../evidence/agent-teams/RESULTS.md)).

## What is measured

| Measure | How |
|---|---|
| Final score | ProgramBench's canonical score at minute 45, after the integrity gate |
| Score every 15 minutes | what was merged to `main` at minutes 15 and 30, scored the same way. This is the speed comparison |
| Cost per passed test | input, cached input and output tokens at list price, divided by tests passed. The VM isn't included |
| Tokens | from Agensh's egress proxy, shown beside each score |
| Throttling | calls refused with 429 or 503, and agent-minutes until that agent's next answered call. The proxy retries some refusals itself and doesn't log them, so the gateway's own count is higher |
| Merge conflicts | agent-minutes in tool calls that merge, rebase or cherry-pick |

Scoring starts after the last run, so it never takes CPU from agents that are still working.

## Decision after the round

The answer replaces or qualifies "a team of 4 beats 1" in the blog post, the preview card and the video, whichever way it goes.
Then: LinkedIn, and the two repeats after January 10 if the trend is worth it.

AKS is not part of this plan. Agensh runs on the VM with Docker Compose.
