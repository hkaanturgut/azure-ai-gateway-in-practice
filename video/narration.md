<!--
Voice-over for the short metrics video. Edit the text, then run:  uv run tools/make_media.py
Each "## scene" is one shot; each line is one spoken sentence and one caption.
Keep the scene names and exactly four lines under "replay": the picture is timed to them.
Numbers come from evidence/agent-teams/RESULTS.md.
-->

## dashboard
One coding agent, or a team of four?
I gave them the same model, the same task, and the same token budget, for 45 minutes.
This is the dashboard at the end of the run.

## usage
The solo Codex agent made 362 model calls and used 10 million tokens.
The Codex team made about a thousand calls, and the Copilot team made 674.
Each team used around 15 million tokens.

## limits
But every run has one key, capped at 400 thousand tokens a minute.
The gateway turned away 1,593 of the Codex team's 2,779 calls, and 943 of the Copilot team's 1,609.
Foundry itself throttled just seven.

## cost
One number to watch is gateway cost.
It still reads zero after 39 million input tokens, so the monthly limit would never have stopped this model.

## replay
Here is the whole run, replayed from the logs.
The solo agent merges its rebuild at minute 7.
The Codex team merges at minute 24.
The Copilot agents each write their own version, in three languages, and nothing is merged until minute 41.

## results
The Codex team passed 122 of 609 tests, the solo agent 102, and the Copilot team 23.
In this run, four agents beat one only when they shared code early.
It's one task and one run each, so read it as a direction, not proof.
The dashboard, the logs and all the code are on GitHub.
