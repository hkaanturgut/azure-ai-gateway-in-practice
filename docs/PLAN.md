# Plan: Agent teams on Azure — Foundry + AI Gateway + Agensh

> Run on 2026-12-20. The next round (1, 2, 4 and 8 agents) is in [TEAM-SIZE-PLAN.md](TEAM-SIZE-PLAN.md).

Status: draft for owner review (2026-12-19). Nothing in this plan is deployed yet beyond the
existing gateway demo (rg-aigw-demo).

## 1. Objective

A learning project: host a model in Microsoft Foundry, govern it with Azure AI Gateway, and let
**Agensh** run a small software task twice — **one agent vs a team of four** — with the same
model and time budget. The gateway is the referee: every run has its own key, budget and telemetry.

Questions the project answers:

1. Does a 4-agent team beat a single agent on the same task and time? By how much, at what cost?
2. What does it take to govern an agent team (budgets, failover, audit) on Azure?
3. How do you host a multi-agent harness securely on Azure?

## 2. Tech stack (introduced in the blog/video in this order)

| Layer | Tech | Role |
|---|---|---|
| Model | Microsoft Foundry, `gpt-5.4-mini` (GlobalStandard, East US 2 + Sweden Central) | The model, keyless (`disableLocalAuth`) |
| Governance | Azure AI Gateway | One endpoint, alias failover, per-run token/cost limits, telemetry |
| Agents | Microsoft Agensh v1.5 + Codex as the single-agent backend | Self-organising agent team (Gitea, Mattermost, shared board) |
| Compute | Azure Linux VM (Ubuntu 24.04, Docker) | Hosts the Agensh stack |
| IaC | Bicep with Azure Verified Modules (AVM) | All Azure resources |
| Glue | Python (uv) | Gateway config, experiment driver, scoring and report |
| Observability | Log Analytics + Application Insights | Gateway telemetry, VM logs |

## 3. Where the agents run

Agensh needs Linux + Docker Engine + Compose v2 + systemd/cgroup v2 + passwordless sudo, and runs
the team as Docker Compose services on internal networks. That rules out the options below:

| Option | Verdict |
|---|---|
| **Azure VM (Linux)** | ✅ Chosen. The only host Agensh supports as-is |
| Azure Container Apps / ACI | ❌ No Docker-in-Docker, no Compose, no cgroup slice |
| AKS | ❌ Would mean porting Agensh's Compose stack to Kubernetes |
| Owner's Mac | ❌ No systemd/cgroup v2; Docker Desktop has 7 GB |

VM design:

- `Standard_D16as_v7` (16 vCPU, 64 GB) in **Canada Central** (East US 2 had no D16 capacity for
  this subscription on 2026-12-20). ~$0.77/h; deallocated when idle.
- Public IP with **SSH open to the owner's IP only**, Entra ID login (`az ssh vm`). The UIs are
  reached through SSH port forwards (`tools/tunnel.py`).
  Admin access through **Azure Bastion Developer** (free, SSH from the portal, no tunnels).
  Gitea / Mattermost activity is captured through their APIs and the terminal instead of the UIs.
- Entra ID login on the VM (`AADSSHLoginForLinux`), no passwords.
- User-assigned managed identity reads the two gateway keys from **Key Vault**; the keys never
  sit in the repo or the cloud-init.
- cloud-init installs Docker, uv, Python 3.12, clones Agensh at a pinned commit.

## 4. Architecture

```
 Owner ──Bastion (SSH / tunnel)──┐
                                 ▼
 ┌─────────── VNet 10.40.0.0/16 ─────────────────────────────────┐
 │ snet-agents: VM (Ubuntu, Docker, Agensh)                       │
 │   run "solo": 1 Codex worker ─┐                                 │
 │   run "team": 4 Codex workers ┤ egress-proxy (per run)          │
 │   Gitea · Mattermost · board  │  holds that run's gateway key   │
 │ AzureBastionSubnet            │                                 │
 └───────────────────────────────┼── NAT gateway ──────────────────┘
                                 ▼  /v1/responses, Bearer <run key>
               Azure AI Gateway (East US 2)
               alias chat → Foundry East US 2 (p0) → Sweden Central (p1)
               cost limit + token limit per key · App Insights exporter
                                 ▼
               Foundry accounts (keyless, managed identity only)
```

## 5. Infrastructure (Bicep + AVM)

| Resource | AVM module |
|---|---|
| VNet + subnets | `avm/res/network/virtual-network` 0.11 |
| NSG | `avm/res/network/network-security-group` 0.5 |
| NAT gateway | `avm/res/network/nat-gateway` 2.1 |
| Bastion | `avm/res/network/bastion-host` 0.8 |
| VM | `avm/res/compute/virtual-machine` 0.23 |
| Managed identity | `avm/res/managed-identity/user-assigned-identity` 0.6 |
| Key Vault | `avm/res/key-vault/vault` 0.15 |
| Foundry accounts + deployments | `avm/res/cognitive-services/account` 0.19 |
| Log Analytics / App Insights | `avm/res/operational-insights/workspace` 0.16, `avm/res/insights/component` 0.8 |
| **AI Gateway** | **No AVM module yet**, and Bicep 0.48 has no types for `Microsoft.ApiManagement/aigateways` (BCP081). Gateway resource: plain Bicep resource if `what-if` accepts it, else Python. Aliases, policies and keys: Python |

