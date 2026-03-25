# Contributing to WatershedIQ

Thank you for your interest in contributing!

## Getting Started

1. Fork the repository
2. Create a feature branch: `git checkout -b feat/your-feature`
3. Make your changes following the conventions in [CLAUDE.md](CLAUDE.md)
4. Commit using [Conventional Commits](https://www.conventionalcommits.org/):
   `feat(module): description`
5. Push and open a pull request against `main`

## Development Setup

```bash
# Start data services
docker compose up postgis redis -d

# API development
cd api
uv sync --all-extras
uv run uvicorn watershediq.main:app --reload

# Frontend development
cd webapp
npm install
npm run dev

# Run tests
cd api && uv run pytest
cd webapp && npm run typecheck
```

## Code Standards

- Follow the conventions in [CLAUDE.md](CLAUDE.md) and `ai-dev/guardrails/`
- All code must include error handling, logging, and type annotations
- Python: ruff for formatting/linting, mypy for type checking
- TypeScript: strict mode, no `any` types
- Run existing tests before submitting a PR

## PR Guidelines

- Reference the relevant spec requirement in your PR description (e.g., "Implements F2.1")
- One feature per PR — keep changes focused
- Include tests for new functionality
- Update CHANGELOG.md under `[Unreleased]`

## Reporting Bugs

Open a GitHub Issue with:
- A clear title
- Steps to reproduce
- Expected vs. actual behavior
- Environment details (OS, browser, Docker version)

## Security Vulnerabilities

Do not open public issues for security vulnerabilities. See [SECURITY.md](SECURITY.md).

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By participating,
you agree to uphold its standards.
