# Agent teams on Azure: results (2026-12-20)

Task: ProgramBench `stathissideris__ditaa.f2286c4` (rebuild ditaa from its behavior), 45 min per run,
gpt-5.4-mini in Foundry East US 2 behind Azure AI Gateway alias `chat`, effort medium.
Each run has its own gateway key with the same limit: 400K tokens/min.

## Run 2 (valid): launched 20:10 UTC with the reference-jar shortcut closed

| run | harness | agents | canonical score | tests passed | language | gateway calls | throttled by key limit | input tokens | output tokens |
|---|---|---|---|---|---|---|---|---|---|
| solo | Codex 0.179.0 | 1 | **16.75%** | 102 / 609 | Java (`Ditaa.java`, 42 KB) | 679 | 46 | 9.89M | 159K |
| team-codex | Codex 0.179.0 | 4 | **20.03%** | 122 / 609 | Python (`src/ditaa.py`, 26 KB) | 2,779 | 1,593 | 14.26M | 280K |
| team-copilot | Copilot CLI 1.0.129 | 4 | **3.78%** | 23 / 609 | Java + Python (30 KB) | 1,609 | 943 | 15.02M | 192K |

- Canonical score = `pbench_score_report.py` (ProgramBench `score_instance`, deduplicated, ignored tests removed).
  The chain's SCORE line counts every row (681): solo 22.61%, team-codex 24.82%, team-copilot 5.29%.
- `gate.py`: all three submissions PASS (no `.jar`/`.class`, no reference bytes).
- Foundry East US 2 saw 1,528 calls, 7 throttled (capacity 780K TPM). The throttling teams felt came from
  their own per-key limit: four agents share one key's 400K tokens/min, the same budget the solo agent gets.
- Watchdog removed 210 unpacked reference jars from worker `/tmp`; agents ran the reference with no
  jar errors, and none of them read or copied the jar (3 jar-related calls, all excluding or auditing jars).
- Gateway cost header (`x-cost-per-month-consumed`) stayed $0 for the whole run: the cost limit does not
  meter gpt-5.4-mini.

## Run 1 (void): launched 18:31 UTC

Scores 98.97% (solo), 29.96% (team-codex), 98.97% (team-copilot) are void. The reference is an ELF stub that
unpacks its jar to `/tmp/ditaa_embed.jar` and runs `java -jar` as the agent's uid. Agents found it with
`find / -name '*ditaa*'` and shipped it behind a one-line `compile.sh`. `gate.py` marks all three VOID.
Fix: brief rule 4, `watchdog.sh`, `gate.py` (agensh/).

## Run 0 (aborted): launched 18:23 UTC

East US 2 (200K TPM) returned 429, the gateway failed over to Sweden Central, and Sweden returned
`400 invalid_encrypted_content`: Codex replays encrypted reasoning items that only the Foundry account
that produced them can decrypt. Fix: alias `chat` routes to East US 2 only; primary scaled to 780K TPM.

## Caveats

One task, one run each: no variance estimate. Teams split one key's token budget four ways, so this
compares solo and team at equal token rate, not equal tokens per agent.
Languages differed (solo Java, team-codex Python), so the solo vs team gap mixes team size with language.
Agent-minutes between a refused model call (429 or 503) and that agent's next answered one, from `run2-timeline.json` with
`refused_seconds` in `agensh/sweep.py`: solo 1.4 of 45, team-codex 78.6 of 180, team-copilot 35.0 of 180.
The next round fixes the language and raises the limit: [docs/TEAM-SIZE-PLAN.md](../../docs/TEAM-SIZE-PLAN.md).

## Why team-copilot scored 3.78%

From `agensh/worker_report.py` and `agensh/timeline.py` on the run-2 trajectories (minutes since the first model call):

| | team-codex | team-copilot |
|---|---|---|
| first change merged to main | minute 24 (worker3) | minute 41 (worker3) |
| languages written | Python (+ Java experiments) | Java, Python, Go |
| agent turns per worker | 7 to 9 | 3 to 4 |
| gateway calls throttled by the key limit | 57% | 59% |

- The four Copilot workers each rebuilt the whole program on their own, in three languages: worker1 Java
  (`Ditaa.java`, stopped at minute 35 without pushing), worker2 Python (tried to push straight to `main` at minute 44,
  still mid-rebase at the deadline), worker3 Python plus an unused Java copy (merged at minute 41),
  worker4 Go (`main.go`, committed at the deadline, never pushed).
- Shipped result: worker3's 353-line `ditaa.py` scaffold. `compile.sh` runs only the Python; the 347-line
  `DitaaApp.java` in the same commit is dead code.
- Copilot CLI ran few, long turns (3 to 4 per worker against 7 to 9 for Codex), so board claims and wake-ups
  between turns had little chance to redirect work. The Codex team merged a working Python rebuild 17 minutes earlier; its
  worker4 PR was still open at the deadline, so each team shipped one worker's code.
- Both teams hit the shared key limit about equally, so throttling does not explain the gap.
