# Lucid — Security & Dependency Audit Report

**Audit Date:** 2026-12-30 (IST)  
**Scope:** Authentication & authorization, SSRF/XSS/CSV/PDF injection protections, secrets hygiene, Python `.venv` (`pip-audit`), and frontend `npm` (`npm audit`).

---

## 1. Authentication, Authorization & Isolation Controls

| Control | Implementation | Verification |
|---|---|---|
| **Fail-closed JWT auth** | `backend/auth/dependencies.py:53-112` (`get_current_user`) | Enforces HS256 JWT signature & expiry check plus `RevokedToken` logout blocklist. In `staging`, `production`, or any unrecognized `APP_ENV`, missing tokens return HTTP `401`. Only `development`/`dev`/`local` permits fallback to `DEMO_USER_ID`. |
| **Admin/Dev guard on ingestion routes** | `sync-prices`, `sync-pit-history`, `ingest`, `sync-universe` | Verified guarded by `require_admin_or_dev`; `scan-news-risks` guarded by `get_current_user`. |
| **Cross-user isolation** | `_get_owned_backtest` / portfolio ownership joins | Every backtest/portfolio query scopes by `current_user.user_id`. |
| **Auth retry hygiene (`FE-02`)** | `frontend/src/lib/api.ts` | Stopped blind fallback retry to `/auth/token` on HTTP `400/401/403/422/429`. |
| **Logout modal state isolation (`FE-05`)** | `frontend/src/app/page.tsx` | Added `key={jwtToken || "anon"}` on `<ProfileAuthModal>` and cleared assistant/explainability/error/modal states on logout so User A state cannot leak to User B. |
| **Protocol-safe API base (`FE-01`)** | `frontend/src/lib/api.ts` | `getApiBase()` now matches `window.location.protocol` instead of hardcoding `http://`. |

> **Deployment note:** Because `development` mode intentionally falls back to `DEMO_USER_ID` when no Bearer token is provided (confirmed live via `GET /api/v1/backtests/readiness` returning `200` locally), production/staging deployments **must** set `APP_ENV=production` (or `staging`) and a strong non-default `JWT_SECRET_KEY`.

---

## 2. Injection, SSRF & Secrets Controls

| Threat Vector | Status | Evidence |
|---|---|---|
| **XSS via external links (`javascript:` / `data:`)** | **Remediated (`FE-03`)** | Added `safeExternalHref()` in `frontend/src/lib/api.ts` allowing strictly `http:`/`https:`; applied to `HoldingsView.tsx`, `ExplainabilityView.tsx`, and `StockWhyModal.tsx`. |
| **ReportLab PDF XML markup injection / crash** | **Remediated (`BE-02`)** | Added `_xml_escape` (`xml.sax.saxutils.escape`) across interpolated strings in `backend/portfolio_engine/backtest_export.py`; verified with `<2024>`, `M&M`, `GVT&D`, and `<b>` test payload. |
| **CSV Formula Injection (`=`, `+`, `-`, `@`)** | **Remediated (`BE-08`)** | `sanitize_csv_cell` applied in `export_performance_csv` and `export_recommendations_csv`; regression test verifies `=cmd|' /C calc'!A0` exports as `'=cmd|...`. |
| **URL parameter injection / broken `&` symbols** | **Remediated (`FE-04`)** | `encodeURIComponent` added to `getMarketNews`, `analyzeExistingPortfolio`, and `fetchBenchmarkEvaluation`. |
| **SSRF in link verification** | **Verified Protected** | `backend/services/link_verification_service.py` blocks loopback, RFC1918 private, link-local, and reserved IPs. |
| **LLM prompt secret exposure** | **Verified Clean** | No database credentials, API keys, or internal secrets found sent in `backend/agent/` or `backend/portfolio_engine/` prompts. |

---

## 3. Dependency Vulnerability Scan Results (`2026-12-30`)

### Frontend (`npm audit`)
- **`0` vulnerabilities** across `441` audited packages.

### Backend (`.venv/bin/pip-audit --progress-spinner off`)
- **Baseline (pre-fix):** `10` vulnerabilities across `3` packages (`transformers 5.20.1`, `orjson 3.13.0`, `pillow 13.0.0`).
- **Fixed during audit:** Removed 21 corrupted `.dist-info` directories missing `METADATA` and cleanly upgraded `transformers` `5.20.1 → 5.27.1` (resolves **`CVE-2026-145808`**, fixed in `5.25.0+`).
- **Post-fix (`pip-audit`, exit 0):** **`9` advisory entries across `2` packages** (note `orjson`'s 4 CVEs are duplicated in the audit feed output):

| Package | Installed Version | Advisory IDs | Fix Available on PyPI? | Status |
|---|---|---|---|---|
| `transformers` | `5.27.1` (was `5.20.1`) | `CVE-2026-145808` | Yes (`5.25.0+`) | **Resolved** |
| `orjson` | `3.13.0` | `PYSEC-2026-4403`, `PYSEC-2026-4404`, `PYSEC-2026-4405`, `PYSEC-2026-4406` | **No** (PyPI latest is `3.13.0`) | **Mitigated / Upstream Blocked** — transitive only via `langgraph-sdk==0.4.8` & `langsmith==0.14.11`; zero direct imports; FastAPI uses `JSONResponse` (not `ORJSONResponse`) |
| `pillow` | `13.0.0` | `CVE-2026-137940` (`ImageMath` `INT32_MIN/-1`) | **No** (PyPI latest is `13.0.0`) | **Mitigated / Upstream Blocked** — transitive only via `reportlab==5.1.2` (`>=13.0.0`) & `pdfplumber==0.11.10`; zero `ImageMath` or image-upload endpoints; `PIL.Image.MAX_IMAGE_PIXELS = 25_000_000` enforced in `backend/main.py` |

### Transitive Metadata Warning
- `sentence-transformers 6.1.0` expects `huggingface-hub < 2.0.0`, while `huggingface-hub 2.8.0` is installed in `.venv`. Core imports (`transformers 5.27.1`, `numpy 2.6.0`, `pydantic 2.14.4`) pass cleanly; pin or align `huggingface-hub` if embedding features are enabled in production.
