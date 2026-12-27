"""
Consistent PDF & CSV Export Generator for Persisted Portfolio Backtest Runs.

Reads strictly from stored BacktestRun, BacktestEquityPoint, BacktestTrade, and
BacktestStockContribution records (never recalculates differently during export).
Applies CSV formula-injection neutralization across all exported string fields.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
from typing import Any, Dict, List

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

try:
    from backend.models import (
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
    )
except ImportError:
    from models import (
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
    )

_DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralizes spreadsheet formula-injection payloads in CSV exports."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _DANGEROUS_CSV_PREFIXES:
        return f"'{text}"
    return text


def _fmt_inr(val: Any) -> str:
    """Format a numeric amount as `'Rs. 1,234.56'`, returning `'N/A'` when None."""
    if val is None:
        return "N/A"
    return f"Rs. {float(val):,.2f}"


def _fmt_pct(val: Any) -> str:
    """Format a percentage with an explicit sign to 2 decimals, returning `'Unavailable'` when None."""
    if val is None:
        return "Unavailable"
    return f"{float(val):+.2f}%"


def _fmt_num(val: Any) -> str:
    """Format a scalar metric to 2 decimal places, returning `'Unavailable'` when None."""
    if val is None:
        return "Unavailable"
    return f"{float(val):.2f}"


def export_performance_csv(run: BacktestRun, points: List[BacktestEquityPoint]) -> str:
    """Exports stored daily normalized portfolio & benchmark equity curves to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    exported_at = datetime.now(timezone.utc).isoformat()
    writer.writerow([
        "backtest_id",
        "exported_at_utc",
        "trade_date",
        "portfolio_value_inr",
        "cash_balance_inr",
        "invested_equity_inr",
        "nifty50_tri_value_inr",
        "nifty500_tri_value_inr",
        "portfolio_drawdown_pct",
        "nifty50_drawdown_pct",
        "nifty500_drawdown_pct",
        "cumulative_dividends_inr",
        "cumulative_costs_inr",
    ])
    for pt in points:
        writer.writerow([
            sanitize_csv_cell(str(run.backtest_id)),
            sanitize_csv_cell(exported_at),
            sanitize_csv_cell(pt.trade_date.isoformat()),
            float(pt.portfolio_value),
            float(pt.cash_balance),
            float(pt.invested_equity_value),
            float(pt.nifty50_tri_value) if pt.nifty50_tri_value is not None else "",
            float(pt.nifty500_tri_value) if pt.nifty500_tri_value is not None else "",
            float(pt.portfolio_drawdown_pct),
            float(pt.nifty50_drawdown_pct) if pt.nifty50_drawdown_pct is not None else "",
            float(pt.nifty500_drawdown_pct) if pt.nifty500_drawdown_pct is not None else "",
            float(pt.cumulative_dividends),
            float(pt.cumulative_costs),
        ])
    return buf.getvalue()


