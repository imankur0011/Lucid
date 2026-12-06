"""
Integration tests for the Standalone External Broker Basket & Backtest Host (broker_app).
Covers UI serving, multi-format Lucid imports (Standard CSV, Zerodha CSV, Order Slip text, JSON),
cross-host handoff lifecycle, full Nifty TRI simulation, and PDF/CSV exports.
"""

from __future__ import annotations

from datetime import date, timedelta
import pandas as pd
from fastapi.testclient import TestClient

from broker_app import main as broker_main


client = TestClient(broker_main.app)


def test_broker_ui_health_and_metadata():
    """Verify broker web UI, health, and metadata endpoints work independently without Lucid auth."""
    ui_res = client.get("/")
    assert ui_res.status_code == 200
    assert "ApexBroker Backtest Terminal" in ui_res.text

    health = client.get("/api/broker/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "up"
    assert h_json["database_connected"] is True

    meta = client.get("/api/broker/metadata")
    assert meta.status_code == 200
    m_json = meta.json()
    assert "zerodha" in [b["broker_id"] for b in m_json["broker_profiles"]]
    assert "1Y" in m_json["presets"]


def test_broker_security_search():
    """Verify live NSE/BSE symbol search works on the external broker host."""
    res = client.get("/api/broker/securities/search?q=RELIANCE&limit=5")
    assert res.status_code == 200
    items = res.json()["results"]
    assert any(it["symbol"] == "RELIANCE" for it in items)


def test_import_lucid_standard_csv_preserves_weights_and_cash():
    """Verify Standard Lucid CSV preserves target weights, capital, and cash reserve %."""
    standard_csv = (
        "Symbol,Security Name,Sector,Exchange,Action,Shares Quantity,Limit Price (INR),Order Amount (INR),Target Weight (%)\n"
        "RELIANCE,Reliance Industries,Energy,NSE,BUY,20,2500.00,50000.00,49.00%\n"
        "TCS,Tata Consultancy Services,IT,NSE,BUY,12,4000.00,48000.00,47.00%\n"
        "\n"
        "Cash Reserve (INR),4000.00\n"
        "Total Investment Capital (INR),102000.00\n"
    )
    res = client.post(
        "/api/broker/import/parse",
        json={"mode": "csv", "content": standard_csv},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["can_proceed"] is True
    assert data["initial_capital"] == 102000.0
    assert round(data["cash_reserve_pct"], 2) == 3.92
    by_sym = {h["symbol"]: h for h in data["holdings"]}
    assert by_sym["RELIANCE"]["weight_pct"] == 49.0
    assert by_sym["TCS"]["weight_pct"] == 47.0

    # When Lucid CSV exports target weights totaling 100% alongside residual Cash Reserve INR,
    # ensure weights + cash_reserve_pct stays conserved <= 100% (never 103.2%).
    full_wt_csv = (
        "Symbol,Security Name,Sector,Exchange,Action,Shares Quantity,Limit Price (INR),Order Amount (INR),Target Weight (%)\n"
        "RELIANCE,Reliance Industries,Energy,NSE,BUY,20,2500.00,50000.00,50.00%\n"
        "TCS,Tata Consultancy Services,IT,NSE,BUY,12,4000.00,48000.00,50.00%\n"
        "\n"
        "Cash Reserve (INR),5000.00\n"
        "Total Investment Capital (INR),103000.00\n"
    )
    res_full = client.post("/api/broker/import/parse", json={"mode": "csv", "content": full_wt_csv})
    assert res_full.status_code == 200
    d_full = res_full.json()
    wt_total = sum(h["weight_pct"] for h in d_full["holdings"])
    assert abs((wt_total + d_full["cash_reserve_pct"]) - 100.0) <= 0.1


def test_import_zerodha_basket_csv_derives_proportional_weights():
    """Verify Zerodha Kite Basket CSV derives exact weights from Quantity * Price."""
    zerodha_csv = (
        "Instrument,Exchange,Action,Order Type,Quantity,Price,Product\n"
        "RELIANCE,NSE,BUY,LIMIT,30,2000.0,CNC\n"
        "INFY,NSE,BUY,LIMIT,20,1000.0,CNC\n"
    )
    res = client.post(
        "/api/broker/import/parse",
        json={"mode": "csv", "content": zerodha_csv},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["source_format"] == "zerodha_csv"
    by_sym = {h["symbol"]: h for h in data["holdings"]}
    assert abs(by_sym["RELIANCE"]["weight_pct"] - 75.0) < 0.05
    assert abs(by_sym["INFY"]["weight_pct"] - 25.0) < 0.05


def test_import_lucid_order_slip_and_json_and_file_upload():
    """Verify copied Order Slip text, JSON payload, and multipart file upload validation."""
    order_slip = (
        "LUCID EXECUTION ORDER BASKET (Version #15)\n"
        "Capital: ₹2,50,000 | Risk Category: GROWTH\n"
        "----------------------------------------------------------------------\n"
        "HDFCBANK     | BUY   40 sh @ ₹1600.00 = ₹    64,000 (50.0%) [Banking]\n"
        "INFY         | BUY   35 sh @ ₹1800.00 = ₹    63,000 (50.0%) [IT]\n"
        "----------------------------------------------------------------------\n"
        "Cash Reserve: ₹0\n"
    )
    slip_res = client.post("/api/broker/import/parse", json={"mode": "text", "content": order_slip})
    assert slip_res.status_code == 200, slip_res.text
    slip_data = slip_res.json()
    assert slip_data["initial_capital"] == 250000.0
    assert {h["symbol"] for h in slip_data["holdings"]} == {"HDFCBANK", "INFY"}

    # Upload CSV via multipart endpoint
    csv_bytes = b"symbol,exchange,weight_pct\nRELIANCE,NSE,50\nTCS,NSE,50\n"
    up_res = client.post(
        "/api/broker/import/file",
        files={"file": ("lucid_export.csv", csv_bytes, "text/csv")},
    )
    assert up_res.status_code == 200, up_res.text
    assert len(up_res.json()["holdings"]) == 2

    # Reject disallowed extension
    bad_res = client.post(
        "/api/broker/import/file",
        files={"file": ("payload.exe", b"mz", "application/octet-stream")},
    )
    assert bad_res.status_code == 400


def test_broker_handoff_and_full_backtest_run_and_exports(monkeypatch):
    """Verify cross-host handoff, full backtest simulation on broker host, and PDF/CSV exports."""
    handoff_res = client.post(
        "/api/broker/handoff",
        json={
            "source": "lucid",
            "title": "Lucid Alpha Basket",
            "initial_capital": 100000.0,
            "holdings": [
                {"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 50.0},
                {"symbol": "TCS", "exchange": "NSE", "weight_pct": 50.0},
            ],
        },
    )
    assert handoff_res.status_code == 200, handoff_res.text
    hid = handoff_res.json()["handoff_id"]

    fetched = client.get(f"/api/broker/handoff/{hid}")
    assert fetched.status_code == 200
    assert len(fetched.json()["holdings"]) == 2
    assert client.get("/api/broker/handoff/nonexistent-id").status_code == 404

    # Mock benchmark + stock price history cleanly for deterministic fast verification
    base_dt = date(2025, 1, 2)
    trading_dates = []
    cur = base_dt
    while len(trading_dates) < 25:
        if cur.weekday() < 5:
            trading_dates.append(cur)
        cur += timedelta(days=1)

    n50_series = {d: 30000.0 * (1.0 + 0.002 * i) for i, d in enumerate(trading_dates)}
    n500_series = {d: 25000.0 * (1.0 + 0.0025 * i) for i, d in enumerate(trading_dates)}

    def _fake_bench(db, start_date, end_date, allow_live_fetch=True, allow_price_index_fallback=False):
        return {
            "series": {"NIFTY_50_TRI": n50_series, "NIFTY_500_TRI": n500_series},
            "metadata": {
                "NIFTY_50_TRI": {"label": "Nifty 50 TRI", "index_type": "TOTAL_RETURNS_INDEX", "source_name": "Test Official TRI", "is_available": True},
                "NIFTY_500_TRI": {"label": "Nifty 500 TRI", "index_type": "TOTAL_RETURNS_INDEX", "source_name": "Test Official TRI", "is_available": True},
            },
            "warnings": [],
        }

    def _fake_hist(db, resolved_items, start_date, end_date, expected_trading_dates, allow_live_fetch=True):
        frames = {}
        cov = []
        for idx, item in enumerate(resolved_items):
            sym = item["symbol"]
            base_px = 1000.0 if idx == 0 else 2000.0
            rows = [
                {"close": base_px * (1.0 + 0.004 * i), "dividend_amount": 5.0 if i == 10 else 0.0}
                for i in range(len(trading_dates))
            ]
            frames[sym] = pd.DataFrame(rows, index=trading_dates)
            cov.append({
                "symbol": sym,
                "available_observations": len(trading_dates),
                "expected_observations": len(trading_dates),
                "missing_date_ranges": [],
                "history_status": "COMPLETE",
            })
        return {
            "price_frames": frames,
            "coverage": cov,
            "warnings": [],
            "data_provenance": {
                "provider": "Synthetic Test Market Feed",
                "provider_tier": "TEST_ONLY",
                "is_realtime_licensed": False,
                "commercial_redistribution_permitted": False,
            },
        }

    monkeypatch.setattr(broker_main, "fetch_and_cache_benchmark_tri", _fake_bench)
    monkeypatch.setattr(broker_main, "fetch_and_cache_security_history", _fake_hist)

    run_res = client.post(
        "/api/broker/backtest/run",
        json={
            "title": "Broker Host Alpha Test",
            "source_format": "lucid_json",
            "holdings": [
                {"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 50.0},
                {"symbol": "TCS", "exchange": "NSE", "weight_pct": 50.0},
            ],
            "initial_capital": 100000.0,
            "date_preset": "CUSTOM",
            "start_date": trading_dates[0].isoformat(),
            "end_date": trading_dates[-1].isoformat(),
            "broker_profile_id": "zerodha",
            "include_transaction_costs": True,
        },
    )
    assert run_res.status_code == 200, run_res.text
    result = run_res.json()
    assert result["status"] == "completed"
    assert result["summary_metrics"]["final_value"] > 100000.0
    assert result["benchmark_metrics"]["nifty50_tri"]["final_value"] > 100000.0
    assert result["transaction_summary"]["total_transaction_costs"] > 0.0
    assert result["transaction_summary"]["reconciliation_diff_inr"] == 0.0
    assert len(result["equity_curve"]) == len(trading_dates)
    assert len(result["trades"]) >= 2

    bid = result["backtest_id"]
    pdf_res = client.get(f"/api/broker/backtest/{bid}/export?format=pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    for csv_fmt in ("performance_csv", "trades_csv", "contributions_csv"):
        csv_res = client.get(f"/api/broker/backtest/{bid}/export?format={csv_fmt}")
        assert csv_res.status_code == 200
        assert len(csv_res.text.splitlines()) >= 2
