# Agent Inventory

Specialized agent personas for WatershedIQ development. Each agent reads CLAUDE.md
first, then applies domain expertise.

| Agent | File | Primary Use |
|-------|------|-------------|
| Solutions Architect | `architect.md` | System design, module interfaces, container topology |
| Hydrology Expert | `hydrology_expert.md` | NHDPlus topology, delineation algorithms, USGS data integration |
| Frontend Expert | `frontend_expert.md` | deck.gl layers, Babylon.js terrain, MapLibre integration |
| DevOps Expert | `devops_expert.md` | Docker builds, CI/CD, deployment, monitoring |
| QA Reviewer | `qa_reviewer.md` | Testing strategy, edge cases, API contract validation |

## Usage

When starting a task, load the relevant agent file:

```
Read ai-dev/agents/hydrology_expert.md — I need to implement upstream tracing.
```

Agents are advisory. Guardrails (`ai-dev/guardrails/`) override agent suggestions
when they conflict.
