"""
Narrated Version-to-Version Change Log Service (FR-D07).
Generates plain-English executive summaries, metric impact statements, and holding-level
action explanations whenever an investor compares or evolves portfolio versions.
"""

from __future__ import annotations

from typing import Any, Dict, List


def build_narrated_change_log(
    version_a: Dict[str, Any],
    version_b: Dict[str, Any],
    deltas: Dict[str, Any],
    holdings_comparison: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Constructs a human-readable narrated changelog describing what changed between
    `version_a` and `version_b` across holdings, risk/return metrics, and diversification.
    """
    va_num = version_a.get("version_number", 1)
    vb_num = version_b.get("version_number", 2)
    d_ret = float(deltas.get("delta_return_pct", 0.0) or 0.0)
    d_vol = float(deltas.get("delta_volatility_pct", 0.0) or 0.0)
    d_div = float(deltas.get("delta_diversification", 0.0) or 0.0)

    added: List[Dict[str, Any]] = []
    removed: List[Dict[str, Any]] = []
    increased: List[Dict[str, Any]] = []
    trimmed: List[Dict[str, Any]] = []
    unchanged: List[Dict[str, Any]] = []

    for h in holdings_comparison:
        status = h.get("status", "")
        delta_w = float(h.get("weight_delta", 0.0) or 0.0)
        if status == "added_in_b" or (float(h.get("weight_version_a", 0)) == 0 and float(h.get("weight_version_b", 0)) > 0):
            added.append(h)
        elif status == "removed_in_b" or (float(h.get("weight_version_b", 0)) == 0 and float(h.get("weight_version_a", 0)) > 0):
            removed.append(h)
        elif delta_w > 0.5:
            increased.append(h)
        elif delta_w < -0.5:
            trimmed.append(h)
        else:
            unchanged.append(h)

    headline_parts = [f"Transition v{va_num} -> v{vb_num}"]
    if added:
        headline_parts.append(f"+{len(added)} new position(s)")
    if removed:
        headline_parts.append(f"-{len(removed)} exited")
    if increased or trimmed:
        headline_parts.append(f"{len(increased) + len(trimmed)} weight adjustment(s)")
    headline = ": ".join([headline_parts[0], ", ".join(headline_parts[1:]) or "No material allocation changes"])

    metric_bullets: List[str] = []
    if abs(d_ret) >= 0.05:
        direction = "rose" if d_ret > 0 else "moderated"
        metric_bullets.append(f"Expected annualized return {direction} by {abs(d_ret):.2f}% ({float(version_a.get('expected_return_pct') or 0):.2f}% -> {float(version_b.get('expected_return_pct') or 0):.2f}%).")
    if abs(d_vol) >= 0.05:
        direction = "decreased (lower risk)" if d_vol < 0 else "increased"
        metric_bullets.append(f"Portfolio volatility {direction} by {abs(d_vol):.2f}% ({float(version_a.get('expected_volatility_pct') or 0):.2f}% -> {float(version_b.get('expected_volatility_pct') or 0):.2f}%).")
    if abs(d_div) >= 0.1:
        direction = "improved" if d_div > 0 else "narrowed"
        metric_bullets.append(f"HHI Diversification score {direction} by {d_div:+.1f} points ({float(version_a.get('diversification_score') or 0):.1f} -> {float(version_b.get('diversification_score') or 0):.1f}/100).")

    amt_a = float(version_a.get("investment_amount") or 0.0)
    amt_b = float(version_b.get("investment_amount") or 0.0)
    if abs(amt_b - amt_a) >= 1.0:
        metric_bullets.append(f"Capital base adjusted from ₹{amt_a:,.0f} to ₹{amt_b:,.0f} ({amt_b - amt_a:+,.0f}).")

    risk_a = (version_a.get("risk_category") or "").lower()
    risk_b = (version_b.get("risk_category") or "").lower()
    if risk_a and risk_b and risk_a != risk_b:
        metric_bullets.append(f"Risk posture shifted from {risk_a.replace('_', ' ').title()} to {risk_b.replace('_', ' ').title()}.")

    action_entries: List[Dict[str, str]] = []
    for h in added:
        action_entries.append({
            "action": "ADDED",
            "symbol": h["symbol"],
            "narrative": f"Added {h['symbol']} ({h.get('sector_name', 'Equity')}) at {float(h['weight_version_b']):.2f}% target weight ({h.get('shares_version_b', 0)} shares).",
        })
    for h in removed:
        action_entries.append({
            "action": "EXITED",
            "symbol": h["symbol"],
            "narrative": f"Exited {h['symbol']} (previously {float(h['weight_version_a']):.2f}% weight) to realign portfolio posture and concentration bounds.",
        })
    for h in increased:
        action_entries.append({
            "action": "INCREASED",
            "symbol": h["symbol"],
            "narrative": f"Increased {h['symbol']} weight from {float(h['weight_version_a']):.2f}% to {float(h['weight_version_b']):.2f}% ({float(h['weight_delta']):+.2f}%).",
        })
    for h in trimmed:
        action_entries.append({
            "action": "TRIMMED",
            "symbol": h["symbol"],
            "narrative": f"Trimmed {h['symbol']} weight from {float(h['weight_version_a']):.2f}% to {float(h['weight_version_b']):.2f}% ({float(h['weight_delta']):+.2f}%) for tighter concentration discipline.",
        })

    narrative_paragraphs: List[str] = [headline + "."]
    if action_entries:
        narrative_paragraphs.append(
            "Key position actions: " + " ".join(e["narrative"] for e in action_entries[:5])
        )
    if metric_bullets:
        narrative_paragraphs.append("Quantified portfolio impact: " + " ".join(metric_bullets))

    return {
        "headline": headline,
        "summary_text": " ".join(narrative_paragraphs),
        "counts": {
            "added": len(added),
            "removed": len(removed),
            "increased": len(increased),
            "trimmed": len(trimmed),
            "unchanged": len(unchanged),
        },
        "metric_impacts": metric_bullets,
        "position_actions": action_entries,
    }
