# APIM AI gateway vs Azure AI Gateway (as of 2026-12-18)

| Capability | AI gateway in APIM | Azure AI Gateway (standalone) |
|---|---|---|
| What it is | Policies on the APIM gateway, "not a separate offering" | Own resource `Microsoft.ApiManagement/aigateways`, portal, CLI |
| Token limits | `llm-token-limit` (TPM + hourly…yearly quota, any key) | Token, request and cost limits per model / alias |
| Metrics / logs | `llm-emit-token-metric`, `ApiManagementGatewayLlmLog` | OpenTelemetry to App Insights, Datadog, Splunk, Grafana, any OTLP |
| Semantic cache | Yes (Azure Managed Redis + embeddings) | Not documented |
| Load balancing | Backend pools (≤30), circuit breaker | Alias pools by priority/weight, Model Router (preview) |
| Content safety | `llm-content-safety` | Conflicting docs, verify |
| Auth | Managed identity, credential manager, subscription keys | Entra roles (Models User / Tools User), gateway runtime keys, OBO for tools |
| Providers | OpenAI, Anthropic (v2), Vertex, Bedrock, **with format translation** | Foundry, Azure OpenAI, OpenAI, Anthropic, Bedrock, Vertex, OpenAI-compatible, **no translation** |
| MCP / A2A | REST → MCP, MCP pass-through, A2A | Federated MCP servers; A2A not yet |
| Price | Tier price (Basic v2 $150, Standard v2 $700, Premium v2 $2,801 /month) | Free until 2027-01-01, then $500/gateway/month incl. 10M requests |

**Rule of thumb:** AI Gateway for governing model and tool access; APIM for your business APIs
and for anything AI Gateway doesn't do yet (semantic cache, A2A, Assistants/audio/images routes).
Running both is supported. Existing APIM AI workloads don't have to move; the APIM `AIGateway`
SKU does (deadline 2027-01-15).
