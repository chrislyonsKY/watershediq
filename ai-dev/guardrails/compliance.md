# Compliance Guardrails

## WCAG 2.1 Level AA (Section 508)

- All UI components must meet WCAG 2.1 Level AA accessibility standards
- Color must never be the sole means of conveying information — flood stage uses
  color AND text labels AND shape/pattern differentiation
- All interactive map elements must have keyboard navigation support
- All images and icons must have alt text or aria-label
- Minimum contrast ratio: 4.5:1 for normal text, 3:1 for large text
- Focus indicators must be visible on all interactive elements
- Screen reader support: aria-live regions for dynamic data updates (gage values, trace results)

## GPL-3.0 License Compliance

- All source files include GPL-3.0 license header (or reference to LICENSE file)
- All dependencies must be GPL-3.0 compatible — no proprietary or GPL-incompatible licenses
- Any code derived from external sources must be attributed with original license
- Dependency license audit: run `pip-licenses` / `license-checker` in CI

## CIO-126 AI Governance (Kentucky)

- The AI engine is an optional sidecar — the core platform must function without it
- AI-generated content must be clearly labeled as AI-assisted in the UI
- No AI component makes autonomous decisions — all actions require user initiation
- BYOK architecture: no state API keys for LLM services — user provides their own
- AI engine has no direct database access — all data flows through the core API
- AI tool-use calls are logged (without API keys) for audit trail

## Data Attribution

- USGS data: include "Data provided by the U.S. Geological Survey" attribution in UI footer
- NHDPlus data: include "NHDPlus data from the USGS National Hydrography Dataset" attribution
- EPA data: include "Water quality data from the EPA Water Quality Portal" attribution
- 3DEP data: include "Elevation data from the USGS 3D Elevation Program" attribution
- KyFromAbove: include "Kentucky elevation data from KyFromAbove" when KY data is used

## Open Source Community Standards

- CODE_OF_CONDUCT.md follows Contributor Covenant 2.1
- SECURITY.md provides responsible disclosure process
- CONTRIBUTING.md documents PR workflow and code standards
- All ADRs (architectural decision records) are committed to version control
