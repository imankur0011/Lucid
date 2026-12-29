"""
Deterministic Portfolio Allocation Optimizer.
Uses scipy.optimize (SLSQP) to find risk-adjusted weights subject to hard individual and sector constraints.
Integrates with centralized policy configurations and guarantees that all fallback solutions
strictly satisfy both single-stock and sector exposure ceilings, returning explicit infeasibility otherwise.

Version: 2026.11-v1.0
Authoritative Date: 2026-11-04
"""

from typing import List, Dict, Any, Tuple, Optional
import numpy as np
from scipy.optimize import minimize

try:
    from backend.portfolio_engine.constraints import PortfolioConstraints
    from backend.portfolio_engine.factors import get_equity_factors
    from backend.portfolio_engine.policy import get_risk_profile_policy, POLICY_RULES, RISK_PROFILE_POLICIES
except ImportError:
    from portfolio_engine.constraints import PortfolioConstraints
    from portfolio_engine.factors import get_equity_factors
    from portfolio_engine.policy import get_risk_profile_policy, POLICY_RULES, RISK_PROFILE_POLICIES


RISK_CATEGORY_BENCHMARKS = {
    cat: {
        "target_return": b.target_return_pct,
        "max_stock_pct": b.max_single_stock_pct,
        "max_sector_pct": b.max_sector_pct,
        "risk_aversion": b.risk_aversion,
    }
    for cat, b in RISK_PROFILE_POLICIES.items()
}


def _sector_constrained_fallback(
    candidates: List[Dict[str, Any]],
    max_stock_frac: float,
    max_sector_frac: float,
) -> Tuple[bool, np.ndarray]:
    """
    Deterministically computes an equal/balanced allocation that strictly satisfies
    BOTH individual stock bounds (w_i <= max_stock_frac) AND sector limits (sum(w_s) <= max_sector_frac).
    Returns: (is_feasible, weights_array)
    """
    n = len(candidates)
    if n == 0:
        return False, np.array([])

    sectors: Dict[str, List[int]] = {}
    for idx, c in enumerate(candidates):
        sec = c.get("sector_name") or "General"
        sectors.setdefault(sec, []).append(idx)

    # Check minimum sector diversity: if 1 / len(sectors) > max_sector_frac, impossible
    if len(sectors) < int(np.ceil(1.0 / max_sector_frac)):
        return False, np.zeros(n)

    weights = np.zeros(n, dtype=float)
    remaining_sum = 1.0
    sector_sums = {sec: 0.0 for sec in sectors}

    # Iterative water-filling with sector caps
    rounds = 0
    while remaining_sum > 1e-6 and rounds < 100:
        rounds += 1
        # Find candidates whose stock weight < max_stock_frac and whose sector < max_sector_frac
        eligible_indices = []
        for idx, c in enumerate(candidates):
            sec = c.get("sector_name") or "General"
            if weights[idx] < (max_stock_frac - 1e-6) and sector_sums[sec] < (max_sector_frac - 1e-6):
                eligible_indices.append(idx)

        if not eligible_indices:
            # Cannot allocate remaining weight without violating a cap
            break

        delta_per_stock = remaining_sum / float(len(eligible_indices))
        # Clamp delta so no stock or sector exceeds limit
        max_possible_delta = delta_per_stock
        for idx in eligible_indices:
            sec = candidates[idx].get("sector_name") or "General"
            stock_room = max_stock_frac - weights[idx]
            sector_room = max_sector_frac - sector_sums[sec]
            max_possible_delta = min(max_possible_delta, stock_room, sector_room)

        if max_possible_delta < 1e-7:
            break

        for idx in eligible_indices:
            sec = candidates[idx].get("sector_name") or "General"
            weights[idx] += max_possible_delta
            sector_sums[sec] += max_possible_delta
            remaining_sum -= max_possible_delta

    if abs(remaining_sum) > 1e-4:
        return False, np.zeros(n)

    return True, weights


