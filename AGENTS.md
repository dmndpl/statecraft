# Working in Statecraft

Statecraft is a research platform for publicly disclosed US political trades. Build reliable, auditable data ingestion first, then a simple historical baseline. Treat patterns as research signals, not proof of misconduct or profitable trades.

## Repository

- `apps/api/` contains the FastAPI backend and Python tests. Keep source normalization, identity resolution, data access, and research logic here as the project grows.
- `apps/web/` contains the React and TypeScript frontend. Keep it focused on presentation and user interaction.
- Start with one root instruction file. Add an `AGENTS.md` inside an app only when that app needs substantial instructions that do not apply elsewhere.

## Data and API contracts

- Preserve original disclosures, source links, raw reported values, corrections, and provenance. Do not invent exact trade sizes, prices, identities, or availability times from incomplete filings.
- Keep transaction, filing, public availability, first observation, and ingestion times distinct. Evaluate copy-trade ideas using information available after publication, with disclosure delay and execution costs accounted for.
- Define API request and response models in Python. After changing routes or models, run `uv run python scripts/export_openapi.py` in `apps/api/`, then `npm run types:generate` in `apps/web/`. Commit both generated files in `apps/web/src/api/`.
- Use the generated `paths` and `components` types through `openapi-fetch`. Keep TypeScript strict; avoid `any` and unchecked type assertions at the API boundary.

## Checks

- In `apps/api/`: `uv run pytest -q` and `uv run ruff check .`.
- In `apps/web/`: `npm run build` and `npm run types:check`.
- Run the relevant checks after changes. Read `README.md` for setup and development commands.
