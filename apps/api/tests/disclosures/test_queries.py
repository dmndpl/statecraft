from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from statecraft_api.database import create_database_engine
from statecraft_api.disclosures.adapters.repository import DisclosureRepository
from statecraft_api.main import create_app


def test_trade_feed_filters_and_preserves_as_of_versions(tmp_path: Path) -> None:
    database = tmp_path / "research.sqlite"
    engine = create_database_engine(database)
    first: dict[str, object] = {
        "eventId": "event-1",
        "version": 1,
        "chamber": "house",
        "memberId": "A000001",
        "displayName": "Example Member",
        "action": "purchase",
        "owner": "self",
        "transactionDate": "2024-01-02",
        "ticker": "ACME",
        "assetDescription": "Acme common stock",
        "amountLow": 1001,
        "amountHigh": 15000,
        "availableAt": "2024-01-10T12:00:00",
        "supersededAt": "2024-02-10T12:00:00",
        "sourceDocId": "filing-1",
        "sourceUrl": "https://example.org/filing-1",
    }
    second: dict[str, object] = {
        **first,
        "version": 2,
        "amountLow": 15001,
        "amountHigh": 50000,
        "availableAt": "2024-02-10T12:00:00",
        "supersededAt": None,
    }
    low: dict[str, object] = {
        **first,
        "eventId": "event-low",
        "ticker": "SORT",
        "transactionDate": "2024-03-03",
        "amountLow": 1001,
        "amountHigh": 15000,
        "availableAt": "2024-03-05T12:00:00",
        "supersededAt": None,
    }
    high: dict[str, object] = {
        **low,
        "eventId": "event-high",
        "transactionDate": "2024-03-01",
        "amountLow": 50001,
        "amountHigh": 100000,
        "availableAt": "2024-03-04T12:00:00",
    }
    missing: dict[str, object] = {
        **low,
        "eventId": "event-missing",
        "transactionDate": None,
        "amountLow": None,
        "amountHigh": None,
        "availableAt": "2024-03-06T12:00:00",
    }
    gap_start: dict[str, object] = {
        **low,
        "eventId": "gap-start",
        "ticker": "GAP",
        "transactionDate": "2024-01-10",
        "availableAt": "2024-01-15T12:00:00",
    }
    gap_end: dict[str, object] = {
        **low,
        "eventId": "gap-end",
        "ticker": "GAP",
        "transactionDate": "2024-03-10",
        "availableAt": "2024-03-15T12:00:00",
    }
    filing: dict[str, object] = {
        "memberId": "A000001",
        "docId": "filing-1",
        "filingDate": "2024-01-09",
        "availableAt": "2024-01-10T12:00:00",
        "sourceUrl": "https://example.org/filing-1",
    }
    with engine.connect() as connection:
        repository = DisclosureRepository(connection)
        repository.begin()
        repository.add_rows(
            "political_trade_events",
            "test.parquet",
            iter((first, second, low, high, missing, gap_start, gap_end)),
        )
        repository.add_rows(
            "political_filings",
            "filings.parquet",
            iter((filing,)),
        )
        repository.publish("a" * 40, b"{}", datetime(2024, 3, 1, tzinfo=UTC))
    engine.dispose()

    with TestClient(create_app(database)) as client:
        earlier = client.get(
            "/api/trade-events",
            params={"as_of": "2024-01-20T00:00:00Z", "ticker": "ACME"},
        )
        assert earlier.status_code == 200
        assert earlier.json()["total"] == 1
        assert earlier.json()["items"][0]["version"] == 1

        later = client.get(
            "/api/trade-events",
            params={"as_of": "2024-02-20T00:00:00Z", "ticker": "ACME"},
        )
        assert later.json()["items"][0]["version"] == 2
        assert later.json()["items"][0]["amount_low"] == "15001"
        earlier_series = client.get(
            "/api/trade-events/timeseries",
            params={"as_of": "2024-01-20T00:00:00Z", "ticker": "ACME"},
        )
        later_series = client.get(
            "/api/trade-events/timeseries",
            params={"as_of": "2024-02-20T00:00:00Z", "ticker": "ACME"},
        )
        assert earlier_series.json()["points"][0]["amount_low_total"] == "1001"
        assert later_series.json()["points"][0]["amount_low_total"] == "15001"

        summary = client.get(
            "/api/trade-events/summary",
            params={"as_of": "2024-02-20T00:00:00Z", "ticker": "ACME"},
        )
        assert summary.status_code == 200
        assert summary.json()["total"] == 1
        assert summary.json()["purchases"] == 1
        assert summary.json()["members"][0]["member_id"] == "A000001"

        empty = client.get("/api/trade-events/summary", params={"ticker": "NONE"})
        assert empty.status_code == 200
        assert empty.json()["total"] == 0
        assert empty.json()["purchases"] == 0

        by_name = client.get(
            "/api/trade-events",
            params={"member_name": "EXAMPLE member", "ticker": "ACME"},
        )
        assert by_name.status_code == 200
        assert by_name.json()["total"] == 1
        assert by_name.json()["items"][0]["member_id"] == "A000001"

        by_amount = client.get(
            "/api/trade-events",
            params={"ticker": "SORT", "sort_by": "amount_low", "sort_order": "asc"},
        )
        assert [item["event_id"] for item in by_amount.json()["items"]] == [
            "event-low",
            "event-high",
            "event-missing",
        ]
        second_page = client.get(
            "/api/trade-events",
            params={
                "ticker": "SORT",
                "sort_by": "amount_low",
                "sort_order": "asc",
                "limit": 1,
                "offset": 1,
            },
        )
        assert second_page.json()["items"][0]["event_id"] == "event-high"
        by_amount_desc = client.get(
            "/api/trade-events",
            params={"ticker": "SORT", "sort_by": "amount_low", "sort_order": "desc"},
        )
        assert [item["event_id"] for item in by_amount_desc.json()["items"]] == [
            "event-high",
            "event-low",
            "event-missing",
        ]
        by_date = client.get(
            "/api/trade-events",
            params={
                "ticker": "SORT",
                "sort_by": "transaction_date",
                "sort_order": "desc",
            },
        )
        assert [item["event_id"] for item in by_date.json()["items"]] == [
            "event-low",
            "event-high",
            "event-missing",
        ]
        by_available = client.get(
            "/api/trade-events",
            params={"ticker": "SORT", "sort_by": "available_at", "sort_order": "asc"},
        )
        assert [item["event_id"] for item in by_available.json()["items"]] == [
            "event-high",
            "event-low",
            "event-missing",
        ]
        invalid = client.get("/api/trade-events", params={"sort_by": "ticker"})
        assert invalid.status_code == 422

        ranged = client.get(
            "/api/trade-events",
            params={
                "ticker": "SORT",
                "available_from": "2024-03-05",
                "available_to": "2024-03-06",
            },
        )
        assert ranged.status_code == 200
        assert [item["event_id"] for item in ranged.json()["items"]] == [
            "event-missing",
            "event-low",
        ]
        ranged_summary = client.get(
            "/api/trade-events/summary",
            params={
                "ticker": "SORT",
                "available_from": "2024-03-05",
                "available_to": "2024-03-06",
            },
        )
        assert ranged_summary.json()["total"] == 2
        monthly = client.get(
            "/api/trade-events/timeseries",
            params={"ticker": "SORT", "granularity": "month"},
        )
        assert monthly.status_code == 200
        assert monthly.json()["points"] == [
            {
                "period": "2024-03",
                "total": 3,
                "purchases": 3,
                "sales": 0,
                "amount_low_total": "51002",
                "amount_high_total": "115000",
                "amount_events": 2,
            }
        ]
        gaps = client.get(
            "/api/trade-events/timeseries",
            params={"ticker": "GAP", "granularity": "month"},
        )
        assert [point["total"] for point in gaps.json()["points"]] == [1, 0, 1]
        assert gaps.json()["points"][1]["amount_low_total"] is None
        assert gaps.json()["points"][1]["amount_high_total"] is None
        assert gaps.json()["points"][1]["amount_events"] == 0
        invalid_range = client.get(
            "/api/trade-events/timeseries",
            params={"available_from": "2024-04-01", "available_to": "2024-03-01"},
        )
        assert invalid_range.status_code == 422

        matches = client.get("/api/members", params={"q": "example"})
        assert matches.status_code == 200
        assert matches.json()["items"][0]["member_id"] == "A000001"
        by_id = client.get("/api/members", params={"q": "a000001"})
        assert by_id.json()["items"][0]["display_name"] == "Example Member"
        profile = client.get("/api/members/A000001")
        assert profile.status_code == 200
        assert profile.json()["filing_count"] == 1
        assert profile.json()["recent_filings"][0]["doc_id"] == "filing-1"
        assert profile.json()["event_count"] == 6
        assert client.get("/api/members/Z999999").status_code == 404
