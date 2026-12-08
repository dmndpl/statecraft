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

## Status

Project initialized. Data ingestion, the application, alerts, and strategy evaluation are not implemented yet.
