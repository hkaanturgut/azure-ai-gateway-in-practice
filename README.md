[![More agents = better code? Agensh coding teams behind Azure AI Gateway. Score on the same coding task, 45 min, same token limit: 1 agent 17.9%, 2 agents 17.2%, 4 agents 23.0%, 8 agents no score. Stack: Microsoft Agensh, Azure AI Gateway, Microsoft Foundry](docs/media/thumbnail.png)](https://www.hkaanturgut.com/blog/azure-ai-gateway-in-practice/)

# Agent teams on Azure: Azure AI Gateway + Microsoft Agensh

A learning project in two parts, companion to the blog post
[Agent teams on Azure](https://www.hkaanturgut.com/blog/azure-ai-gateway-in-practice/) and a
[silent 5-minute video](https://github.com/hkaanturgut/azure-ai-gateway-in-practice/releases/tag/agent-teams-video).

1. **[Part 1](part1-gateway/): Azure AI Gateway, hands on.** The standalone gateway
   (`Microsoft.ApiManagement/aigateways`, GA 2026-11-17) in front of two keyless Foundry regions:
   one endpoint, failover, token limit, cost limit, per-caller telemetry.
2. **Part 2: agent teams behind the gateway.** gpt-5.4-mini in Foundry, one gateway key per run, and
   [Microsoft Agensh](https://github.com/microsoft/agensh) running a 45-minute
   [ProgramBench](https://github.com/facebookresearch/ProgramBench) task (rebuild `ditaa` from its binary):
   one Codex agent vs four Codex agents vs four Copilot CLI agents, same token rate.

[![Watch the 96-second video: a narrated tour of the agent metrics dashboard](docs/media/video-poster.jpg)](https://www.hkaanturgut.com/blog/azure-ai-gateway-in-practice/#the-video)

*Click to play in the browser (96 seconds, AI voice-over).*

> **Two products share the name.** "AI gateway in API Management" is a set of policies on the APIM
> gateway. "Azure AI Gateway" is a separate resource with its own portal and CLI (`az aigateway`).
> This repo uses the standalone one. See [docs/apim-vs-ai-gateway.md](docs/apim-vs-ai-gateway.md).

## Part 1 architecture

![Architecture: an app calls the chat alias on Azure AI Gateway with one key; the gateway routes to Foundry East US 2 first and Sweden Central second, and logs to Application Insights](docs/diagrams/gateway.png)

## Part 2 architecture

![Architecture: agent containers on an Azure VM call an egress proxy, which calls Azure AI Gateway with one key per run; the gateway calls gpt-5.4-mini in Foundry with its managed identity and logs to Application Insights, which feeds the dashboard](docs/diagrams/agent-teams.png)

<details>
<summary>Text version of this diagram</summary>

```
  Azure VM (Docker, Agensh 1.5)                 Azure AI Gateway                 Foundry
  ┌──────────────────────────────┐   one key    ┌───────────────────────┐        ┌───────────────────┐
  │ Gitea · Mattermost · board   │── per run ──▶│ alias "chat"          │──MI──▶ │ gpt-5.4-mini      │
  │ 1 or 4 coding agents per run │  (Key Vault) │ 400K tokens/min/key   │        │ East US 2, 780K   │
  │ egress proxy meters usage    │              │ $10/month cost limit  │        │ key auth disabled │
  └──────────────────────────────┘              └──────────┬────────────┘        └───────────────────┘
        ▲ SSH tunnel (NSG: owner IP only)                  ▼
     dashboard on the Mac                         Application Insights
```

</details>

## Results (2026-12-20, details in [evidence/agent-teams/RESULTS.md](evidence/agent-teams/RESULTS.md))

| Run | Canonical score | Tests passed | Gateway calls throttled |
|---|---|---|---|
| Solo · Codex ×1 | 16.75% | 102 / 609 | 46 / 679 |
| Team · Codex ×4 | **20.03%** | **122 / 609** | 1,593 / 2,779 |
| Team · Copilot ×4 | 3.78% | 23 / 609 | 943 / 1,609 |

What it took to get there:

- **Attempt 0, aborted:** priority failover to a second Foundry account returned
  `400 invalid_encrypted_content`. Agent sessions replay encrypted reasoning that only the producing
  account can decrypt. The alias now routes to one deployment.
- **Attempt 1, void:** the reference binary unpacks its jar to `/tmp`; all three runs shipped it
  (98.97%). Closed with a brief rule, [`agensh/watchdog.sh`](agensh/watchdog.sh) and
  [`agensh/gate.py`](agensh/gate.py).
- **The cost limit never metered gpt-5.4-mini** (`$0` after ~39M input tokens).

One task and one run each: a direction, not a statistic. The solo agent wrote Java and the Codex team wrote Python, so
the 3-point gap can't be credited to team size alone.

## How many agents are worth it? (2026-12-21)

Same task with **1, 2, 4 and 8 Codex agents**, all in Java, one after another, with the same 800K tokens/min limit each:

| Agents | Final score | Model cost | Agents that pushed code | Agent time waiting for the model |
|---|---|---|---|---|
| 1 | 17.90% | $2.61 | 1 of 1 | 0% |
| 2 | 17.24% | $3.20 | 1 of 2 | 4% |
| 4 | **22.99%** | $4.27 | 1 of 4 | 33% |
| 8 | no score (program waits ~20 s before exiting; tests timed out) | $5.34 | 3 of 8 | 57% |

More agents didn't mean more shipped work, and the model quota capped the bigger teams. One run each.
Details: [evidence/team-size/RESULTS.md](evidence/team-size/RESULTS.md). Plan and commands:
[docs/TEAM-SIZE-PLAN.md](docs/TEAM-SIZE-PLAN.md).

## Layout

| Path | What |
|---|---|
| `infra/` | Part 2 Bicep (subscription scope), mostly Azure Verified Modules: identity, Key Vault, Log Analytics + App Insights, Foundry, NSG, VNet, Bastion Developer, VM. The gateway is a raw resource (no AVM module or Bicep types yet) |
| `tools/gateway.py` | Providers, alias, one key per run into Key Vault, policies, App Insights exporter |
| `tools/tunnel.py` | SSH port forwards to the dashboard, Gitea and Mattermost |
| `tools/make_video.py` | Renders the video from the run logs (cards + replay), no screen capture |
| `agensh/` | VM setup, worker images, run launcher, dashboard, hardening (`harden.py`, `watchdog.sh`, `gate.py`), analysis (`compare.py`, `timeline.py`, `worker_report.py`, `jarwatch.py`) |
| `agensh/round.sh` | The team-size round: `loadtest.py`, then `sweep.py` (record, export, report) and `score-round.sh` |
| `tests/` | Local checks for that tooling, no Azure needed: `python3 -m unittest discover tests` |
| `evidence/agent-teams/` | Results, eval files, run timeline, dashboard snapshots |
| `part1-gateway/` | Part 1: scripts, demo app, findings, evidence |
| `tools/make_media.py` | Renders the narrated metrics video, blog screenshots and link-preview card. Edit the voice-over in [`video/narration.md`](video/narration.md) |
| `tools/make_diagrams.py` | Draws the architecture diagrams in `docs/diagrams/` |
| `docs/` | Plan, sources, APIM vs AI Gateway, diagrams |

## Run Part 2

Prereqs: Azure CLI with the `aigateway` extension, [uv](https://docs.astral.sh/uv/), an SSH key, and
quota for `gpt-5.4-mini` GlobalStandard and a 16-vCPU VM. Every `az` call passes `--subscription`.

```sh
export OWNER_IP=<your public IP> OWNER_OBJECT_ID=<your Entra object id> ADMIN_SSH_PUBLIC_KEY="$(cat ~/.ssh/<key>.pub)"
az deployment sub what-if  --subscription <id> -l eastus2 -f infra/main.bicep -p infra/main.bicepparam
az deployment sub create   --subscription <id> -l eastus2 -f infra/main.bicep -p infra/main.bicepparam
python3 tools/gateway.py                     # providers, alias, keys -> Key Vault, policies
# on the VM (see agensh/): host-setup.sh, build-workers.sh, upstream-env.sh, harden.py brief, harden.py refhash
bash ~/run.sh solo preflight && bash ~/run.sh solo launch      # same for team-codex, team-copilot
python3 gate.py <submission.tar.gz>          # before you trust any score
```

The VM runs about 45 minutes per round plus scoring. Delete the resource group when you're done.

## Cost

| Item | Price |
|---|---|
| AI Gateway | Free until **2027-01-01**. Then 10k requests/month free, then $500/gateway/month incl. 10M requests |
| Foundry tokens | gpt-5.4-mini, about 39M input tokens (mostly cached) per round of three runs |
| VM | `Standard_D16as_v7` while it runs; deallocate or delete after |

Sources are listed in [docs/sources.md](docs/sources.md).

## License

MIT. Product icons in [docs/diagrams/icons](docs/diagrams/icons/README.md) keep their own licenses and trademarks.
