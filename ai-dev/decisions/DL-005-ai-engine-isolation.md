# DL-005: AI Engine as Optional Isolated Sidecar

**Date:** 2026-03-25
**Status:** Accepted
**Author:** Chris Lyons

## Context

The AI analyst layer (BYOK LLM with tool-use) adds significant value but introduces
compliance complexity (CIO-126 AI governance) and is not required for core functionality.

## Decision

AI engine runs as an independent FastAPI container. It calls the core API over HTTP and
has no direct database access. It can be disabled in docker-compose without affecting
the core platform.

## Consequences

- Core platform ships and passes review without the AI conversation.
- AI engine evolves on its own release cadence.
- HTTP overhead for AI → core API calls (acceptable for LLM-orchestrated workflows).
- BYOK key management is browser-session-only — no server-side key persistence.
