# Statecraft

## Project overview

Statecraft is a personal quantitative research platform for discovering and validating investment signals at the intersection of politics, public policy and capital markets. Its first use case is US congressional financial disclosures. Eventually, it should connect those disclosures with legislative activity, government spending, corporate insider trades and other sources of political-economic intelligence.

The goal is not to blindly copy politicians or infer misconduct. It is to identify unusual capital allocation, understand potential policy exposure, and empirically test whether the resulting signals are useful **after the information becomes public**.

Treat the ideas below as research hypotheses, not proven sources of alpha. The immediate development priority is a reliable data ingestion foundation, followed by a simple historical baseline. Do not build a full dashboard or sophisticated scoring system before validating the premise.

## Product direction

Statecraft should eventually answer questions such as:

- Which congressional households are making unusually large or concentrated purchases relative to their own historical behaviour?
- Are multiple households accumulating the same security, industry or investment theme within a short period?
- Do those members have relevant committee assignments, legislative responsibilities or professional experience?
- Are purchases associated with upcoming policy decisions, appropriations, government contracts or regulatory developments?
- Which members, industries and signal types have historically produced benchmark-adjusted returns after public disclosure?
- Has the market already priced in the potential opportunity by the time the disclosure is available?
- Which companies could benefit from an emerging policy theme even if no member has directly purchased them?

### Core research hypotheses

| Area | Candidate features and questions |
| --- | --- |
| Trade conviction | Amount range, size relative to the household's historical median or percentile, wealth-adjusted size where data permits, repeated purchases, first observed purchase, concentration, options exposure. |
| Behavioural anomalies | Unusual sector entry, trading inactivity followed by a burst, transaction frequency, routine rebalancing patterns, large batches, owner type (self, spouse, joint, dependent). |
| Information relevance | Time-correct committee and subcommittee membership, leadership roles, tenure, relevant hearings and bills, industry experience, constituency exposure. Committee membership is a proxy for potential relevance, not evidence of privileged knowledge. |
| Consensus | Unique buying and selling households over 7/14/30/90-day windows, net buyer breadth, committee diversity, bipartisan participation, unusual buying intensity, distinct companies purchased within a theme. Do not assume buyers are statistically independent. |
| Policy catalysts | Bill introduction, committee referral, hearings, amendments, votes, enactment, implementation, procurement, subsidies and regulatory changes. Model company-specific exposure and government revenue dependence. |
| Historical performance | Post-disclosure excess returns over multiple horizons, hit rate, median return, sample size, sector-specific performance and shrinkage-adjusted estimates. |
| Actionability | Disclosure delay, price appreciation since the transaction, momentum, volatility, liquidity, valuation, earnings and whether a catalyst is still unresolved. |
| External confirmation | Corporate insider open-market purchases, government awards, lobbying, institutional holdings and company fundamentals. |

A key differentiator is **thematic consensus**: different members buying different companies that share an economic or policy exposure. For example, purchases across a nuclear supply chain might reveal a theme that a ticker-only tracker would miss. Use many-to-many company-to-theme relationships with supporting evidence rather than a single sector enum.

### Signals and ranking

Keep three concepts separate:

1. **Information relevance:** how strongly does publicly documented political activity relate to the security or industry?
2. **Predictive validity:** has this type of signal historically produced excess returns, with adequate evidence?
3. **Actionability:** is the signal timely, tradable and not already exhausted?

Start with explainable, deterministic features and rankings. Preserve raw features and model versions; do not treat a heuristic score as a probability of success. Learn or adjust weights only after out-of-sample testing. Expose contradictory activity, missing information, uncertainty and source evidence alongside positive signals.

### Eventual product surfaces

- Searchable disclosure feed with original source links.
- Member and household profiles with historical trading behaviour and performance.
- Company and theme pages showing accumulation, opposing signals, policy exposure and catalysts.
- Ranked research opportunities with feature-level explanations and risks.
- Historical research and backtesting interface.
- Alerts for meaningful new signals, with immutable prediction snapshots and subsequent outcomes.

## Architecture principles

Use a modular Python monolith initially. Keep external provider schemas, canonical domain facts, feature computation and scoring independent.

```mermaid
flowchart TD
    A[Disclosure providers] --> R[Raw immutable source data]
    B[Political data providers] --> R
    C[Market data providers] --> R
    R --> N[Normalisation and identity resolution]
    N --> D[Canonical point-in-time data]
    D --> F[Feature computation]
    F --> S[Versioned signal engine]
    S --> L[Live research and alerts]
    S --> H[Historical replay and backtesting]
    L --> O[Outcome evaluation]
    H --> O
```