def export_trades_csv(run: BacktestRun, trades: List[BacktestTrade]) -> str:
    """Exports stored simulated trade & dividend ledger with effective-dated fee breakdown to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    exported_at = datetime.now(timezone.utc).isoformat()
    writer.writerow([
        "backtest_id",
        "exported_at_utc",
        "signal_date",
        "execution_date",
        "symbol",
        "exchange",
        "action",
        "quantity",
        "execution_price_inr",
        "gross_amount_inr",
        "brokerage_inr",
        "stt_inr",
        "exchange_charges_inr",
        "nse_ipft_charges_inr",
        "sebi_charges_inr",
        "stamp_duty_inr",
        "gst_inr",
        "dp_charges_inr",
        "dp_depository_component_inr",
        "dp_broker_component_inr",
        "dp_gst_component_inr",
        "bse_group_used",
        "cost_evidence_status",
        "slippage_cost_inr",
        "total_cost_inr",
        "net_cash_impact_inr",
        "fee_schedule_id",
        "reason",
    ])
    for tr in trades:
        writer.writerow([
            sanitize_csv_cell(str(run.backtest_id)),
            sanitize_csv_cell(exported_at),
            sanitize_csv_cell(tr.signal_date.isoformat()),
            sanitize_csv_cell(tr.execution_date.isoformat()),
            sanitize_csv_cell(tr.symbol),
            sanitize_csv_cell(tr.exchange),
            sanitize_csv_cell(tr.action),
            int(tr.quantity),
            float(tr.execution_price),
            float(tr.gross_amount),
            float(tr.brokerage),
            float(tr.stt),
            float(tr.exchange_charges),
            float(getattr(tr, "nse_ipft_charges", 0.0) or 0.0),
            float(tr.sebi_charges),
            float(tr.stamp_duty),
            float(tr.gst),
            float(tr.dp_charges),
            float(getattr(tr, "dp_depository_component", 0.0) or 0.0),
            float(getattr(tr, "dp_broker_component", 0.0) or 0.0),
            float(getattr(tr, "dp_gst_component", 0.0) or 0.0),
            sanitize_csv_cell(getattr(tr, "bse_group_used", None) or ""),
            sanitize_csv_cell(getattr(tr, "cost_evidence_status", "verified") or "verified"),
            float(tr.slippage_cost),
            float(tr.total_cost),
            float(tr.net_cash_impact),
            sanitize_csv_cell(tr.fee_schedule_id or ""),
            sanitize_csv_cell(tr.reason or ""),
        ])
    return buf.getvalue()


def export_contributions_csv(run: BacktestRun, contribs: List[BacktestStockContribution]) -> str:
    """Exports stored stock-level return attribution & coverage quality to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    exported_at = datetime.now(timezone.utc).isoformat()
    writer.writerow([
        "backtest_id",
        "exported_at_utc",
        "symbol",
        "isin",
        "exchange",
        "sector_name",
        "target_weight_pct",
        "actual_initial_weight_pct",
        "ending_weight_pct",
        "start_price_inr",
        "end_price_inr",
        "stock_return_pct",
        "realized_unrealized_pnl_inr",
        "dividend_income_inr",
        "transaction_costs_inr",
        "contribution_to_return_pct",
        "available_observations",
        "expected_observations",
        "history_status",
    ])
    for ct in contribs:
        writer.writerow([
            sanitize_csv_cell(str(run.backtest_id)),
            sanitize_csv_cell(exported_at),
            sanitize_csv_cell(ct.symbol),
            sanitize_csv_cell(ct.isin or ""),
            sanitize_csv_cell(ct.exchange),
            sanitize_csv_cell(ct.sector_name),
            float(ct.target_weight_pct),
            float(ct.actual_initial_weight_pct),
            float(ct.ending_weight_pct),
            float(ct.start_price) if ct.start_price is not None else "",
            float(ct.end_price) if ct.end_price is not None else "",
            float(ct.stock_return_pct) if ct.stock_return_pct is not None else "",
            float(ct.realized_unrealized_pnl),
            float(ct.dividend_income),
            float(ct.transaction_costs),
            float(ct.contribution_to_return_pct),
            int(ct.available_observations),
            int(ct.expected_observations),
            sanitize_csv_cell(ct.history_status),
        ])
    return buf.getvalue()


