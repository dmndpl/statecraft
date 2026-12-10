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

The API owns the data model and publishes an OpenAPI contract. The web app generates types from that contract and uses strict TypeScript settings, including checked index access and exact optional properties. Keep business logic and source normalization in the API; keep presentation and user interactions in the web app. Each API subdomain owns and exports its router: `disclosures/` and `system/` contain their own endpoints. `main.py` creates the app and includes those routers.

The backend includes `returns` for typed `Result` values in operations with expected failures. Add other effect types only when a concrete need appears.

FastAPI creates one SQLAlchemy engine for the app lifespan and disposes it on shutdown. The engine pools SQLite connections; the disclosure route receives it through a dependency and the importer checks out a connection only for database work. The importer commits a complete refresh or rolls it back. The CLI creates and disposes its own engine for the same repository code.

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

The API health route, frontend shell, and a local congressional disclosure snapshot importer are implemented. Alerts and strategy evaluation are still to be built.

## Local disclosure research data

The API can import the [Austin Starks Congressional Stock Trades dataset](https://huggingface.co/datasets/austin-starks/congressional-stock-trades) for local research. Its [data-use notice](https://huggingface.co/datasets/austin-starks/congressional-stock-trades/blob/main/LICENSE_DATA.md) describes restrictions on uses of congressional financial disclosures. The software package's MIT license does not apply to the disclosure data.

From `apps/api`:

```sh
uv sync --extra dev
uv run python -m statecraft_api.disclosures.cli import
uv run python -m statecraft_api.disclosures.cli as-of 2024-02-15T00:00:00+00:00 --limit 10
```

`import` resolves the current Hugging Face commit, then uses that pinned revision for `snapshot.json` and all three Parquet tables. Pass `--revision COMMIT_HASH` to replay a specific 40-character commit, or `--force` to rebuild an already active revision from cached files. Verified Parquet files are cached under `apps/api/data/disclosure-sources/`; the active research database is `apps/api/data/disclosures.sqlite`. Both paths are ignored by Git. Pass `--database` and `--cache-dir` before the command to change them.

The importer checks each file's size and SHA-256 against the manifest and validates table row counts. A refresh replaces the active rows in one SQLite transaction; a failed import leaves the previous revision active. Repeating the same revision does not duplicate records. The database retains the imported manifest, each provider row, the source Parquet file and row index, and a lean event-version projection. The cache retains the verified Parquet bytes. It does not download official filing PDFs; event rows retain the official filing URL and the provider's additional evidence fields in their source payload.

With the API running locally, refresh the current dataset revision through HTTP:

```sh
curl -X POST http://127.0.0.1:8000/api/disclosure-snapshots \
  -H 'Content-Type: application/json' \
  -d '{"revision":"latest","force":false}'
```

The required JSON body accepts `revision` as `"latest"` or a pinned 40-character commit and `force` as a boolean. The request waits for the import and returns the resolved `revision` and a `status` of `imported` or `unchanged`. Imported results include per-table `counts`. It uses the same database and cache paths as the CLI. Invalid request bodies return `422`, source lookup or validation failures return `502`, and local import failures return `500`. HTTP models live in `disclosures/api_models.py`; provider parsing schemas live in `disclosures/provider_schemas.py` and do not cross the API boundary. This is a local administrative endpoint; add access control before exposing it publicly.

The `as-of` command queries reconciled event versions using the provider's `availableAt` and `supersededAt` timestamps. It represents reconstructed public availability, not what a live Statecraft collector observed historically. A later analysis must account for execution after the information became public and for uncertainty in the provider's availability estimates. Values remain reported ranges, and an absent ticker is not inferred from a description.

## Disclosure research view

The web app shows a paginated trade event feed, source filing links, and counts by member, ticker, and disclosed amount range. These read routes use the active local snapshot:

- `GET /api/trade-events` returns the latest known event version at the requested time. It accepts `as_of` (timezone-aware ISO timestamp), exact `member_id`, case-insensitive name substring `member_name`, exact `ticker`, `action`, and `chamber` filters, inclusive `available_from` and `available_to` dates (UTC), plus `limit` (1–100, default 50) and `offset` (default 0). `sort_by` accepts `available_at` (default), `transaction_date`, or `amount_low`; `sort_order` accepts `asc` or `desc` (default). Reported ranges sort by lower bound, then upper bound. Missing values sort last, and ties use event ID and version. The response includes `total` and the effective `as_of`.
- `GET /api/trade-events/summary` applies the same filters and returns totals, distinct member/ticker counts, and the ten most frequent members, tickers, and reported amount ranges. Ranges are reported bounds, not transaction values.
- `GET /api/trade-events/timeseries` applies the same filters and groups event versions by `available_at` year (default) or month (`granularity=month`). It returns total, purchase, and sale counts, summed lower and upper reported amount bounds, and the number of events with both amount bounds per period. Zero-count periods between the first and last match have null amount totals. Events with an incomplete or missing amount range are excluded from the amount sums. The chart shows amount ranges as grey bars on a separate dollar scale from event counts. It shows the latest known version of each event as of the selected cutoff, so a later correction may move an event to its correction's availability period.

Without `as_of`, the API uses the current UTC time. An event is visible when `available_at <= as_of` and `superseded_at` is absent or later than `as_of`. Filters are exact matches; empty results return `200` with zero counts. Invalid query parameters return `422`. These are research views of provider-reconstructed availability, not live observations or estimates of trade performance.

## Member research view

The web app's `/people` route searches members by name or Bioguide ID. Selecting a result opens `/people/{member_id}`, a direct-linkable disclosure profile with event and filing counts, owner categories, top tickers, a disclosure timeline, and source-linked recent filings and events. Member names in the trade feed open the same profile.

- `GET /api/members?q=pelosi&limit=10` searches names and Bioguide IDs case-insensitively among members with active trade events. It returns IDs, display names, chambers, and event counts; the default limit is 10 and maximum is 50.
- `GET /api/members/{member_id}` returns the member's latest-known disclosure profile, including the Bioguide ID, filing count, owner breakdown, event date coverage, and five recent filing links. Unknown IDs return `404`.

This view uses only the imported disclosure dataset. It does not yet include biographical, committee, or legislative data. Household disclosures can include spouse and joint ownership; the profile presents those categories without attributing every trade personally to the member.