Layout: `infra/main.bicep` (subscription scope → one RG), `infra/modules/*.bicep`,
`infra/main.bicepparam`. Deploy with `what-if` first, every time.

## 6. Python

| Script | Does |
|---|---|
| `tools/gateway.py` | Aliases, keys (`solo`, `team`), token/cost limits, exporter, via the `az aigateway` CLI (or ARM REST) |
| `tools/experiment.py` | On the VM: generate Agensh profiles for both runs, preflight, launch, stop at the time limit |
| `tools/collect.py` | Pull Agensh's per-agent usage ledger, gateway cost headers and KQL results |
| `tools/report.py` | Score both runs and write `docs/results.md` + charts for the blog |

## 7. The experiment

| | Solo | Team |
|---|---|---|
| Agents | 1 Codex worker | 4 Codex workers |
| Model | gpt-5.4-mini via alias `chat` | same |
| Time | 45 min | 45 min (same wall clock, 4× agent-hours) |
| Gateway key | `solo`, cost limit $10/month | `team`, cost limit $10/month |
| Task | One small ProgramBench task (candidates to size: `stathissideris__ditaa`, `nukesor__pueue`, `alecthomas__chroma`) | same |
| Score | ProgramBench test-pass rate | same |

Reported: pass rate, tokens and cost (Agensh meter vs gateway), cost per test passed, 429/403
counts, which region served what, what the agents did (Gitea PRs, Mattermost messages).

Second view, optional if budget allows: give the solo run 4× the time (same agent-hours), like
Agensh 1.5's cost/time comparison.

## 8. Phases

| # | Phase | Output |
|---|---|---|
| 0 | Plan sign-off (this doc) | Decisions below |
| 1 | Restructure the repo; AVM Bicep for network, VM, Key Vault, identity, Foundry, observability | `what-if` clean |
| 2 | Deploy; gateway config via Python; keys to Key Vault | Smoke call from the VM through the gateway |
| 3 | Agensh on the VM: images, task, preflight against the gateway | Preflight ✅ |
| 4 | Run solo + team | Evidence |
| 5 | Report, blog (one combined post), video script, README | PR #78 updated |
| 6 | Owner approval → teardown | `scripts/teardown` |

Budget: VM + Bastion + NAT ≈ $1.2/h while running (deallocate the VM between phases); tokens
capped by the gateway at $20. Everything is in the Visual Studio subscription.

## 9. Decisions (2026-12-19)

| Decision | Choice |
|---|---|
| Model | `gpt-5.4-mini` |
| Bastion | Developer SKU |
| Old demo (`rg-aigw-demo`) | Decommissioned 2026-12-19; rebuilt inside the AVM template |
| Agent backend | Codex and GitHub Copilot CLI, all on gpt-5.4-mini. Claude dropped: Claude in Foundry isn't available on credit-only subscriptions, and Claude Code can't talk to GPT models (the gateway doesn't translate Messages ↔ OpenAI) |

### Run lineup

| Run | Backend | Agents | Model | Gateway key / cap |
|---|---|---|---|---|
| solo | Codex | 1 | gpt-5.4-mini via `chat` | `solo`, $10/month |
| team-codex | Codex | 4 | same | `team-codex`, $10/month |
| team-copilot | Copilot CLI | 4 | same | `team-copilot`, $10/month |

One Agensh run = one backend (baked into the worker image) and one upstream; backends are mixed by
running several stacks side by side.

## 10. Recording (driven from the owner's Mac)

The assistant drives the demo from the Mac and records the Mac's screen. Nothing records on the VM.

| Need | How |
|---|---|
| Reach Gitea / Mattermost / dashboard from the Mac | **Tailscale** on the VM (owner's existing tailnet): private, no public IP, no Bastion tunnel. Auth key: ephemeral, pre-approved, tagged `tag:agensh`, stored in Key Vault, read by cloud-init. Fallback: Bastion Standard tunnel |
| Agensh UIs listen on the VM's 127.0.0.1 | `tailscale serve` publishes them to the tailnet only (Gitea, Mattermost, dashboard) |
| Browser | Owner's Chrome, one dedicated window at 1920×1080, driven by the assistant's browser tools |
| Screen capture | `ffmpeg -f avfoundation` on the Mac (tested), one clip per scene |
| Terminal | VM shell over `tailscale ssh` (or Bastion), recorded with asciinema |
| Read-only accounts | `observer` user in Gitea and Mattermost |
| Dashboard | Small FastAPI page on the VM: agents, tokens per agent (proxy `/usage`), gateway codes and cost |
| Gateway side | Azure portal + Log Analytics in the same Chrome window |
| Editing | `tools/edit.py` (Python + ffmpeg): time-lapse, captions from `timeline.json`, title cards |
| Before recording | Do Not Disturb on, other windows hidden |