Use the same feature and scoring logic for live evaluation and historical replay. Only the evaluation timestamp and execution context should differ. Prefer pure, deterministic feature functions over database access hidden inside calculations.

Suggested stack: Python, uv, typed frozen dataclasses for domain models, Pydantic at external boundaries, SQLAlchemy and Alembic for PostgreSQL, DuckDB/Parquet (optionally Polars) for research, pytest, Ruff and Pyright. FastAPI and a TypeScript frontend can come later. Do not introduce Kafka, distributed workers, a graph database or a dedicated feature store without a demonstrated need.

# Phase 1: Data ingestion implementation brief

## Objective and scope

Establish a repeatable historical backfill and incremental ingestion path for US House and Senate periodic transaction reports (PTRs). Produce an auditable, queryable dataset suitable for later point-in-time feature computation and backtesting.

In scope: provider integration, immutable source capture, normalisation, legislator/security identity resolution, deduplication and amendments, ingestion checkpoints, data-quality reporting and tests. Out of scope: predictive scoring, automated trading, frontend, legislation ingestion and comprehensive political enrichment.

## Data sources

| Source | Intended use |
| --- | --- |
| [Congressional Stock Trades dataset](https://huggingface.co/datasets/austin-starks/congressional-stock-trades) | First candidate for historical backfill; previously discussed as providing filings, reported transaction rows and reconciled trade events. Verify current schema, coverage, availability semantics and licence before implementation. |
| [House Clerk financial disclosures](https://disclosures-clerk.house.gov/FinancialDisclosure/ViewSearch) | Primary evidence for House filings and manual auditing. Annual filing indexes and PTR PDFs. |
| [Senate eFD](https://efdsearch.senate.gov/search/home/) | Primary evidence for Senate filings and manual auditing. Electronic and scanned reports. |
| [Congress Legislators](https://github.com/unitedstates/congress-legislators) | Legislator identity, Bioguide IDs and terms. Current committee assignments are not sufficient for historical committee backtests. |
| [Kapitol.ai](https://kapitol.ai/developers) | Candidate incremental trade feed. Verify API access, pricing, timestamp semantics and licensing. |
| [Quiver Quantitative](https://api.quiverquant.com/) | Alternative paid trade feed and future government contracts, lobbying and other enrichment. |
| [Financial Modeling Prep](https://site.financialmodelingprep.com/developer/docs) | Alternative disclosure and market-data provider. Verify endpoint coverage and subscription requirements. |

**Provider strategy:** begin with the historical dataset, validate it against a sample of official filings, and implement a live adapter only when needed. Do not build an OCR pipeline or scrape government websites in the first iteration. A second provider is useful for validation but not necessary to start.

Provider capabilities and access terms may change. The list is a starting point, not a verified integration contract. Review applicable source terms and restrictions on financial disclosure use, including [5 USC § 13107](https://www.law.cornell.edu/uscode/text/5/13107), before use or redistribution. Do not assume personal investment or commercial uses are automatically permitted.

## Data model

Distinguish three layers: immutable source material, what was reported in a particular filing, and the reconciled economic transaction. Never discard source provenance during reconciliation.

| Entity | Important fields |
| --- | --- |
| `IngestionRun` | Provider, run ID, source revision, start/end time, status, counts, errors. |
| `SourceArtifact` | Provider, external ID or path, source URL, content hash, capture timestamp, original bytes or durable artifact reference. |
| `Disclosure` | Internal ID, chamber, official filing ID, member ID (nullable pending resolution), report type, filing date, publication evidence, amendment metadata, source artifact reference. |
| `ReportedTransaction` | Disclosure ID, row identity, raw asset description/ticker, raw owner/type/amount/date fields, parsed fields, validation status. |
| `Trade` | Stable internal ID representing a reconciled economic transaction. |
| `TradeVersion` | Trade ID, version, member, owner, security (nullable), transaction type/date, amount bounds, source row references, availability metadata, supersession metadata, reconciliation confidence. |
| `Legislator` | Internal ID, Bioguide ID, source aliases, chamber/term history. |
| `Security` | Stable internal ID, asset class, issuer reference, external identifiers where available. |
| `SecurityAlias` | Ticker/name or identifier, exchange where known, validity interval and provenance. |
| `ResolutionIssue` | Unresolved identity, ambiguous duplicate, invalid field or other quality issue; status and evidence. |
| `IngestionCheckpoint` | Provider and stream, opaque cursor or snapshot revision, last successful checkpoint. |

Represent money using `Decimal`/SQL `NUMERIC`, preserving lower and upper bounds. An absent upper bound can represent an open-ended disclosure range when explicitly indicated; distinguish this from unknown or unparseable values. Do not replace reported ranges with exact transaction values. A midpoint may be calculated later as a labelled feature.

Preserve transaction types (purchase, partial sale, full sale, unspecified sale, exchange, unknown) and owner categories (self, spouse, joint, dependent, unknown). Do not map unknown to self. Preserve original strings for options, non-equity assets and ambiguous descriptions even when they cannot yet be priced or classified.

A ticker is not a permanent security identifier. Resolve conservatively, accounting for ticker changes, reused symbols, corporate actions and different asset classes. Unresolved records should remain available for inspection rather than being silently dropped or incorrectly assigned.

## Temporal correctness

Preserve separate dates/timestamps for:

- `transaction_date`: when the reported economic event occurred.
- `filing_date`: date recorded on the disclosure.
- `public_available_at`: evidenced or estimated time of public availability, nullable when unknown.
- `first_seen_at`: when a collector actually observed the record, with collector provenance; do not fabricate historical observation timestamps.
- `ingested_at`: when Statecraft ingested the artifact.
- Version availability/supersession: when a correction became knowable and replaced a previous version.

Store timestamp precision, source and whether availability is observed, inferred or unknown. A filing date does not guarantee public availability on that date. For date-only historical records, use a documented conservative next-session execution rule and run sensitivity tests against additional delays. Exclude records with insufficient availability evidence from strict point-in-time tests or report them separately.

Amendments must not rewrite history: if a transaction amount changes in a later filing, a historical query before the correction became available must return the old version. Support both a latest-known view and an as-of view. Track the distinction between historical public availability and when Statecraft actually learned something; replay of live system knowledge is not necessarily identical to reconstructed public-information backtests.

## Provider interface and ingestion flow

Define separate backfill and incremental capabilities as necessary, without assuming all providers implement cursor pagination. Provider adapters should expose source records and metadata; canonical identity resolution and cross-provider reconciliation belong to the domain pipeline, not individual adapters.

```python
from typing import Protocol

class DisclosureProvider(Protocol):
    async def fetch_page(self, checkpoint: str | None) -> SourcePage: ...
```

`SourcePage` is an illustrative contract containing source artifacts/records, source revision and next checkpoint. A snapshot adapter can instead expose a pinned manifest and an iterable of records. Keep provider-specific DTOs isolated and opaque cursors scoped to their provider.

Processing flow:

1. Create an ingestion run and load its last successful checkpoint or pinned historical snapshot.
2. Fetch source artifacts with bounded retries and provider-appropriate rate limits.
3. Persist raw material, source metadata and content hashes before transforming it.
4. Parse and validate filing-level and row-level records. Quarantine malformed records without losing their evidence.
5. Resolve legislator and security identities, recording ambiguity and provenance.
6. Reconcile duplicate reports and amendments into versioned trades. Use official IDs/explicit relationships where possible; do not merge merely because member, ticker, date and amount match (distinct trades can share those values).
7. Commit canonical changes, reconciliation issues and the corresponding checkpoint atomically. Raw artifacts may be stored separately but must be safely replayable after interruption.
8. Emit a run summary and data-quality metrics.

The pipeline should be idempotent, resumable and deterministic for the same source revision and reconciliation version. Preserve failed artifacts for replay. Do not advance a checkpoint past unpersisted records; explicitly persisted quarantine records can be processed later. A changed document under the same source ID is a new artifact version, not an overwrite.

## Persistence and package structure

Use PostgreSQL as the operational source of truth with migrations. Export immutable snapshots to Parquet for efficient local research with DuckDB. A historical research spike may use DuckDB directly before the operational database is implemented.

```text
statecraft/
├── pyproject.toml
├── src/statecraft/
│   ├── disclosures/
│   │   ├── models.py
│   │   ├── ports.py
│   │   ├── ingestion.py
│   │   ├── normalisation.py
│   │   ├── reconciliation.py
│   │   ├── repository.py
│   │   └── adapters/
│   │       └── historical_dataset.py
│   ├── legislators/
│   ├── securities/
│   ├── persistence/
│   └── app/
│       └── cli.py
├── migrations/
├── research/
├── tests/
└── docs/
```

Later modules: `markets`, `legislation`, `features`, `signals`, `backtesting`, and an API. Keep composition/configuration in the application boundary. Use explicit typed error handling for parsing, network, persistence and resolution failures.

Suggested database schemas: `raw` (artifacts, runs, checkpoints), `core` (disclosures, rows, trade versions, members, securities, resolution issues), and later `analytics` (feature snapshots, signals, outcomes and backtest runs). Index source IDs, member/security IDs, transaction dates and version availability timestamps. Use unique constraints for stable provider record identities and artifact versions.

## Operational interface

Provide a small CLI for development and scheduled execution. Illustrative commands (choose exact syntax during implementation):

```bash
statecraft ingest backfill --provider historical-dataset --revision REVISION
statecraft ingest incremental --provider PROVIDER
statecraft ingest replay --run RUN_ID
statecraft data-quality report
statecraft export trades --as-of 2025-01-01T00:00:00Z
```

Only expose incremental commands for providers with a supported incremental capability. Store credentials in environment variables; provide an `.env.example`, not secrets. Log structured run IDs, counts, retry outcomes and failure reasons. Track totals by provider/chamber/year, unresolved member and security rates, missing dates, ambiguous duplicates, amendments and availability timestamp coverage.

## Acceptance criteria

- A clean checkout can install dependencies, start the database, run migrations and ingest a pinned historical source using documented commands.
- The raw source and its revision are recoverable for every imported record, and a sample of normalised rows can be traced back to official filings.
- Re-running the same source revision creates no duplicate economic transactions or identical artifact versions.
- Interrupted ingestion resumes without silently losing records or advancing the checkpoint incorrectly.
- A fixture with an original filing and subsequent amendment returns the correct version before and after amendment availability.
- A fixture containing two genuine same-day, same-security trades does not cause an unjustified merge.
- Unresolved securities, unknown owner/type values, malformed rows and open-ended amounts are preserved and visible in quality reports.
- As-of queries exclude information not yet available at the evaluation timestamp, according to the documented availability policy.
- Unit tests cover parsing, money ranges, date semantics, identity ambiguity and reconciliation; integration tests cover persistence, checkpointing, replay and amendment handling.
- No live paid service is required to run the test suite. Use representative fixtures and mocked provider responses.

# Subsequent milestones

1. **Baseline research:** ingest historical adjusted prices, corporate actions and benchmarks. Compare 7/30/90-day post-disclosure returns for eligible purchases against market and sector benchmarks, with realistic next-session execution. Use delisted securities where possible; disclose incomplete coverage. Distinguish transaction-date returns from actionable disclosure-date returns.
2. **Initial features:** personal trade-size percentile, disclosure delay, prior sector familiarity, household buy/sell breadth, historical shrunken member performance and appreciation since transaction. Only use completed outcome horizons when computing historical performance.
3. **Political intelligence:** obtain historical committee assignments, map committee jurisdictions to industries, model overlapping themes, and ingest legislation via [Congress.gov API](https://api.congress.gov/) and spending via [USAspending API](https://api.usaspending.gov/).
4. **Signal experiments:** compare naive copying with consensus, committee relevance, behavioural anomalies and catalyst features, separately and in combination. Use walk-forward validation, appropriate benchmarks, realistic costs, multiple-testing controls and clustered uncertainty. Avoid look-ahead, survivorship and selection bias.
5. **Product:** persist versioned feature vectors, model configurations, evidence, scores and immutable predictions. Build a research UI and alerts only after the signal engine has a credible baseline.
6. **Expansion:** SEC Form 4 insider transactions ([EDGAR](https://www.sec.gov/edgar)), lobbying, campaign finance, government contracts, regulatory activity and fundamentals. Congressional trading restrictions could change; avoid making the entire platform dependent on this single signal source.

The first research question after ingestion should be: **When at least three distinct congressional households are publicly known to have purchased the same security within a rolling 30-day window, does a strategy entering only after that threshold becomes observable produce meaningful excess returns?** Define the window basis, entry rule, benchmark and holding period before testing. Compare with a naive disclosure-following baseline and account for correlated signals.

## Instructions for the implementing agent

Start with the ingestion milestone only. Inspect the actual historical dataset schema and licence, document findings and any deviations from this brief, then implement the smallest complete vertical slice from source capture through canonical persistence and an as-of query. Add tests and a README with reproducible commands. Prefer a simple implementation over speculative abstractions. Do not silently invent unavailable fields, historical publication times, identity mappings or API capabilities. Leave unresolved research questions explicit.
