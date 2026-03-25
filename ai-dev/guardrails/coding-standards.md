# Coding Standards Guardrails

These rules apply to ALL code generated for this project, regardless of which agent
is active. Guardrails override agent suggestions when they conflict.

## Python (api/, worker/, ai-engine/)

- All modules must use `structlog` for logging — no bare `print()` statements
- All database queries must use SQLAlchemy ORM or parameterized SQL — no string concatenation
- All file paths must use `pathlib.Path`
- All async database sessions must use `async with` context managers
- All HTTP calls to external APIs must use `httpx.AsyncClient` with explicit timeouts
- All Pydantic models must use v2 syntax (`model_config` not `class Config`)
- All FastAPI route handlers must be `async def`
- All Celery tasks must use `@shared_task(bind=True)` with retry configuration
- Target: Python 3.12+
- Formatter/linter: ruff (config in pyproject.toml)
- Type checker: mypy strict mode

## TypeScript (webapp/)

- Strict mode enabled — no `any` types, use `unknown` and narrow
- All API calls go through `src/lib/api.ts` — no raw `fetch()` in components
- All deck.gl layers are standalone files in `src/layers/`
- All React components use functional style with hooks — no class components
- MapLibre and Babylon.js must never share a canvas — separate DOM elements
- No inline styles except for dynamically computed values

## Docker

- Multi-stage builds for all containers (builder → runtime)
- Non-root user in all production images
- No secrets in Dockerfiles or docker-compose.yml — use environment variables
- `.dockerignore` in each service directory
- All containers must define a health check

## Git

- Conventional Commits: `feat(hydro):`, `fix(data):`, `docs:`, `chore(docker):`
- No force pushes to `main`
- No merge commits — rebase workflow
- Branch naming: `feat/`, `fix/`, `docs/`, `chore/`

## Dependencies

- Python: uv only — no pip, no poetry, no conda
- Node: npm only — no yarn, no pnpm
- Pin major versions in pyproject.toml and package.json
- No vendored dependencies — everything via package managers