def optimize_portfolio_allocations(
    candidates: List[Dict[str, Any]],
    risk_category: str = "moderate",
    constraints: Optional[PortfolioConstraints] = None,
    db: Optional[Any] = None,
) -> Tuple[bool, List[Dict[str, Any]], str]:
    """
    Computes optimal allocation weights among eligible candidates.
    Solves Markowitz Mean-Variance Quadratic Utility in fractional decimal units:
        minimize 0.5 * risk_aversion * w.T @ Cov_dec @ w - Expected_Returns_dec.T @ w
        subject to:
            sum(w) = 1.0
            0 <= w_i <= max_stock_frac
            sum(w_sector) <= max_sector_frac
    """
    if not candidates:
        return False, [], "No eligible candidate securities available for optimization"

    profile_policy = get_risk_profile_policy(risk_category)
    c = constraints or PortfolioConstraints()
    n = len(candidates)
    if n < c.min_stocks_count:
        return False, [], f"Insufficient candidates ({n}) to satisfy minimum count of {c.min_stocks_count}"

    # Precedence rule: respect explicit constraints.max_single_stock_pct, while tightening to profile ceiling when feasible
    min_feasible_cap = 100.0 / n if n > 0 else 100.0
    effective_cap = max(profile_policy.max_single_stock_pct, min_feasible_cap)
    max_stock_pct = min(float(c.max_single_stock_pct), effective_cap)
    max_stock_frac = max_stock_pct / 100.0

    num_sectors = len(set(cand.get("sector_name") or "General" for cand in candidates))
    min_feasible_sector = 100.0 / num_sectors if num_sectors > 0 else 35.0
    effective_sector = max(profile_policy.max_sector_pct, min_feasible_sector)
    max_sector_pct = min(float(c.max_sector_pct), effective_sector)
    max_sector_frac = max_sector_pct / 100.0

    if n * max_stock_pct < 100.0 - 1e-4:
        return (
            False,
            [],
            f"Optimization infeasible: {n} candidates capped at {max_stock_pct:.2f}% can allocate at most {n * max_stock_pct:.2f}% (< 100%).",
        )
    if num_sectors * max_sector_pct < 100.0 - 1e-4:
        return (
            False,
            [],
            f"Optimization infeasible: {num_sectors} sector(s) capped at {max_sector_pct:.2f}% can allocate at most {num_sectors * max_sector_pct:.2f}% (< 100%).",
        )

    returns_pct_list = []
    volatilities_pct_list = []
    betas_list = []
    sectors_list = []

    for cand in candidates:
        sym = cand.get("symbol", "")
        factors = cand.get("fundamental_factors") or get_equity_factors(sym, db=db, allow_api_fetch=False)
        # Clamp alpha into [0.0, 1.0] so prompt keyword/rebalance lifts never fabricate >+3% excess expected return
        alpha = max(0.0, min(float(cand.get("alpha_score", 0.5)), 1.0))
        beta = float(factors["beta"]) if factors.get("beta") is not None else 1.0
        betas_list.append(beta)
        sec = cand.get("sector_name") or "General"
        sectors_list.append(sec)

        exp_ret = profile_policy.target_return_pct + (alpha - 0.5) * 6.0 + (beta - 1.0) * 1.5
        returns_pct_list.append(exp_ret)

        vol = max(9.0, min(10.0 + abs(beta) * 4.0, 22.0))
        volatilities_pct_list.append(vol)

    betas_arr = np.array(betas_list, dtype=float)

    returns_pct = np.array(returns_pct_list, dtype=float)
    returns_dec = returns_pct / 100.0

    volatilities_pct = np.array(volatilities_pct_list, dtype=float)
    volatilities_dec = volatilities_pct / 100.0

    corr = np.full((n, n), 0.20, dtype=float)
    for i in range(n):
        for j in range(n):
            if i != j and sectors_list[i] == sectors_list[j]:
                corr[i, j] = 0.50
    np.fill_diagonal(corr, 1.0)

    cov_dec = np.outer(volatilities_dec, volatilities_dec) * corr

    # Blend with empirical DB covariance when >= 20 overlapping days exist
    if db is not None:
        try:
            try:
                from backend.portfolio_engine.risk_metrics import _compute_empirical_moments
            except ImportError:
                from portfolio_engine.risk_metrics import _compute_empirical_moments
            emp = _compute_empirical_moments([cand.get("symbol", "") for cand in candidates], db)
            if emp is not None:
                emp_ret_pct, emp_cov_pct2 = emp
                emp_cov_dec = emp_cov_pct2 / (100.0 ** 2)
                # Shrinkage blend (50% empirical sample covariance + 50% structured prior)
                cov_dec = 0.5 * emp_cov_dec + 0.5 * cov_dec
                returns_dec = 0.5 * (emp_ret_pct / 100.0) + 0.5 * returns_dec
        except Exception:
            pass

    cov_dec += np.eye(n) * 1e-6

    risk_aversion = profile_policy.risk_aversion

    def objective(w_frac):
        """SLSQP objective returning risk-adjusted negative utility for candidate portfolio weights."""
        port_return = float(np.dot(w_frac, returns_dec))
        port_var = float(np.dot(w_frac.T, np.dot(cov_dec, w_frac)))
        return 0.5 * risk_aversion * port_var - port_return

    w0 = np.full(n, 1.0 / n)
    bounds = [(0.0, max_stock_frac) for _ in range(n)]

    scipy_constraints = [
        {"type": "eq", "fun": lambda w: np.sum(w) - 1.0}
    ]

    sectors: Dict[str, List[int]] = {}
    for idx, cand in enumerate(candidates):
        sec = cand.get("sector_name") or "General"
        sectors.setdefault(sec, []).append(idx)

    for sec_name, indices in sectors.items():
        scipy_constraints.append({
            "type": "ineq",
            "fun": lambda w, idxs=indices: max_sector_frac - np.sum(w[idxs]),
        })

    # Enforce policy max_portfolio_beta as an SLSQP inequality constraint when feasible on candidate pool
    max_beta_policy = float(profile_policy.max_portfolio_beta)
    beta_constraint_active = False
    beta_constraint_relaxed = False
    if len(betas_arr) == n and float(np.min(betas_arr)) <= max_beta_policy + 1e-4:
        # Check quick feasibility under current bounds (sort lowest betas up to 1.0)
        low_beta_order = np.argsort(betas_arr)
        rem_f = 1.0
        min_feasible_beta = 0.0
        sec_used: Dict[str, float] = {}
        for idx_b in low_beta_order:
            if rem_f <= 1e-9:
                break
            sb = sectors_list[idx_b]
            take = min(rem_f, max_stock_frac, max_sector_frac - sec_used.get(sb, 0.0))
            if take > 0:
                min_feasible_beta += take * float(betas_arr[idx_b])
                sec_used[sb] = sec_used.get(sb, 0.0) + take
                rem_f -= take
        if rem_f <= 1e-4 and min_feasible_beta <= max_beta_policy + 1e-4:
            scipy_constraints.append({
                "type": "ineq",
                "fun": lambda w, b=betas_arr, lim=max_beta_policy: lim - float(np.dot(w, b)),
            })
            beta_constraint_active = True
        else:
            beta_constraint_relaxed = True
    else:
        beta_constraint_relaxed = True

    res = minimize(
        objective,
        w0,
        method="SLSQP",
        bounds=bounds,
        constraints=scipy_constraints,
        options={"maxiter": 250, "ftol": 1e-7},
    )

    slsqp_sector_ok = all(
        float(np.sum(res.x[idxs])) <= (max_sector_frac + 1e-4)
        for idxs in sectors.values()
    )
    slsqp_beta_ok = (not beta_constraint_active) or (float(np.dot(res.x, betas_arr)) <= max_beta_policy + 1e-2)
    if (
        res.success
        and np.all(res.x >= -1e-6)
        and np.all(res.x <= (max_stock_frac + 1e-4))
        and abs(float(np.sum(res.x)) - 1.0) <= 1e-4
        and slsqp_sector_ok
        and slsqp_beta_ok
    ):
        w_res_frac = res.x
        convergence_mode = "SLSQP_OPTIMAL_CONVERGED"
    else:
        # Retry without beta constraint if beta alone blocked convergence (disclosed explicitly)
        fallback_done = False
        if beta_constraint_active:
            no_beta_cons = scipy_constraints[:-1]
            res2 = minimize(
                objective,
                w0,
                method="SLSQP",
                bounds=bounds,
                constraints=no_beta_cons,
                options={"maxiter": 250, "ftol": 1e-7},
            )
            if (
                res2.success
                and np.all(res2.x >= -1e-6)
                and np.all(res2.x <= (max_stock_frac + 1e-4))
                and abs(float(np.sum(res2.x)) - 1.0) <= 1e-4
                and all(float(np.sum(res2.x[idxs])) <= (max_sector_frac + 1e-4) for idxs in sectors.values())
            ):
                w_res_frac = res2.x
                beta_constraint_relaxed = True
                convergence_mode = "SLSQP_OPTIMAL_BETA_RELAXED"
                fallback_done = True
        if not fallback_done:
            # Constrained Fallback: Run sector-constrained water-filling
            fallback_ok, fallback_weights = _sector_constrained_fallback(candidates, max_stock_frac, max_sector_frac)
            if not fallback_ok:
                return False, [], f"Optimization infeasible: constraints (max_stock={max_stock_pct}%, max_sector={max_sector_pct}%) cannot be satisfied with provided candidates."
            w_res_frac = fallback_weights
            if beta_constraint_active and float(np.dot(w_res_frac, betas_arr)) > max_beta_policy + 1e-2:
                beta_constraint_relaxed = True
            convergence_mode = "SECTOR_CONSTRAINED_FALLBACK"

    w_res_pct = w_res_frac * 100.0

    # Clean tiny allocations (< 0.5% weight) ONLY while remaining pool still satisfies stock & sector caps
    threshold_pct = 0.5
    filtered_allocations = []
    for idx, cand in enumerate(candidates):
        weight = float(w_res_pct[idx])
        if weight >= threshold_pct:
            cand_copy = dict(cand)
            cand_copy["target_weight_pct"] = weight
            filtered_allocations.append(cand_copy)

    rem_secs = {a.get("sector_name") or "General" for a in filtered_allocations}
    pruned_feasible = (
        bool(filtered_allocations)
        and len(filtered_allocations) * max_stock_pct >= 100.0 - 1e-4
        and len(rem_secs) * max_sector_pct >= 100.0 - 1e-4
    )
    if not pruned_feasible:
        filtered_allocations = [
            dict(cand, target_weight_pct=float(w_res_pct[idx]))
            for idx, cand in enumerate(candidates)
            if float(w_res_pct[idx]) > 1e-6
        ]
    if not filtered_allocations:
        filtered_allocations = [
            dict(cand, target_weight_pct=float(w_res_pct[idx]))
            for idx, cand in enumerate(candidates)
        ]

    # Iterative projection onto simplex with bounds [0.0, max_stock_pct] and sector caps
    weights = np.array([a["target_weight_pct"] for a in filtered_allocations], dtype=float)
    cap = float(max_stock_pct)
    sector_cap = float(max_sector_pct)
    target_sum = 100.0

    sec_names = [a.get("sector_name") or "General" for a in filtered_allocations]
    unique_secs = list(set(sec_names))

    for _ in range(100):
        weights = np.clip(weights, 0.0, cap)
        # Enforce sector caps iteratively
        for s in unique_secs:
            s_mask = np.array([name == s for name in sec_names], dtype=bool)
            s_sum = float(np.sum(weights[s_mask]))
            if s_sum > sector_cap:
                weights[s_mask] *= (sector_cap / s_sum)

        current_sum = float(np.sum(weights))
        deficit = target_sum - current_sum
        if abs(deficit) < 1e-7:
            break
        if deficit > 0:
            free_mask = np.zeros(len(weights), dtype=bool)
            for idx in range(len(weights)):
                s = sec_names[idx]
                s_mask = np.array([name == s for name in sec_names], dtype=bool)
                s_sum = float(np.sum(weights[s_mask]))
                if weights[idx] < (cap - 1e-4) and s_sum < (sector_cap - 1e-4):
                    free_mask[idx] = True
            if not np.any(free_mask):
                break
            weights[free_mask] += deficit / float(np.sum(free_mask))
        else:
            free_mask = weights > 1e-6
            if not np.any(free_mask):
                break
            weights[free_mask] += deficit / float(np.sum(free_mask))

    weights = np.clip(weights, 0.0, cap)
    rounded = np.round(weights, 4)
    diff = round(100.0 - float(np.sum(rounded)), 4)
    if abs(diff) > 0:
        if diff > 0:
            # Distribute positive residual ONLY into holdings with slack under BOTH stock and sector caps
            rem = diff
            for i in range(len(rounded)):
                if rem <= 0:
                    break
                s = sec_names[i]
                s_sum = sum(rounded[j] for j, name in enumerate(sec_names) if name == s)
                room = min(cap - rounded[i], sector_cap - s_sum)
                if room > 1e-6:
                    add_amt = round(min(rem, room), 4)
                    rounded[i] = round(rounded[i] + add_amt, 4)
                    rem = round(rem - add_amt, 4)
        else:
            rem = diff
            for i in range(len(rounded)):
                if rem >= 0:
                    break
                if rounded[i] > 1e-6:
                    sub_amt = round(min(abs(rem), rounded[i]), 4)
                    rounded[i] = round(rounded[i] - sub_amt, 4)
                    rem = round(rem + sub_amt, 4)

    beta_status = (
        "RELAXED_POOL_INFEASIBLE"
        if beta_constraint_relaxed
        else ("ENFORCED" if beta_constraint_active else "UNCONSTRAINED")
    )
    for idx, a in enumerate(filtered_allocations):
        a["target_weight_pct"] = float(rounded[idx])
        a["optimization_provenance"] = convergence_mode
        a["beta_constraint_status"] = beta_status
        a["max_portfolio_beta_policy"] = max_beta_policy

    # Final post-optimization validation aligned with PortfolioConstraints.tolerance_pct
    tol = float(c.tolerance_pct)
    total_w_final = sum(a["target_weight_pct"] for a in filtered_allocations)
    if abs(total_w_final - 100.0) > max(tol, 0.01):
        return False, [], f"Post-optimization check failed: total weight {total_w_final:.4f}% deviates from 100%"

    sector_sums_final: Dict[str, float] = {}
    for a in filtered_allocations:
        s = a.get("sector_name") or "General"
        sector_sums_final[s] = sector_sums_final.get(s, 0.0) + a["target_weight_pct"]
        if a["target_weight_pct"] > (max_stock_pct + tol):
            return False, [], f"Post-optimization check failed: {a.get('symbol')} weight {a['target_weight_pct']}% exceeds cap of {max_stock_pct}%"

    for s_name, s_sum in sector_sums_final.items():
        if s_sum > (max_sector_pct + tol):
            return False, [], f"Post-optimization check failed: sector {s_name} weight {s_sum:.2f}% exceeds sector cap of {max_sector_pct}%"

    return True, filtered_allocations, f"Optimization succeeded via {convergence_mode}"
