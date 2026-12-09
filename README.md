# Statecraft

Track publicly disclosed trades by US political officeholders, investigate potentially suspicious trading patterns, and research strategies for copying disclosed trades.

## Initial scope

- Start with members of the US House and Senate, with room to expand to other public officials.
- Collect public financial transaction disclosures and retain links to the original sources.
- Normalize officeholders, asset names, tickers, transaction types, reported value ranges, and ownership categories.
- Record transaction dates, publication dates, and ingestion timestamps separately.
- Provide searchable trade histories, watchlists, and alerts for newly published disclosures.
- Surface patterns for further investigation, such as trading around relevant events or repeated sector exposure. A flagged pattern is not proof of insider trading.
- Evaluate copy-trade strategies using information available at the time of publication, accounting for disclosure delays, uncertain trade sizes, fees, and slippage.

## Data and research principles

- Keep original disclosures and provenance so every record can be checked.
- Preserve reported ranges and missing data rather than inventing exact quantities or prices.
- Distinguish trades attributed to the officeholder, a spouse, or a dependent when the source provides that information.
- Track corrections and duplicate filings without silently changing the historical record.
- Start with research and paper trading before considering brokerage execution.

## Repository layout

```text
apps/
  api/                  FastAPI application, Python models, and API tests
    src/statecraft_api/
    tests/
  web/                  React, TypeScript, and Vite frontend
    src/api/             Generated OpenAPI contract and TypeScript types
```

The API owns the data model and publishes an OpenAPI contract. The web app generates types from that contract and uses strict TypeScript settings, including checked index access and exact optional properties. Keep business logic and source normalization in the API; keep presentation and user interactions in the web app. Add API routers by feature as the project grows.

The backend includes `returns` for typed `Result` values in operations with expected failures. Add other effect types only when a concrete need appears.

## Local development

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), and Node.js 20+.

In one terminal:

```sh
cd apps/api
uv sync --extra dev
uv run fastapi dev src/statecraft_api/main.py
```

In another terminal:

```sh
cd apps/web
npm install
npm run dev
```

Vite serves the web app at `http://localhost:5173` and proxies `/api` requests to FastAPI on port 8000. FastAPI serves API documentation at `http://127.0.0.1:8000/docs`.

After changing API routes or response models, regenerate the frontend contract:

```sh
cd apps/api
uv run python scripts/export_openapi.py
cd ../web
npm run types:generate
npm run typecheck
```

Check the backend with `uv run pytest`, `uv run ruff check .`, and `uv run ty check .` from `apps/api`. Check the frontend with `npm run build` and `npm run types:check` from `apps/web`.

## Status

The API health route and frontend shell are implemented. Disclosure ingestion, trade history, alerts, and strategy evaluation are still to be built.