def _build_line_chart_drawing(
    title: str,
    points: List[BacktestEquityPoint],
    drawdown_mode: bool = False,
) -> Drawing:
    """Renders crisp vector LinePlot directly from persisted BacktestEquityPoint rows."""
    drawing = Drawing(490, 175)
    drawing.add(String(12, 160, title, fontName="Helvetica-Bold", fontSize=10, fillColor=colors.HexColor("#142A3B")))

    if len(points) < 2:
        drawing.add(String(12, 90, "Insufficient data points to plot series.", fontSize=8, fillColor=colors.grey))
        return drawing

    step = max(1, len(points) // 90)
    sampled = points[::step]
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])

    p_series = [
        (idx, float(pt.portfolio_drawdown_pct if drawdown_mode else pt.portfolio_value))
        for idx, pt in enumerate(sampled)
    ]
    n50_series = [
        (idx, float((pt.nifty50_drawdown_pct if drawdown_mode else pt.nifty50_tri_value) or 0.0))
        for idx, pt in enumerate(sampled)
        if (pt.nifty50_drawdown_pct if drawdown_mode else pt.nifty50_tri_value) is not None
    ]
    n500_series = [
        (idx, float((pt.nifty500_drawdown_pct if drawdown_mode else pt.nifty500_tri_value) or 0.0))
        for idx, pt in enumerate(sampled)
        if (pt.nifty500_drawdown_pct if drawdown_mode else pt.nifty500_tri_value) is not None
    ]

    data = [p_series]
    stroke_colors = [colors.HexColor("#166534")]
    labels = ["Lucid Portfolio"]
    if len(n50_series) >= 2:
        data.append(n50_series)
        stroke_colors.append(colors.HexColor("#2563EB"))
        labels.append("Nifty 50 TRI")
    if len(n500_series) >= 2:
        data.append(n500_series)
        stroke_colors.append(colors.HexColor("#D97706"))
        labels.append("Nifty 500 TRI")

    lp = LinePlot()
    lp.x = 45
    lp.y = 24
    lp.width = 430
    lp.height = 122
    lp.data = data
    lp.joinedLines = 1
    for i, col in enumerate(stroke_colors):
        lp.lines[i].strokeColor = col
        lp.lines[i].strokeWidth = 2.0 if i == 0 else 1.4
        lp.lines[i].symbol = makeMarker("Circle", size=1.2)

    all_y = [y for ser in data for (_, y) in ser]
    y_min, y_max = min(all_y), max(all_y)
    if y_max <= y_min:
        y_max = y_min + 1.0
    lp.yValueAxis.valueMin = y_min * (1.02 if y_min < 0 else 0.98)
    lp.yValueAxis.valueMax = y_max * (0.98 if y_max < 0 else 1.02)
    lp.yValueAxis.labels.fontSize = 7
    lp.xValueAxis.visibleLabels = 0
    drawing.add(lp)

    # Legend bar
    x_pos = 50
    for i, lbl in enumerate(labels):
        drawing.add(String(x_pos, 148, f"-- {lbl}", fontName="Helvetica-Bold", fontSize=7.5, fillColor=stroke_colors[i]))
        x_pos += 105
    start_lbl = sampled[0].trade_date.isoformat()
    end_lbl = sampled[-1].trade_date.isoformat()
    drawing.add(String(45, 10, start_lbl, fontSize=7, fillColor=colors.HexColor("#66758A")))
    drawing.add(String(430, 10, end_lbl, fontSize=7, fillColor=colors.HexColor("#66758A")))
    return drawing


