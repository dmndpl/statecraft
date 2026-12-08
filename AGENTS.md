# Working in Statecraft

Statecraft is a research platform for publicly disclosed US political trades. Treat patterns as research signals, not proof of misconduct or profitable trades.

`statecraft.md` is a high-level product brief only. Use it to understand the goals and research questions, but do not treat its proposed architecture, package layout, providers, database design, models, algorithms, or implementation sequence as requirements. Make those choices from the current codebase, evidence, and the user's latest instructions.

## Repository

- `apps/api/` contains the FastAPI backend and Python tests.
- `apps/web/` contains the React and TypeScript frontend.
- Start with one root instruction file. Add an `AGENTS.md` inside an app only when that app needs substantial instructions that do not apply elsewhere.

## API contracts

- Keep source evidence and uncertainty visible when working with disclosure data. Evaluate copy-trade ideas using information available after publication.
- Define API request and response models in Python. After changing routes or models, run `uv run python scripts/export_openapi.py` in `apps/api/`, then `npm run types:generate` in `apps/web/`. Commit both generated files in `apps/web/src/api/`.
- Use the generated `paths` and `components` types through `openapi-fetch`. Keep TypeScript strict; avoid `any` and unchecked type assertions at the API boundary.

## Checks

- In `apps/api/`: `uv run pytest -q` and `uv run ruff check .`.
- In `apps/web/`: `npm run build` and `npm run types:check`.
- Run the relevant checks after changes. Read `README.md` for setup and development commands.
