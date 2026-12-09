# Working in Statecraft

Statecraft is a research platform for publicly disclosed US political trades. Treat patterns as research signals, not proof of misconduct or profitable trades.

`statecraft.md` is a high-level product brief only. Use it to understand the goals and research questions, but do not treat its proposed architecture, package layout, providers, database design, models, algorithms, or implementation sequence as requirements. Make those choices from the current codebase, evidence, and the user's latest instructions.

## Repository

- `apps/api/` contains the FastAPI backend and Python tests.
- `apps/web/` contains the React and TypeScript frontend.
- Start with one root instruction file. Add an `AGENTS.md` inside an app only when that app needs substantial instructions that do not apply elsewhere.

## API contracts

- Keep source evidence and uncertainty visible when working with disclosure data. Evaluate copy-trade ideas using information available after publication.
- Design resource-oriented endpoints where practical: use nouns for paths, HTTP methods for actions, query parameters for filtering and pagination, and response codes that match the outcome. Keep paths, payloads, and error responses consistent across resources.
- Use the [OpenAPI Specification](https://spec.openapis.org/oas/latest.html) for the machine-readable contract and [HTTP Semantics (RFC 9110)](https://www.rfc-editor.org/rfc/rfc9110.html) for method and status-code behavior. Consider [Problem Details (RFC 9457)](https://www.rfc-editor.org/rfc/rfc9457.html) when designing a shared error format; do not silently adopt it before the API needs that decision.
- Make API design decisions explicit when adding endpoints: resource identity, filters, pagination, ordering, error shape, and compatibility. If a material choice is unclear, explain the options and run it by the user before committing to a contract.
- Keep request and response schemas lean. A rich domain model does not need to cross the wire intact: define endpoint-specific Pydantic models containing only the fields that request accepts or that response needs, and map explicitly between them and domain values. Avoid exposing internal fields or computing unused response data.
- Define API request and response models in Python. After changing routes or models, run `uv run python scripts/export_openapi.py` in `apps/api/`, then `npm run types:generate` in `apps/web/`. Commit both generated files in `apps/web/src/api/`.
- Use the generated `paths` and `components` types through `openapi-fetch`. Keep TypeScript strict; avoid `any` and unchecked type assertions at the API boundary.
- Represent distinct frontend view states with discriminated unions when their data differs, and check exhaustive branches with `never`.

## Python typing

- Type all backend function parameters and returns, including internal helpers and tests. Use precise domain types and Pydantic models at API boundaries; prefer explicit optionality and discriminated variants over loose dictionaries or `Any`.
- Model meaningful lifecycle states as closed, tagged variants with only the fields valid in each variant. Avoid a single model with flags and optional fields that permits contradictory combinations.
- Prefer frozen dataclasses for domain values, state variants, and error variants. Use Pydantic models for external validation and ordinary classes when an object genuinely owns mutable resources or behavior. Favor composition and functions over inheritance; avoid class hierarchies unless a library boundary requires one.
- Prefer `match` for branching over closed state, error, and `Result` variants. Cover each variant explicitly, then use `case _ as unreachable: assert_never(unreachable)` to make exhaustiveness checkable. If a library exposes a closed set of variants through an open base type, narrow it once at that boundary instead of replacing the unreachable case with a fallback. Use `Never` for truly impossible paths and ordinary conditions for simple predicates.
- Run `ty check .` as part of backend verification. Keep type errors at zero; fix their causes instead of adding broad ignores or casts. Use narrow suppressions only when a library boundary makes them necessary, with a short explanation.
- Ruff's annotation rules complement `ty` by catching missing annotations. Preserve both checks when adding Python code.

## Implementation style

- Organize backend code as an imperative, effectful shell around a functional, pure core to the extent practical. The shell handles HTTP, storage, network calls, clocks, logging, and orchestration; it passes explicit values into small deterministic domain functions and interprets their results. Keep I/O, randomness, and mutable state out of the core so calculations are easy to test and replay.
- Express meaningful state changes as typed transition functions. Validate external data before constructing domain values; use `Result` for expected rejected transitions, and project the resulting state into the endpoint's lean response schema. Test valid transitions and rejected cases.
- Use `returns.result.Result[Value, Error]` as the return contract for expected, recoverable failures in backend operations. Model errors as explicit, typed dataclass variants, with a closed union where several outcomes are possible; do not use plain strings or an exception hierarchy as the failure type. Construct `Success` and `Failure` outcomes, and handle them with `match`, not `isinstance`. Carry typed errors through the core and translate them to user-facing messages or HTTP responses at the application edge. Do not annotate the contract as `Success[Value] | Failure[Error]`, wrap infallible functions, or use `Result` as a substitute for programming errors. Raise expected operational errors only at the edge where they are presented; represent them as typed failures elsewhere.
- Start with `Result` only. Introduce `IO`, `IOResult`, or other `returns` abstractions when a real use case justifies them.
- Distinguish queries that read data from commands that change state. Name them for their intent and keep side effects explicit; do not add a CQRS framework or duplicate models without a concrete need.
- Define small `typing.Protocol` contracts at stable boundaries when multiple implementations or isolated tests need them. A producer can publish the protocol for the capability it offers; consumers type against that contract. Keep the protocol independent of concrete adapter classes and focused on operations consumers actually use.
- Apply inversion of control at the shell: construct concrete adapters at a clear composition point, then pass them explicitly to the code that needs them. FastAPI dependency injection may wire request-scoped dependencies at the HTTP boundary; avoid service locators and hidden global dependencies.
- Translate provider and persistence representations at adapter boundaries rather than letting them shape domain logic. Do not create a protocol or wrapper for every class without a real boundary.
- Represent meaningful domain values with types that make their invariants explicit. Domain models can be as rich as the behavior requires; keep transport, provider, and domain schemas distinct when their semantics differ.
- Introduce abstractions only when a real use case needs them. Favor straightforward code and measured performance over speculative flexibility.

## Checks

- In `apps/api/`: `uv run pytest -q`, `uv run ruff check .`, and `uv run ty check .`.
- In `apps/web/`: `npm run build` and `npm run types:check`.
- Run the relevant checks after changes. Read `README.md` for setup and development commands.