def export_backtest_pdf(
    run: BacktestRun,
    points: List[BacktestEquityPoint],
    trades: List[BacktestTrade],
    contribs: List[BacktestStockContribution],
) -> bytes:
    """Generates a multi-section ReportLab PDF strictly from stored backtest DB results."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Lucid Backtest Report - {run.title}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("LucidTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#142A3B"), spaceAfter=4)
    h2_style = ParagraphStyle("LucidH2", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#142A3B"), spaceBefore=8, spaceAfter=4)
    body_style = ParagraphStyle("LucidBody", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#334155"))
    disc_style = ParagraphStyle("LucidDisc", parent=styles["Normal"], fontSize=7.5, leading=10.5, textColor=colors.HexColor("#475569"))

    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    sm = run.summary_metrics_json or {}
    bm = run.benchmark_metrics_json or {}
    n50 = bm.get("nifty50_tri") or {}
    n500 = bm.get("nifty500_tri") or {}
    ts = run.transaction_summary_json or {}
    dq = run.data_quality_json or {}
    assumptions = dq.get("assumptions") or {}

    story: List[Any] = []
    story.append(Paragraph("LUCID — PORTFOLIO BACKTEST & NIFTY TRI COMPARISON REPORT", title_style))
    story.append(
        Paragraph(
            f"<b>Title:</b> {run.title} &nbsp;|&nbsp; <b>Backtest ID:</b> {run.backtest_id}<br/>"
            f"<b>Mode:</b> {run.backtest_mode} &nbsp;|&nbsp; <b>Source:</b> {run.source_type} &nbsp;|&nbsp; "
            f"<b>Generated At:</b> {exported_at}",
            body_style,
        )
    )
    story.append(Spacer(1, 5))

    # Parameters summary table
    req_range = f"{run.requested_start_date.isoformat()} to {run.requested_end_date.isoformat()}"
    eff_range = (
        f"{run.effective_start_date.isoformat()} to {run.effective_end_date.isoformat()}"
        if run.effective_start_date and run.effective_end_date
        else req_range
    )
    meta_rows = [
        ["Initial Capital", _fmt_inr(run.initial_capital), "Allocation Method", run.allocation_method],
        ["Requested Period", req_range, "Effective Trading Dates", eff_range],
        ["Rebalancing Strategy", f"{run.rebalance_frequency}" + (f" ({run.drift_threshold_pct}%)" if run.rebalance_frequency == "drift_threshold" else ""), "Dividends", run.dividend_handling],
        ["Transaction Costs", "Enabled" if run.include_transaction_costs else "Disabled", "Broker & Slippage", f"{ts.get('broker_profile_name', run.broker_profile_id)} | {float(run.slippage_bps):.1f} bps"],
    ]
    meta_tbl = Table(meta_rows, colWidths=[95, 145, 105, 160])
    meta_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 6))

    # Portfolio vs Benchmark Comparison Table
    story.append(Paragraph("1. Performance & Risk Comparison (Lucid Portfolio vs Nifty 50 TRI vs Nifty 500 TRI)", h2_style))
    comp_rows = [
        ["Metric", "Lucid Portfolio", "Nifty 50 TRI", "Nifty 500 TRI"],
        ["Initial Investment", _fmt_inr(sm.get("initial_value")), _fmt_inr(n50.get("initial_value")), _fmt_inr(n500.get("initial_value"))],
        ["Final Value", _fmt_inr(sm.get("final_value")), _fmt_inr(n50.get("final_value")), _fmt_inr(n500.get("final_value"))],
        ["Total Profit / Loss", _fmt_inr(sm.get("total_pnl")), _fmt_inr(n50.get("total_pnl")), _fmt_inr(n500.get("total_pnl"))],
        ["Total Return", _fmt_pct(sm.get("total_return_pct")), _fmt_pct(n50.get("total_return_pct")), _fmt_pct(n500.get("total_return_pct"))],
        ["Excess Return vs Benchmark", "—", _fmt_pct(sm.get("excess_return_vs_nifty50_tri_pct")), _fmt_pct(sm.get("excess_return_vs_nifty500_tri_pct"))],
        ["CAGR", _fmt_pct(sm.get("cagr_pct")), _fmt_pct(n50.get("cagr_pct")), _fmt_pct(n500.get("cagr_pct"))],
        ["Annualized Volatility", f"{float(sm['annualized_volatility_pct']):.2f}%" if sm.get("annualized_volatility_pct") is not None else "Unavailable", f"{float(n50['annualized_volatility_pct']):.2f}%" if n50.get("annualized_volatility_pct") is not None else "Unavailable", f"{float(n500['annualized_volatility_pct']):.2f}%" if n500.get("annualized_volatility_pct") is not None else "Unavailable"],
        ["Maximum Drawdown", f"-{float(sm.get('max_drawdown_pct') or 0.0):.2f}%", f"-{float(n50.get('max_drawdown_pct') or 0.0):.2f}%", f"-{float(n500.get('max_drawdown_pct') or 0.0):.2f}%"],
        ["Sharpe Ratio", _fmt_num(sm.get("sharpe_ratio")), _fmt_num(n50.get("sharpe_ratio")), _fmt_num(n500.get("sharpe_ratio"))],
        ["Sortino Ratio", _fmt_num(sm.get("sortino_ratio")), _fmt_num(n50.get("sortino_ratio")), _fmt_num(n500.get("sortino_ratio"))],
        ["Calmar Ratio", _fmt_num(sm.get("calmar_ratio")), _fmt_num(n50.get("calmar_ratio")), _fmt_num(n500.get("calmar_ratio"))],
        ["Beta / Alpha vs Benchmark", "—", f"{_fmt_num(sm.get('beta_nifty50_tri'))} / {_fmt_pct(sm.get('alpha_nifty50_tri_pct'))}", f"{_fmt_num(sm.get('beta_nifty500_tri'))} / {_fmt_pct(sm.get('alpha_nifty500_tri_pct'))}"],
    ]
    comp_tbl = Table(comp_rows, colWidths=[145, 120, 120, 120])
    comp_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#142A3B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(comp_tbl)
    story.append(Spacer(1, 8))

    # Embedded Growth & Drawdown Charts
    story.append(Paragraph("2. Hypothetical Portfolio Growth & Drawdown Curves", h2_style))
    story.append(_build_line_chart_drawing(f"Portfolio Growth Comparison ({_fmt_inr(run.initial_capital)} Normalized Start)", points, drawdown_mode=False))
    story.append(Spacer(1, 4))
    story.append(_build_line_chart_drawing("Historical Drawdown Curve (%)", points, drawdown_mode=True))

    story.append(PageBreak())

    # Stock Allocation & Contribution Table
    story.append(Paragraph("3. Selected Securities, Weights & Return Attribution", h2_style))
    stock_rows = [["Symbol", "Exch", "Target %", "Init %", "End %", "Stock Ret", "Dividend", "Costs", "P&L (INR)", "Contrib %"]]
    for c in contribs:
        stock_rows.append([
            c.symbol,
            c.exchange,
            f"{float(c.target_weight_pct):.1f}%",
            f"{float(c.actual_initial_weight_pct):.1f}%",
            f"{float(c.ending_weight_pct):.1f}%",
            _fmt_pct(c.stock_return_pct),
            f"{float(c.dividend_income):,.0f}",
            f"{float(c.transaction_costs):,.0f}",
            f"{float(c.realized_unrealized_pnl):+,.2f}",
            f"{float(c.contribution_to_return_pct):+.2f}%",
        ])
    stock_tbl = Table(stock_rows, colWidths=[64, 34, 44, 42, 42, 52, 48, 42, 74, 52])
    stock_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#142A3B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(stock_tbl)
    story.append(Spacer(1, 8))

    # Transaction Cost Breakdown Table
    story.append(Paragraph("4. Transaction Costs & Dividend Breakdown", h2_style))
    dp_cnt = int(ts.get("dp_chargeable_scrip_days", 0) or 0)
    dp_detail = _fmt_inr(ts.get("dp_charges"))
    if dp_cnt > 0:
        dp_detail = f"{dp_detail} ({dp_cnt} sell scrip-days)"
    tx_rows = [
        ["Total Purchases", _fmt_inr(ts.get("total_purchase_value")), "Total Sales", _fmt_inr(ts.get("total_sell_value"))],
        ["Executed Trades", str(ts.get("number_of_trades", 0)), "Rebalance Events", str(ts.get("rebalance_events", 0))],
        ["Brokerage", _fmt_inr(ts.get("brokerage")), "STT (Delivery)", _fmt_inr(ts.get("stt"))],
        ["Exchange Tx (NSE+BSE)", _fmt_inr(ts.get("exchange_charges")), "NSE IPFT", _fmt_inr(ts.get("nse_ipft_charges", 0.0))],
        ["SEBI Turnover Fee", _fmt_inr(ts.get("sebi_charges")), "Stamp Duty (Buy)", _fmt_inr(ts.get("stamp_duty"))],
        ["GST (18% Trading)", _fmt_inr(ts.get("gst")), "DP Charges (Dep+Brk+GST)", dp_detail],
        ["DP Components", f"Dep {_fmt_inr(ts.get('dp_depository_component', 0))} | Brk {_fmt_inr(ts.get('dp_broker_component', 0))} | GST {_fmt_inr(ts.get('dp_gst_component', 0))}", "Slippage", _fmt_inr(ts.get("slippage_cost"))],
        ["Total Transaction Costs", _fmt_inr(ts.get("total_transaction_costs")), "Dividends Received", _fmt_inr(ts.get("dividend_receipts"))],
        ["Gross Return (Pre-Cost)", _fmt_pct(ts.get("gross_return_pct_before_costs")), "Cost Drag / Evidence", f"-{float(ts.get('transaction_cost_drag_pct', 0)):.2f}% ({str(ts.get('cost_evidence_status', 'verified')).upper()})"],
    ]
    tx_tbl = Table(tx_rows, colWidths=[115, 130, 125, 135])
    tx_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tx_tbl)
    story.append(Spacer(1, 8))

    # Rebalancing Activity Breakdown Table
    alloc_snaps = getattr(run, "allocation_snapshots_json", None) or {}
    rb_summary = alloc_snaps.get("rebalance_summary") or {}
    rb_events = alloc_snaps.get("rebalance_snapshots") or []
    story.append(Paragraph("5. Periodic Rebalancing Activity (New Added / Bought / Sold / Held)", h2_style))
    rb_kpi_rows = [
        ["Rebalance Strategy", str(rb_summary.get("rebalance_frequency", run.rebalance_frequency)).replace("_", " ").upper(), "Rebalance Events", str(rb_summary.get("total_rebalance_events", len(rb_events)))],
        ["Initial Stocks Added (Day 0)", f"{rb_summary.get('initial_stocks_added', 0)} stocks ({rb_summary.get('initial_shares_bought', 0)} sh)", "New Added (Rebalances)", f"{rb_summary.get('total_new_stocks_added', 0)} stock additions"],
        ["Bought (Rebalances)", f"{rb_summary.get('total_stock_buys', 0)} actions / +{rb_summary.get('total_shares_bought', 0)} sh ({_fmt_inr(rb_summary.get('total_buy_value_inr', 0))})", "Sold (Rebalances)", f"{rb_summary.get('total_stock_sells', 0)} actions / -{rb_summary.get('total_shares_sold', 0)} sh ({_fmt_inr(rb_summary.get('total_sell_value_inr', 0))})"],
        ["Held Unchanged (Rebalances)", f"{rb_summary.get('total_stock_holds', 0)} stock-checks", "Rebalance Fees", _fmt_inr(rb_summary.get("total_rebalance_costs_inr", 0))],
    ]
    rb_kpi_tbl = Table(rb_kpi_rows, colWidths=[115, 130, 125, 135])
    rb_kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(rb_kpi_tbl)
    if rb_events:
        story.append(Spacer(1, 5))
        ev_rows = [["#", "Month / Exec Date", "New", "Bought (Sh / INR)", "Sold (Sh / INR)", "Held", "Costs", "Cash %"]]
        for idx_ev, ev in enumerate(rb_events[:24]):
            ev_rows.append([
                str(ev.get("event_number", idx_ev + 1)),
                f"{ev.get('month_label', '')} ({ev.get('execution_date', '')})".strip(),
                str(ev.get("new_stocks_added_count", 0)),
                f"{ev.get('stocks_bought_count', 0)} (+{ev.get('total_bought_shares', 0)} sh | {_fmt_inr(ev.get('total_buy_value_inr', 0))})",
                f"{ev.get('stocks_sold_count', 0)} (-{ev.get('total_sold_shares', 0)} sh | {_fmt_inr(ev.get('total_sell_value_inr', 0))})",
                f"{ev.get('stocks_held_count', 0)} ({ev.get('held_unchanged_shares', 0)} sh)",
                _fmt_inr(ev.get("total_cost_inr", 0)),
                f"{float(ev.get('cash_pct', 0.0)):.1f}%",
            ])
        ev_tbl = Table(ev_rows, colWidths=[20, 92, 26, 118, 118, 56, 42, 33])
        ev_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#142A3B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(ev_tbl)
    story.append(Spacer(1, 8))

    # Data Provenance, Assumptions, Warnings & Disclosures
    story.append(Paragraph("6. Data Provenance, Methodology Assumptions & Limitations", h2_style))
    prov = dq.get("provenance") or {}
    bm_meta = dq.get("benchmark_sources") or {}
    n50_meta = bm_meta.get("NIFTY_50_TRI") or {}
    n500_meta = bm_meta.get("NIFTY_500_TRI") or {}
    story.append(
        Paragraph(
            f"<b>Stock OHLCV Source:</b> {prov.get('provider', 'N/A')} ({prov.get('provider_tier', 'N/A')}) | "
            f"Commercial Redistribution Permitted: {prov.get('commercial_redistribution_permitted', False)}<br/>"
            f"<b>Nifty 50 TRI Source:</b> {n50_meta.get('source_name', 'N/A')} [{n50_meta.get('index_type', 'N/A')}]<br/>"
            f"<b>Nifty 500 TRI Source:</b> {n500_meta.get('source_name', 'N/A')} [{n500_meta.get('index_type', 'N/A')}]<br/>"
            f"<b>Rebalance & Execution Rule:</b> {assumptions.get('signal_execution_convention', 'T+1 close execution')}<br/>"
            f"<b>Corporate Actions:</b> {assumptions.get('corporate_actions', 'Split-adjusted close + explicit ex-date dividends')}<br/>"
            f"<b>Fee Schedule Model:</b> {ts.get('fee_schedule_version', getattr(run, 'fee_schedule_version', 'IN_COST_MODEL_2026_03_01'))} | "
            f"DP Profile: {ts.get('dp_account_type', 'standard')} (Evidence: {ts.get('cost_evidence_status', 'verified')})<br/>"
            f"<b>Observations:</b> {dq.get('observations_evaluated', len(points))} trading days | Engine {run.engine_version}",
            disc_style,
        )
    )
    warnings_list = dq.get("warnings") or []
    if warnings_list:
        story.append(Paragraph("<b>Data Quality Warnings:</b><br/>" + "<br/>".join(f"- {w}" for w in warnings_list), disc_style))
    story.append(Spacer(1, 5))
    story.append(Paragraph("7. Mandatory Regulatory & Selection-Bias Disclosures", h2_style))
    for d in (run.disclosures_json or []):
        story.append(Paragraph(f"• {d}", disc_style))
        story.append(Spacer(1, 2))

    doc.build(story)
    return buf.getvalue()
