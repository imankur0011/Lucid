# Lucid — Function and File Index

> Auto-generated directly from Python AST and TypeScript/JavaScript source declarations (excluding test files, which are documented in place). Callers are resolved statically across production code only; dynamic, HTTP, React-event, or external invocations are marked `not statically determined`.

- **Backend / Scripts / Broker symbols indexed:** 889
- **Frontend / Broker JS / Utility JS symbols indexed:** 335

## 1. Backend, Broker, Database & Script Symbols

| File | Function / Class | Responsibility | Called by |
|---|---|---|---|
| `backend/agent/graph.py` | `create_portfolio_graph()` | Builds and compiles the multi-agent LangGraph workflow with request-scoped DB session injection. | `backend/api/v1/portfolios.py`, `scripts/build_api_diagrams.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `get_llm()` | Returns ChatGoogleGenerativeAI instance if API key is provided and circuit breaker/user quota permit, else None. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/agent/nodes.py` | `_invoke_governed_llm()` | Shared governed LLM invocation helper across specialist nodes. | not statically determined |
| `backend/agent/nodes.py` | `manager_node()` | 1. | `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `suitability_check_node()` | 2. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `macro_analyst_node()` | 3. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `market_analyst_node()` | 4. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `fundamental_analyst_node()` | 5. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `news_analyst_node()` | 6. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `analyst_node()` | 7. | `scripts/build_agent_architecture_doc.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `critic_node()` | 8. | `scripts/build_agent_architecture_doc.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `strategist_rework_node()` | 9. | `scripts/build_agent_architecture_doc.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `deterministic_optimizer_node()` | 10. | `backend/agent/graph.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `critic_final_validation_node()` | 11. | `scripts/build_agent_architecture_doc.py` |
| `backend/agent/nodes.py` | `moderator_explanation_node()` | 12. | `scripts/build_agent_architecture_doc.py`, `scripts/build_lld_document.py` |
| `backend/agent/nodes.py` | `_make_json_safe()` | Recursively converts datetimes, dates, UUIDs, and Decimals into JSON-serializable primitives. | not statically determined |
| `backend/agent/nodes.py` | `_ensure_default_strategy_version()` | Concurrency-safe retrieval or idempotent creation of the default StrategyVersion. | not statically determined |
| `backend/agent/nodes.py` | `persistence_node()` | 13. | `backend/agent/graph.py`, `scripts/build_agent_architecture_doc.py`, `scripts/build_api_diagrams.py` |
| `backend/agent/prompts.py` | class `PromptSpec` | No description | not statically determined |
| `backend/agent/prompts.py` | `PromptSpec.prompt_hash()` | Return a 16-char SHA-256 prefix of the system prompt for audit traceability. | not statically determined |
| `backend/agent/prompts.py` | `PromptSpec.metadata()` | Return prompt identity, version, hash, component, and technique tags for logging. | `backend/agent/nodes.py`, `backend/market_data/exchange_universe_sync.py`, `backend/market_data/index_history_service.py` |
| `backend/agent/prompts.py` | `escape_untrusted_text()` | Wraps untrusted user or external feed content in XML delimiter tags while neutralizing any matching closing/opening tags inside the payload ... | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/agent/prompts.py` | `sanitize_guarantee_claims()` | Removes or softens unsupported return-guarantee phrasing in free-text LLM replies. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py` |
| `backend/agent/prompts.py` | `get_prompt_spec()` | Look up a registered versioned prompt spec by key, raising KeyError if unknown. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/agent/prompts.py` | `list_prompt_metadata()` | Return metadata and schema documentation for every prompt in PROMPT_REGISTRY. | not statically determined |
| `backend/agent/schemas.py` | class `StrictModel` | Base model enforcing strict schema adherence with zero arbitrary extra fields. | not statically determined |
| `backend/agent/schemas.py` | class `AgentOutputBase` | Standardized metadata envelope shared by every specialist agent output. | not statically determined |
| `backend/agent/schemas.py` | class `EvidenceItem` | Rigorous traceable evidence record connecting financial findings to verified sources. | `backend/agent/tools.py`, `backend/models/portfolio.py` |
| `backend/agent/schemas.py` | class `MetricObservation` | Contextual observation of a financial parameter with benchmark and portfolio implications. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `AgentFinding` | Structured conclusion or alert surfaced by an agent during deliberation. | `backend/agent/nodes.py`, `backend/agent/prompts.py`, `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `PolicyConstraint` | Explicit deterministic constraint derived from SEBI regulations, exchange rules, or house policies. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `AgentMessage` | Structured message protocol for auditable inter-agent communication. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `SuitabilityOutput` | Evaluates whether the proposed strategy matches investor capacity, willingness, and horizon. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `MacroIndicatorAssessment` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `SectorMacroImpact` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `MacroAnalystOutput` | Assesses Indian macro regime, RBI repo rate, CPI inflation, GDP, and sector tailwinds. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `MarketIndicatorAssessment` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `SectorMarketAssessment` | No description | not statically determined |
| `backend/agent/schemas.py` | class `MarketAnalystOutput` | Assesses market breadth, volatility dispersion, and sector performance relative to NIFTY 50. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `CompanyFundamentalAssessment` | Industry-aware fundamental audit for an individual company. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `FundamentalAnalystOutput` | Detailed company-level and industry-aware fundamental research. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `NewsEventAssessment` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `NewsAnalystOutput` | Corporate announcements, regulatory filings, auditor notes, and sentiment. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `PortfolioCandidate` | Candidate security selected by Strategist with assigned portfolio role. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `StrategistOutput` | Converts specialist research into an overarching portfolio strategy theme and candidate roles. | `backend/agent/nodes.py`, `backend/models/schemas.py` |
| `backend/agent/schemas.py` | class `CriticObjection` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `ReworkRequest` | No description | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `CriticOutput` | Independent audit with explicit verdict states and issue-specific rework directives. | `backend/agent/tools.py`, `backend/models/schemas.py` |
| `backend/agent/schemas.py` | `CriticOutput.verdict_status()` | Expose the critic verdict `decision` under the legacy `verdict_status` alias. | not statically determined |
| `backend/agent/schemas.py` | `CriticOutput.approved()` | Expose `can_proceed` as a boolean alias indicating whether the proposal passed audit. | not statically determined |
| `backend/agent/schemas.py` | class `ConstraintValidation` | No description | not statically determined |
| `backend/agent/schemas.py` | class `OptimizedPosition` | Mathematically determined position with whole shares, amount, and reference price. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `OptimizerOutput` | Deterministic SLSQP optimization and integer share results. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `ParameterExplanation` | Two-level explanation model for every financial parameter: Level 1: Concise plain-English summary visible by default. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `PositionExplanation` | Comprehensive stock-specific explanation covering selection, allocation math, and risks. | `backend/agent/nodes.py` |
| `backend/agent/schemas.py` | class `ModeratorOutput` | Consolidates validated agent findings into transparent user-facing recommendations. | `backend/agent/nodes.py`, `backend/models/schemas.py` |
| `backend/agent/schemas.py` | class `CriticVerdictStatus` | No description | not statically determined |
| `backend/agent/schemas.py` | class `DataQualityStatus` | No description | not statically determined |
| `backend/agent/schemas.py` | class `ReportingBasis` | No description | not statically determined |
| `backend/agent/schemas.py` | class `MetricEvidenceRecord` | Legacy compatibility audit record. | `backend/agent/tools.py` |
| `backend/agent/schemas.py` | class `MacroAnalysisOutput` | Legacy compatibility schema for Macro Analyst. | not statically determined |
| `backend/agent/schemas.py` | class `MarketAnalysisOutput` | Legacy compatibility schema for Market Analyst. | not statically determined |
| `backend/agent/schemas.py` | class `NewsAnalysisOutput` | Legacy compatibility schema for News Analyst. | not statically determined |
| `backend/agent/schemas.py` | class `StrategistProposalOutput` | Legacy compatibility schema for Lead Strategist. | not statically determined |
| `backend/agent/schemas.py` | class `CriticEvaluationOutput` | Legacy compatibility schema for Risk Critic. | not statically determined |
| `backend/agent/state.py` | class `PortfolioAgentState` | No description | not statically determined |
| `backend/agent/tools.py` | `suitability_assessment_tool()` | Evaluates investor suitability, risk capacity vs willingness, and sets explicit PolicyConstraints. | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `macro_data_tool()` | Retrieves and computes Indian macroeconomic climate: RBI Repo Rate, CPI Inflation, GDP Growth, 10Y G-Sec Yield Real policy rate (Repo - CPI)... | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `market_technical_tool()` | Evaluates market technicals, valuation multiples, volatility dispersion, and breadth. | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `fundamental_research_tool()` | Performs detailed, industry-aware fundamental equity research: Banks/Financials: Evaluated on CASA, NPA, and Tier-1 Capital (D/E marked N/A)... | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `news_filings_audit_tool()` | Inspects exchange disclosures, corporate filings, auditor remarks, and sentiment. | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `factor_ranking_tool()` | Ranks candidate universe dynamically using multi-criteria factor loadings. | not statically determined |
| `backend/agent/tools.py` | `critic_fiduciary_audit_tool()` | Rigorous independent risk critic: Never defaults to boolean approval Evaluates explicit verdict states: APPROVED, REWORK_REQUIRED, BLOCKED_V... | `backend/agent/nodes.py` |
| `backend/agent/tools.py` | `critic_final_validation_tool()` | Post-Optimizer Critic Validation: Independently audits the final mathematical output of the SLSQP optimizer and integer share allocation: Ve... | `backend/agent/nodes.py` |
| `backend/alembic/env.py` | `run_migrations_offline()` | Run migrations in 'offline' mode. | not statically determined |
| `backend/alembic/env.py` | `run_migrations_online()` | Run migrations in 'online' mode. | not statically determined |
| `backend/alembic/versions/429fa263363c_initial_portfolio_schema.py` | `upgrade()` | Upgrade schema: executes the authoritative DDL scripts to create all 59 tables. | pytest / CLI / runtime |
| `backend/alembic/versions/429fa263363c_initial_portfolio_schema.py` | `downgrade()` | Downgrade schema: drops all tables in reverse dependency order. | pytest / CLI / runtime |
| `backend/alembic/versions/9a4f8b2c1d0e_add_missing_performance_indexes.py` | `upgrade()` | Create missing production query indexes idempotently. | pytest / CLI / runtime |
| `backend/alembic/versions/9a4f8b2c1d0e_add_missing_performance_indexes.py` | `downgrade()` | Drop the five performance indexes added for listings, verification codes, prices, and revoked tokens. | pytest / CLI / runtime |
| `backend/alembic/versions/9c2d4e6f8a1b_add_portfolio_backtesting_tables.py` | `upgrade()` | Create backtesting tables and indexes for benchmarks, corporate actions, runs, equity curves, trades, and contributions. | pytest / CLI / runtime |
| `backend/alembic/versions/9c2d4e6f8a1b_add_portfolio_backtesting_tables.py` | `downgrade()` | Drop the six backtesting tables and their associated indexes in reverse dependency order. | pytest / CLI / runtime |
| `backend/alembic/versions/b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py` | `upgrade()` | Create historical fee schedule persistence and extend backtest run/trade cost fields. | pytest / CLI / runtime |
| `backend/alembic/versions/b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py` | `downgrade()` | Revert historical fee schedules and backtest cost columns. | pytest / CLI / runtime |
| `backend/alembic/versions/c2e5f9a3d1b7_add_mode_b_pit_history_and_style_benchmarks.py` | `upgrade()` | Add Mode B point-in-time index constituent history, style benchmarks, and historical regime persistence. | pytest / CLI / runtime |
| `backend/alembic/versions/c2e5f9a3d1b7_add_mode_b_pit_history_and_style_benchmarks.py` | `downgrade()` | Revert Mode B point-in-time index constituent history, style benchmarks, and historical regime columns. | pytest / CLI / runtime |
| `backend/alembic/versions/d3f7a1b9e2c4_add_investor_profile_drafts_table.py` | `upgrade()` | Create investor_profile_drafts for stateless replacement/continuation extraction tracking. | pytest / CLI / runtime |
| `backend/alembic/versions/d3f7a1b9e2c4_add_investor_profile_drafts_table.py` | `downgrade()` | Drop investor_profile_drafts table. | pytest / CLI / runtime |
| `backend/api/v1/auth.py` | `hash_password()` | Hashes password using canonical Argon2id with secure salt and memory parameters. | `database/seed_reference_data.py`, `scripts/init_database.py`, `scripts/validate_documentation.py` |
| `backend/api/v1/auth.py` | `verify_password()` | Verifies plaintext password against stored Argon2id hash (with legacy bcrypt fallback). | `backend/services/account_deletion_service.py`, `scripts/build_api_diagrams.py`, `scripts/validate_documentation.py` |
| `backend/api/v1/auth.py` | class `TokenRequest` | No description | not statically determined |
| `backend/api/v1/auth.py` | class `TokenResponse` | No description | not statically determined |
| `backend/api/v1/auth.py` | `issue_token()` | Issues a cryptographically signed JWT access token. | not statically determined |
| `backend/api/v1/auth.py` | `register_user()` | Explicit registration endpoint that records email, password and issues token. | `scripts/build_lld_document.py` |
| `backend/api/v1/auth.py` | `request_verification()` | 4.3 Generates an unforgeable 6-digit OTP for email or mobile verification. | not statically determined |
| `backend/api/v1/auth.py` | `verify_code()` | 4.3 Verifies the OTP code for email or mobile. | not statically determined |
| `backend/api/v1/auth.py` | `forgot_password()` | 4.4 Initiates password recovery by sending a 6-digit reset code to user's registered email. | not statically determined |
| `backend/api/v1/auth.py` | `reset_password()` | 4.4 Completes password reset by verifying reset OTP and saving new bcrypt password hash. | not statically determined |
| `backend/api/v1/auth.py` | `change_password()` | Update password for the currently authenticated user. | not statically determined |
| `backend/api/v1/auth.py` | `logout()` | 4.4 Revokes the active JWT access token, blacklists its hash in PostgreSQL, and terminates the user's active session. | `scripts/build_api_diagrams.py` |
| `backend/api/v1/auth.py` | `get_current_user_profile()` | Get current authenticated user profile and account status. | not statically determined |
| `backend/api/v1/auth.py` | class `DeleteAccountPayload` | No description | not statically determined |
| `backend/api/v1/auth.py` | `export_my_data()` | Exports all stored account and portfolio data for the authenticated user. | not statically determined |
| `backend/api/v1/auth.py` | `delete_my_account()` | Permanently deletes the authenticated user's Lucid account and all associated data. | not statically determined |
| `backend/api/v1/backtests.py` | `_ensure_backtesting_enabled()` | Raise HTTP 503 when the backtesting module is turned off in server configuration. | not statically determined |
| `backend/api/v1/backtests.py` | `_get_owned_backtest()` | Fetch a backtest run owned by `current_user`, raising HTTP 404 if missing or unauthorized. | not statically determined |
| `backend/api/v1/backtests.py` | `_ensure_completed()` | Raise HTTP 409 if the backtest is still running or HTTP 422 if it ended without completing. | not statically determined |
| `backend/api/v1/backtests.py` | class `BacktestHoldingInput` | No description | not statically determined |
| `backend/api/v1/backtests.py` | class `ValidateImportRequest` | No description | not statically determined |
| `backend/api/v1/backtests.py` | class `BacktestPreflightRequest` | No description | not statically determined |
| `backend/api/v1/backtests.py` | class `CreateBacktestRequest` | No description | not statically determined |
| `backend/api/v1/backtests.py` | `_resolve_dates_from_inputs()` | Resolve a preset or custom start/end dates into a validated date window, raising HTTP 422 on invalid input. | not statically determined |
| `backend/api/v1/backtests.py` | `_load_owned_portfolio_holdings()` | Load an owned portfolio and target (or latest) version with its holdings for backtesting. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_metadata()` | Returns dynamic rolling 5-year IST bounds, broker plans, Mode A/B flags, and disclosures. | not statically determined |
| `backend/api/v1/backtests.py` | `list_backtest_import_sources()` | Returns all portfolios and historical versions owned by the user for one-click backtest import. | not statically determined |
| `backend/api/v1/backtests.py` | `download_backtest_csv_template()` | Returns downloadable CSV template for portfolio backtest import. | not statically determined |
| `backend/api/v1/backtests.py` | `validate_backtest_import()` | Validates manually entered securities and weights dynamically against NSE/BSE universe. | not statically determined |
| `backend/api/v1/backtests.py` | `import_backtest_csv()` | Parses and strictly validates CSV file containing symbols, exchanges, ISINs, and optional weights. | not statically determined |
| `backend/api/v1/backtests.py` | `backtest_preflight_check()` | Checks date validation, Mode A/B eligibility, security history completeness, and TRI availability before execution. | not statically determined |
| `backend/api/v1/backtests.py` | `create_and_run_backtest()` | Creates a persisted BacktestRun and executes simulation cleanly without blocking FastAPI's event loop. | not statically determined |
| `backend/api/v1/backtests.py` | `list_backtests()` | Lists all persisted backtest runs owned by the authenticated user. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_status()` | Returns backtest configuration, live lifecycle status, and high-level metadata. | not statically determined |
| `backend/api/v1/backtests.py` | `_enrich_legacy_allocation_snapshots()` | Backfills Day-0 share/cost metrics and actions from persisted trades on legacy runs. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_results()` | Returns full persisted performance metrics, benchmark comparisons, periodic returns, and disclosures. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_equity_curve()` | Returns normalized daily equity and drawdown curves across Lucid, Nifty 50 TRI, and Nifty 500 TRI. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_trades()` | Returns simulated initial, rebalancing, and dividend trade ledger for an owned completed backtest. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_contributions()` | Returns stock-level and sector-level return attribution. | not statically determined |
| `backend/api/v1/backtests.py` | `get_backtest_data_quality()` | Returns data provenance, methodology assumptions, warnings, and disclosures. | not statically determined |
| `backend/api/v1/backtests.py` | `export_backtest_report()` | Exports consistent PDF report or sanitized CSV files strictly from stored DB results. | not statically determined |
| `backend/api/v1/backtests.py` | `cancel_backtest_run()` | Cancels an active queued/running backtest job safely. | not statically determined |
| `backend/api/v1/backtests.py` | `delete_backtest_run()` | Deletes a saved backtest run without affecting underlying portfolios or market data. | not statically determined |
| `backend/api/v1/diagnosis.py` | class `HoldingInput` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `ExistingPortfolioCreate` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `ParsedHoldingPreview` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `InvalidRowError` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `PortfolioImportPreviewResponse` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `ParseTextRequest` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `RebalanceSuggestionRead` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `CurrentHoldingDetail` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | class `DiagnosisDetailRead` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | `resolve_listing_and_price()` | Normalizes symbol or ISIN, strips broker/exchange artifacts, and retrieves active listing and closing price. | not statically determined |
| `backend/api/v1/diagnosis.py` | `_append_resolved_holding()` | Resolves a parsed holding row against DB universe and appends preview/error item. | not statically determined |
| `backend/api/v1/diagnosis.py` | `download_csv_template()` | Returns a downloadable CSV template with standard column headers for holdings import. | not statically determined |
| `backend/api/v1/diagnosis.py` | `upload_holdings_csv()` | Genuine CSV import workflow (FR-B01 & Part B). | `scripts/build_lld_document.py` |
| `backend/api/v1/diagnosis.py` | `upload_cas_pdf()` | Demat CAS PDF Statement Parser & Holdings Import (FR-C10). | not statically determined |
| `backend/api/v1/diagnosis.py` | `parse_holdings_text()` | Parses copy-pasted spreadsheet or natural text holdings (comma, tab, or colon separated). | not statically determined |
| `backend/api/v1/diagnosis.py` | `create_existing_portfolio()` | Register an existing portfolio and its current holdings. | not statically determined |
| `backend/api/v1/diagnosis.py` | `list_existing_portfolios()` | List existing registered portfolios for the authenticated investor. | not statically determined |
| `backend/api/v1/diagnosis.py` | `delete_imported_portfolio()` | Permanently deletes an imported/diagnosed portfolio and all its holdings, diagnoses, and rebalance suggestions. | not statically determined |
| `backend/api/v1/diagnosis.py` | `analyze_and_rebalance_portfolio()` | Analyzes an existing portfolio and returns concentration diagnosis and whole-share rebalance preview. | not statically determined |
| `backend/api/v1/diagnosis.py` | class `DiagnosisChatRequest` | No description | not statically determined |
| `backend/api/v1/diagnosis.py` | `get_diagnosis_explanation()` | Returns the comprehensive 7-part AI Copilot explanation for an imported portfolio's diagnostic findings and whole-share rebalancing proposal... | not statically determined |
| `backend/api/v1/diagnosis.py` | `chat_diagnosis()` | Context-aware interactive AI Copilot conversation for an imported portfolio's rebalancing proposals, stock trims, sector risks, and market c... | `scripts/build_api_diagrams.py` |
| `backend/api/v1/goals.py` | `list_goals()` | Retrieve all financial goals for the authenticated investor. | not statically determined |
| `backend/api/v1/goals.py` | `create_goal()` | Create a new financial goal for the authenticated investor. | not statically determined |
| `backend/api/v1/goals.py` | `update_goal()` | Update an existing goal owned by the authenticated investor. | not statically determined |
| `backend/api/v1/goals.py` | `delete_goal()` | Delete or archive a financial goal owned by the authenticated investor. | not statically determined |
| `backend/api/v1/links.py` | `verify_external_url()` | Verify reachability, HTTP status code, redirect path, and soft-404 status of any URL. | not statically determined |
| `backend/api/v1/links.py` | `get_equity_filings()` | Retrieve verified exchange filing URLs (NSE corporate filings, BSE corporate announcements, IR portal) for any Indian equity. | not statically determined |
| `backend/api/v1/links.py` | `get_regulatory_portals()` | Returns official, verified Indian regulatory and grievance redressal portals. | not statically determined |
| `backend/api/v1/links.py` | `get_system_link_audit()` | Returns comprehensive inventory of all system-governed external links across regulatory bodies, exchanges, and the top-tier equity universe. | not statically determined |
| `backend/api/v1/market_data.py` | `require_admin_or_dev()` | Restricts access in non-development environments to explicitly authorized administrators. | not statically determined |
| `backend/api/v1/market_data.py` | `market_data_health()` | Evaluates market data provider connectivity, quote latency, freshness, and returns provider inventory status plus live IST regime metadata. | not statically determined |
| `backend/api/v1/market_data.py` | `_run_background_universe_sync()` | Open an isolated DB session and execute a market-data sync cycle in a FastAPI background task. | not statically determined |
| `backend/api/v1/market_data.py` | `market_data_sync_status()` | Returns automated NSE/BSE market-data sync scheduler telemetry and latest run status. | not statically determined |
| `backend/api/v1/market_data.py` | `trigger_price_sync()` | Triggers an hourly/EOD NSE & BSE batch market-price sync into PostgreSQL `market_prices`. | not statically determined |
| `backend/api/v1/market_data.py` | `trigger_pit_archive_sync()` | Synchronizes Mode B Point-in-Time historical archives into PostgreSQL: historical index reconstitutions, ^INDIAVIX + ^NSEI regime history, c... | not statically determined |
| `backend/api/v1/market_data.py` | class `IngestRequest` | No description | not statically determined |
| `backend/api/v1/market_data.py` | `trigger_ingestion()` | Trigger an idempotent ingestion job for a stock symbol. | not statically determined |
| `backend/api/v1/market_data.py` | `list_ingestion_runs()` | List recent data ingestion pipeline runs. | not statically determined |
| `backend/api/v1/market_data.py` | `get_symbol_prices()` | Retrieve historical market prices for an exchange symbol. | not statically determined |
| `backend/api/v1/market_data.py` | `get_market_regime()` | 6.11 Evaluates live market regime (CALM, MODERATE, VOLATILE, EXTREME) using India VIX and realized equity volatility to guide portfolio risk... | not statically determined |
| `backend/api/v1/market_data.py` | `get_regime_historical_context()` | FR-D02 Regime-Aware Context: Maps active India VIX & Nifty 50 trend to historical Indian crisis episodes (2008 GFC, 2013 Taper Tantrum, 2016... | not statically determined |
| `backend/api/v1/market_data.py` | `get_macro_indicators()` | 6.5 Retrieves key Indian macroeconomic indicators (RBI Repo Rate, CPI Inflation, GDP Growth, 10Y Sovereign Yield, India VIX) from the databa... | not statically determined |
| `backend/api/v1/market_data.py` | `get_market_news()` | 6.4 Retrieves structured market news articles with sentiment scores and security links. | not statically determined |
| `backend/api/v1/market_data.py` | `get_corporate_news_risk_alerts()` | FR-D08 Corporate Scandal, SEBI Enforcement & Credit Risk Radar. | not statically determined |
| `backend/api/v1/market_data.py` | `scan_portfolio_news_risks()` | FR-D08 Triggers an on-demand corporate risk & governance scan, dispatching in-app notifications if CRITICAL/HIGH risk flags affect the inves... | not statically determined |
| `backend/api/v1/market_data.py` | `get_market_universe_stats()` | Returns live statistics on the active listed securities universe, including sector distribution, active listings count, and price freshness. | not statically determined |
| `backend/api/v1/market_data.py` | `sync_exchange_universe()` | Trigger live synchronization with official National Stock Exchange (NSE) archives: 'full': Synchronizes all 2,630+ active listed equity secu... | not statically determined |
| `backend/api/v1/market_data.py` | `reconcile_exchange_universe()` | Performs live architectural reconciliation between PostgreSQL security master and official NSE & BSE exchange archives, reporting coverage a... | not statically determined |
| `backend/api/v1/market_data.py` | class `TextExpressionRequest` | No description | not statically determined |
| `backend/api/v1/market_data.py` | `search_securities()` | Dynamically searches and resolves companies, NSE/BSE tickers, and ISINs. | not statically determined |
| `backend/api/v1/market_data.py` | `resolve_text_entities()` | Extracts all company and security mentions from freeform natural language text. | not statically determined |
| `backend/api/v1/market_data.py` | `parse_financial_expression()` | Parses complex natural language financial expressions into structured values. | not statically determined |
| `backend/api/v1/notifications.py` | class `NotificationResponse` | No description | not statically determined |
| `backend/api/v1/notifications.py` | class `UnreadCountResponse` | No description | not statically determined |
| `backend/api/v1/notifications.py` | `get_notifications()` | Retrieves in-app notifications scoped strictly to the authenticated user. | not statically determined |
| `backend/api/v1/notifications.py` | `get_unread_count()` | Returns the total number of unread alerts for the active user badge. | `backend/services/notification_service.py` |
| `backend/api/v1/notifications.py` | `mark_notification_read()` | Marks a single alert as read. | not statically determined |
| `backend/api/v1/notifications.py` | `mark_all_notifications_read()` | Marks all unread alerts for the user as read. | not statically determined |
| `backend/api/v1/notifications.py` | `dismiss_notification()` | Dismisses an alert (removes it from the active inbox). | `backend/services/notification_service.py` |
| `backend/api/v1/portfolios.py` | `evaluate_portfolio_benchmark()` | Evaluates the deterministic SLSQP optimizer against defined baselines: 1. | not statically determined |
| `backend/api/v1/portfolios.py` | `create_portfolio_generation_request()` | Initiates an end-to-end portfolio generation run via the LangGraph workflow. | `scripts/build_lld_document.py` |
| `backend/api/v1/portfolios.py` | `get_generation_request()` | Check portfolio generation request status and error details. | not statically determined |
| `backend/api/v1/portfolios.py` | `list_portfolios()` | List all portfolios owned by the authenticated investor with latest version summaries. | not statically determined |
| `backend/api/v1/portfolios.py` | class `BatchDeletePortfoliosRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `batch_delete_portfolios()` | Permanently deletes selected portfolios belonging to the authenticated user. | not statically determined |
| `backend/api/v1/portfolios.py` | `delete_all_portfolios()` | Permanently deletes ALL portfolios belonging to the authenticated user without closing their account, removing goals, or altering credential... | not statically determined |
| `backend/api/v1/portfolios.py` | `delete_portfolio()` | Permanently deletes an individual portfolio and its versions, holdings, decisions, validation runs, explanations, and scenario simulations. | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_version()` | Retrieve full details of a specific portfolio version including holdings, validation, and explanations. | not statically determined |
| `backend/api/v1/portfolios.py` | `list_portfolio_versions()` | Retrieve full details of all versions of a specific portfolio. | not statically determined |
| `backend/api/v1/portfolios.py` | `run_portfolio_scenario()` | Executes a deterministic what-if or stress test scenario on the latest portfolio version. | not statically determined |
| `backend/api/v1/portfolios.py` | class `PortfolioCompareRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_version_explanations()` | Retrieve detailed explanation cards and citations for a portfolio version. | not statically determined |
| `backend/api/v1/portfolios.py` | class `StockWhyChatRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | class `StockWhyChatResponse` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `get_stock_why()` | Dedicated stock-specific 'Ask AI Why?' analysis endpoint (FR-D01 & Committee Deliberation). | `scripts/build_lld_document.py` |
| `backend/api/v1/portfolios.py` | `chat_stock_why()` | Interactive stock-specific follow-up chat endpoint. | not statically determined |
| `backend/api/v1/portfolios.py` | `_get_version_for_user()` | Retrieve any portfolio version owned by the user across any of their portfolios. | not statically determined |
| `backend/api/v1/portfolios.py` | `_build_comparison_result()` | Compute holding weight deltas, portfolio metric changes, and a narrated changelog between two versions. | not statically determined |
| `backend/api/v1/portfolios.py` | `universal_compare_portfolios()` | Compare any two portfolio versions owned by the investor (within the same or across different portfolios). | not statically determined |
| `backend/api/v1/portfolios.py` | `compare_portfolio_versions()` | Compare two portfolio versions side-by-side (weights, metrics, and sector deltas). | not statically determined |
| `backend/api/v1/portfolios.py` | class `ChatMessagePayload` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | class `PortfolioChatRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `PortfolioChatRequest.text()` | Return the trimmed user prompt from `message`, falling back to the legacy `query` field. | not statically determined |
| `backend/api/v1/portfolios.py` | class `PortfolioChatResponse` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `chat_with_portfolio_assistant()` | Conversational Fiduciary Assistant & Dynamic Stress-Testing Endpoint (FR-D01 & FR-D08). | not statically determined |
| `backend/api/v1/portfolios.py` | class `GeneralChatRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `GeneralChatRequest.text()` | Return the trimmed user prompt from `message`, falling back to the legacy `query` field. | not statically determined |
| `backend/api/v1/portfolios.py` | `general_chat_with_assistant()` | Universal Conversational Assistant Endpoint. | not statically determined |
| `backend/api/v1/portfolios.py` | `export_portfolio_orders()` | Exports executable trade order basket for broker execution (Zerodha / Groww / Upstox / Angel One). | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_monitoring()` | FR-C07: Dynamic Portfolio Valuation & Drift Monitoring. | not statically determined |
| `backend/api/v1/portfolios.py` | `monitor_portfolio_now()` | FR-C07: Forces real-time price retrieval, revaluation, drift recalculation, and snapshot persistence. | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_rebalance_preview()` | FR-C08: Generates whole-share rebalancing preview (BUY/SELL/HOLD trades, turnover, and cash) for a native portfolio. | not statically determined |
| `backend/api/v1/portfolios.py` | `check_drift_and_trigger()` | FR-C08 & FR-C09: Evaluates drift and triggers an automated in-app rebalancing alert if thresholds are crossed. | not statically determined |
| `backend/api/v1/portfolios.py` | `apply_portfolio_rebalance()` | Applies the proposed whole-share rebalancing plan to the portfolio. | not statically determined |
| `backend/api/v1/portfolios.py` | `trigger_scheduler_cycle()` | Triggers an unattended monitoring scheduler cycle across all active portfolios. | not statically determined |
| `backend/api/v1/portfolios.py` | `get_scheduler_telemetry()` | Returns real-time telemetry, market calendar status, distributed lock configuration, and last execution metrics of the portfolio monitoring ... | not statically determined |
| `backend/api/v1/portfolios.py` | class `AdoptAlternativeRequest` | No description | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_change_log()` | FR-D07 Narrated Change Log: Returns plain-English evolution summaries across all versions (v1 -> v2 -> ...) of a portfolio alongside initial... | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_crisis_replay()` | FR-D02 Regime-Aware Crisis Replay: Evaluates the portfolio's active holdings across canonical Indian crisis episodes (2008 GFC, 2013 Taper T... | not statically determined |
| `backend/api/v1/portfolios.py` | `get_portfolio_alternatives()` | FR-D03 Alternative Scenarios: Generates parallel portfolio alternatives tailored to the investor's capital budget and current portfolio, sup... | not statically determined |
| `backend/api/v1/portfolios.py` | `adopt_portfolio_alternative()` | FR-D03 Adopts any generated alternative scenario strategy across the 9-strategy catalog as a new tracked PortfolioVersion (vN -> vN+1) so th... | not statically determined |
| `backend/api/v1/profile.py` | `_apply_profile_versioned_update()` | Safely versions existing UserProfile into UserProfileVersion before mutating fields. | not statically determined |
| `backend/api/v1/profile.py` | `_build_nlp_response()` | Formats a canonical, non-fabricated NaturalLanguageProfileResponse from a validated draft. | not statically determined |
| `backend/api/v1/profile.py` | `get_profile()` | Retrieve the authenticated investor's profile. | not statically determined |
| `backend/api/v1/profile.py` | `update_profile()` | Update profile fields for the authenticated investor. | not statically determined |
| `backend/api/v1/profile.py` | `get_profile_version_history()` | Returns complete version history of confirmed profile updates for the authenticated investor. | not statically determined |
| `backend/api/v1/profile.py` | `extract_profile_from_natural_language()` | Extracts structured investor information from natural language text. | not statically determined |
| `backend/api/v1/profile.py` | `get_latest_profile_draft()` | Retrieves the authenticated user's latest non-superseded NLP profile draft. | not statically determined |
| `backend/api/v1/profile.py` | `get_profile_draft_by_id()` | Retrieves a specific NLP profile draft owned strictly by the authenticated user. | not statically determined |
| `backend/api/v1/profile.py` | `save_incomplete_profile_draft()` | Saves a preliminary or undecided-capital profile draft without overwriting confirmed records or fabricating amounts. | not statically determined |
| `backend/api/v1/profile.py` | `confirm_profile_draft()` | Explicit user confirmation of a reviewed draft: 1. | not statically determined |
| `backend/api/v1/profile.py` | class `DeleteAccountRequest` | No description | not statically determined |
| `backend/api/v1/profile.py` | `export_investor_data()` | Exports all investor profile, preferences, financial goals, risk assessments, portfolios, holdings, drafts, and diagnoses as structured JSON... | not statically determined |
| `backend/api/v1/profile.py` | `delete_account()` | Permanently deletes the investor account and initiates complete deletion or anonymization of all associated personal information, drafts, po... | not statically determined |
| `backend/api/v1/risk_assessments.py` | `calculate_risk_scores()` | Deterministically computes risk tolerance, risk capacity, and overall risk category. | `backend/api/v1/profile.py` |
| `backend/api/v1/risk_assessments.py` | `get_risk_questions()` | Retrieve active risk questionnaire questions and options. | not statically determined |
| `backend/api/v1/risk_assessments.py` | `submit_risk_assessment()` | Submits completed risk questionnaire answers, deterministically calculates risk scores & category, and persists the immutable assessment. | not statically determined |
| `backend/api/v1/risk_assessments.py` | `get_latest_risk_assessment()` | Retrieve the most recent completed risk assessment for the authenticated investor. | not statically determined |
| `backend/auth/dependencies.py` | `hash_token()` | Returns SHA256 hex digest for token indexing and revocation lookup. | `backend/api/v1/auth.py`, `backend/services/account_deletion_service.py` |
| `backend/auth/dependencies.py` | `create_access_token()` | Creates a cryptographically signed JWT access token. | `backend/api/v1/auth.py`, `scripts/build_api_diagrams.py`, `scripts/demo_academic_workflow.py` |
| `backend/auth/dependencies.py` | `get_current_user()` | Retrieves the authenticated AppUser. | not statically determined |
| `backend/config.py` | class `Settings` | Application settings loaded from .env file. | not statically determined |
| `backend/config.py` | `Settings.is_admin_user()` | Determines explicit administrator authorization using configured allowlist or database flag. | `backend/api/v1/market_data.py`, `backend/api/v1/portfolios.py` |
| `backend/config.py` | `Settings.postgres_url()` | Build the SQLAlchemy psycopg2 URL, preferring explicit `DATABASE_URL` over individual host/db fields. | not statically determined |
| `backend/config.py` | `Settings.validate_security_keys()` | Fails closed in staging/production if default or insecure secrets are configured. | `backend/main.py`, `scripts/build_lld_document.py` |
| `backend/database/base.py` | class `Base` | Base class for all SQLAlchemy ORM models. | not statically determined |
| `backend/database/session.py` | `get_db()` | FastAPI dependency yielding a database session. | `scripts/build_lld_document.py` |
| `backend/diagnosis/cas_parser.py` | class `CasPasswordRequiredError` | Raised when a CAS PDF is encrypted and requires a password (e.g., PAN/DOB). | not statically determined |
| `backend/diagnosis/cas_parser.py` | `_clean_number()` | Parses an Indian/standard numeric cell or token into a positive float if valid. | `broker_app/importer.py` |
| `backend/diagnosis/cas_parser.py` | `_detect_statement_source()` | Identifies the issuer format from extracted CAS PDF text. | not statically determined |
| `backend/diagnosis/cas_parser.py` | `_map_table_headers()` | Maps normalized PDF table header cells to semantic column indices. | not statically determined |
| `backend/diagnosis/cas_parser.py` | `_extract_from_tables()` | Extracts equity holding records from structured pdfplumber tables. | not statically determined |
| `backend/diagnosis/cas_parser.py` | `_extract_from_text()` | Line-based fallback parser for borderless CDSL/NSDL CAS PDF statements. | not statically determined |
| `backend/diagnosis/cas_parser.py` | `parse_cas_pdf_holdings()` | Parses a CDSL/NSDL Consolidated Account Statement (CAS) or broker PDF statement. | `backend/api/v1/diagnosis.py` |
| `backend/diagnosis/service.py` | class `PortfolioDiagnosisService` | Service analyzing existing portfolios and generating deterministic rebalancing plans. | `backend/api/v1/diagnosis.py`, `scripts/demo_academic_workflow.py` |
| `backend/diagnosis/service.py` | `PortfolioDiagnosisService.diagnose_and_rebalance()` | Executes comprehensive diagnosis on an existing portfolio: 1. | `backend/api/v1/diagnosis.py`, `scripts/demo_academic_workflow.py` |
| `backend/main.py` | `lifespan()` | Application startup and shutdown events. | `scripts/build_lld_document.py` |
| `backend/main.py` | `_cors_error_response()` | Returns a JSONResponse with CORS headers injected manually. | not statically determined |
| `backend/main.py` | `global_exception_handler()` | Catch-all handler that prints traceback to stderr and injects CORS headers on unhandled 500 errors. | not statically determined |
| `backend/main.py` | `http_exception_handler()` | HTTPException handler that also injects CORS headers. | not statically determined |
| `backend/main.py` | `add_security_headers()` | Adds enterprise security headers to all HTTP responses, guaranteeing CORS headers on exceptions. | `scripts/build_lld_document.py` |
| `backend/main.py` | `root()` | Root health check endpoint. | not statically determined |
| `backend/main.py` | `health()` | Health check with database connectivity status. | not statically determined |
| `backend/main.py` | `db_stats()` | Returns database summary statistics across core domain entities (dev diagnostic only). | not statically determined |
| `backend/main.py` | `list_securities()` | List securities with company details and exchange listings. | not statically determined |
| `backend/market_data/adapter.py` | class `MarketDataProvider` | Abstract interface decoupling provider APIs from application ingestion. | `backend/portfolio_engine/factors.py` |
| `backend/market_data/adapter.py` | `MarketDataProvider.fetch_historical_prices()` | Fetch daily historical price bars between start_date and end_date. | `backend/market_data/ingestion.py` |
| `backend/market_data/adapter.py` | `MarketDataProvider.fetch_latest_quote()` | Fetch latest market quote for an instrument. | `backend/portfolio_engine/monitoring_service.py` |
| `backend/market_data/adapter.py` | `MarketDataProvider.fetch_fundamental_metrics()` | Fetch fundamental metrics (ROE, P/E, P/B, D/E, dividend yield, market cap, beta). | `backend/market_data/exchange_universe_sync.py` |
| `backend/market_data/adapter.py` | `MarketDataProvider.check_health()` | Validates provider connectivity, latency, and sample quote retrieval. | `backend/api/v1/market_data.py` |
| `backend/market_data/adapter.py` | `MarketDataProvider.is_stale()` | Determines if a market quote observation is stale or unverified. | not statically determined |
| `backend/market_data/adapter.py` | class `YFinanceProvider` | Implementation using yfinance for Indian equities (NSE .NS suffix). | `backend/api/v1/market_data.py`, `backend/market_data/exchange_universe_sync.py`, `backend/portfolio_engine/monitoring_service.py` |
| `backend/market_data/adapter.py` | `YFinanceProvider._normalize_symbol()` | Uppercase a ticker and append `.NS` when no NSE/BSE Yahoo Finance suffix is present. | not statically determined |
| `backend/market_data/adapter.py` | `YFinanceProvider.fetch_historical_prices()` | Download daily unadjusted OHLCV bars from yfinance for an inclusive date range in INR. | `backend/market_data/ingestion.py` |
| `backend/market_data/adapter.py` | `YFinanceProvider.fetch_latest_quote()` | Fetch the latest delayed/EOD quote via yfinance `fast_info` tagged with IST market-hours freshness. | `backend/portfolio_engine/monitoring_service.py` |
| `backend/market_data/adapter.py` | `YFinanceProvider.check_health()` | Probe yfinance connectivity using RELIANCE and report HEALTHY, DEGRADED, or OFFLINE with latency. | `backend/api/v1/market_data.py` |
| `backend/market_data/adapter.py` | `YFinanceProvider.fetch_fundamental_metrics()` | Fetch normalized valuation, profitability, leverage, and sector ratios from yfinance, leaving missing values None. | `backend/market_data/exchange_universe_sync.py` |
| `backend/market_data/adapter.py` | class `SimulatedMarketProvider` | Deterministic provider generating realistic market prices for testing and offline execution. | `backend/api/v1/market_data.py`, `backend/market_data/exchange_universe_sync.py`, `backend/market_data/ingestion.py` |
| `backend/market_data/adapter.py` | `SimulatedMarketProvider.fetch_historical_prices()` | Generate deterministic weekday OHLCV series using CRC32(symbol) and date for offline tests. | `backend/market_data/ingestion.py` |
| `backend/market_data/adapter.py` | `SimulatedMarketProvider.fetch_latest_quote()` | Return a static deterministic quote tagged as `SIMULATED` for offline development and CI. | `backend/portfolio_engine/monitoring_service.py` |
| `backend/market_data/adapter.py` | `SimulatedMarketProvider.check_health()` | Return a constant HEALTHY status payload identifying the provider as simulated. | `backend/api/v1/market_data.py` |
| `backend/market_data/adapter.py` | `SimulatedMarketProvider.fetch_fundamental_metrics()` | Deterministic simulated fundamental metrics using CRC32 (process-stable). | `backend/market_data/exchange_universe_sync.py` |
| `backend/market_data/adapter.py` | `get_market_data_provider()` | Factory resolving active market data provider. | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `fetch_csv_from_url_with_meta()` | Fetches CSV content from official exchange archive using browser-like headers. | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `fetch_csv_from_url()` | Backwards-compatible CSV loader returning only parsed row dicts. | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `_populate_missing_listing_prices()` | Populates baseline OHLCV daily price series using deterministic geometric random walk for any active listing that lacks fresh quotes within ... | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `sync_nifty500_universe()` | Downloads the official Nifty 500 company master from NSE, maps 500+ listed enterprises into normalized DB entities, and ensures fresh prices... | `backend/api/v1/market_data.py` |
| `backend/market_data/exchange_universe_sync.py` | `sync_nse_equity_master()` | Downloads the official National Stock Exchange (NSE) full equity master (EQUITY_L.csv) containing all 2,630+ active listed equity securities... | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `sync_bse_equity_master()` | Attempts live BSE scrip-master synchronization via BSE's public JSON endpoint (linking active BSE scrip codes by ISIN onto existing NSE secu... | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `sync_full_exchange_universe()` | Orchestrates the complete dual-exchange synchronization: 1. | `backend/api/v1/market_data.py`, `database/seed_reference_data.py`, `scripts/init_database.py` |
| `backend/market_data/exchange_universe_sync.py` | `ensure_metric_definitions()` | Ensures standard financial ratio definitions exist in PostgreSQL. | `backend/market_data/pit_fundamentals_service.py` |
| `backend/market_data/exchange_universe_sync.py` | `map_yfinance_to_sector()` | Map Yahoo Finance industry/sector labels to Lucid's canonical `(sector_code, sector_name)` pair. | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `enrich_sectors_and_fundamentals_from_yfinance()` | Fetches REAL live Yahoo Finance metadata (sector, industry, and TTM fundamentals) for active NSE equity listings via concurrent threads with... | `scripts/sync_fundamentals.py` |
| `backend/market_data/exchange_universe_sync.py` | `sync_company_fundamentals()` | Ingests and synchronizes fundamental metrics (ROE, PE, PB, D/E, Dividend Yield, Beta, Market Cap) from authoritative data providers into Pos... | `backend/portfolio_engine/factors.py`, `backend/services/market_data_scheduler.py`, `scripts/sync_fundamentals.py` |
| `backend/market_data/exchange_universe_sync.py` | `ensure_bse_exchange_and_listings()` | Ensures BSE exchange exists in PostgreSQL and links audited securities with their corresponding BSE scrip codes and listings. | not statically determined |
| `backend/market_data/exchange_universe_sync.py` | `reconcile_universe_against_exchanges()` | Audits and reconciles the PostgreSQL security master against live database counts and authoritative NSE/BSE feed metadata (never returning h... | `backend/api/v1/market_data.py` |
| `backend/market_data/freshness.py` | `_get_ist_market_session_info()` | Computes current IST timestamp and NSE/BSE cash-market open/closed status. | not statically determined |
| `backend/market_data/freshness.py` | `get_data_freshness_metadata()` | Returns unified data freshness metadata for dashboard chips and explainability modals. | `backend/api/v1/market_data.py`, `backend/portfolio_engine/monitoring_service.py`, `backend/portfolio_engine/stock_why_service.py` |
| `backend/market_data/historical_data_service.py` | `get_ist_today()` | Returns current calendar date in Asia/Kolkata. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/market_data/historical_data_service.py` | `subtract_calendar_years()` | Safely subtracts calendar years, mapping Feb 29 to Feb 28 in non-leap years. | not statically determined |
| `backend/market_data/historical_data_service.py` | `compute_rolling_five_year_bounds()` | Computes dynamic rolling 5-year supported backtest date window ending in IST today. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/market_data/historical_data_service.py` | `resolve_date_preset()` | Maps 1M/3M/6M/1Y/2Y/3Y/5Y presets dynamically relative to Asia/Kolkata today. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/market_data/historical_data_service.py` | `validate_backtest_date_range()` | Strictly validates custom backtest date boundaries against Asia/Kolkata rolling 5-year limit. | `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py`, `broker_app/main.py` |
| `backend/market_data/historical_data_service.py` | `_ensure_yfinance_historical_source()` | Idempotently retrieves or creates the yfinance_historical DataSource record. | `backend/market_data/historical_regime_service.py`, `backend/services/market_data_scheduler.py` |
| `backend/market_data/historical_data_service.py` | `_extract_listing_sector()` | Return the first mapped sector name for a listing's company, defaulting to `'Indian Equities'`. | not statically determined |
| `backend/market_data/historical_data_service.py` | `_rank_listing_candidate()` | Deterministic listing sort key preferring active NSE alphabetic tickers over numeric BSE scrips. | not statically determined |
| `backend/market_data/historical_data_service.py` | `resolve_backtest_securities()` | Validates imported or manually selected securities dynamically against PostgreSQL universe. | `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py`, `broker_app/importer.py` |
| `backend/market_data/historical_data_service.py` | `_fetch_niftyindices_tri_series()` | Fetches official Total Returns Index (TRI) daily observations from NSE Indices Limited (niftyindices.com). | not statically determined |
| `backend/market_data/historical_data_service.py` | `fetch_and_cache_benchmark_tri()` | Loads Nifty 50 TRI and Nifty 500 TRI over [start_date, end_date]. | `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py`, `backend/services/market_data_scheduler.py` |
| `backend/market_data/historical_data_service.py` | `_find_missing_date_ranges()` | Separates pre-listing / trailing edge absence from interior trading gaps. | not statically determined |
| `backend/market_data/historical_data_service.py` | `_find_large_close_jumps()` | Detect interior single-session close jumps above threshold (possible unadjusted split/bonus). | not statically determined |
| `backend/market_data/historical_data_service.py` | `fetch_and_cache_security_history()` | Retrieves historical split-adjusted daily close prices + corporate actions (Dividends, Stock Splits) from PostgreSQL MarketPrice cache and, ... | `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py`, `broker_app/main.py` |
| `backend/market_data/historical_data_service.py` | `normalize_style_benchmark_code()` | Normalizes user/config style benchmark specifier to base canonical key. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/market_data/historical_data_service.py` | `_upsert_benchmark_series_rows()` | Batch-upsert `(date, value)` benchmark observations into PostgreSQL and return the row count written. | not statically determined |
| `backend/market_data/historical_data_service.py` | `_fetch_yf_index_close_series()` | Download positive closing prices for a Yahoo Finance index ticker with a 5-day leading buffer. | not statically determined |
| `backend/market_data/historical_data_service.py` | `fetch_and_cache_style_benchmark()` | Loads and caches a cap/style-matched benchmark (Nifty Midcap 150 or Nifty Smallcap 250). | `backend/api/v1/market_data.py`, `backend/portfolio_engine/backtest_engine.py`, `scripts/sync_pit_history.py` |
| `backend/market_data/historical_regime_service.py` | `_ensure_india_vix_indicator()` | Fetch or create the `INDIA_VIX` row in `economic_indicators` and return it. | not statically determined |
| `backend/market_data/historical_regime_service.py` | `_download_yf_close_series()` | Download valid positive daily close values from yfinance within `[start_dt, end_dt]`. | not statically determined |
| `backend/market_data/historical_regime_service.py` | `sync_historical_regime_series()` | Synchronizes historical ^INDIAVIX and ^NSEI bars into PostgreSQL for strictly point-in-time historical regime replay. | `backend/api/v1/market_data.py`, `scripts/sync_pit_history.py` |
| `backend/market_data/historical_regime_service.py` | `classify_historical_regime_state()` | Canonical regime classifier for historical replay: Produces BULL, MODERATE, VOLATILE, or EXTREME along with cash buffer & risk multiplier. | not statically determined |
| `backend/market_data/historical_regime_service.py` | `get_regime_series_as_of()` | Computes historical regime states for every date in `dates` using strictly `observation_date <= d` and `index_date <= d` (zero look-ahead le... | `backend/portfolio_engine/backtest_engine.py` |
| `backend/market_data/historical_regime_service.py` | `check_historical_regime_coverage()` | Audits database coverage of India VIX and Nifty 50 Price Index over `[start_date, end_date]`. | `backend/portfolio_engine/mode_b_strategy.py` |
| `backend/market_data/index_history_service.py` | `_resolve_security_id_maps()` | Builds `(sec_by_isin, sec_by_nse_sym, isin_by_nse_sym)` cleanly. | not statically determined |
| `backend/market_data/index_history_service.py` | `build_nifty50_historical_intervals()` | Constructs exact non-overlapping `[effective_from, effective_until]` spells for Nifty 50 by walking backwards from `current_members` through... | not statically determined |
| `backend/market_data/index_history_service.py` | `sync_index_constituent_archives()` | Fetches official NSE index CSVs and populates `index_constituent_history`. | `backend/api/v1/market_data.py`, `scripts/sync_pit_history.py` |
| `backend/market_data/index_history_service.py` | `get_index_constituents_as_of()` | Returns exact index constituent universe valid strictly on `as_of_date`, joined with listing/security metadata (supports suspended/delisted ... | `backend/portfolio_engine/backtest_engine.py`, `backend/portfolio_engine/mode_b_strategy.py` |
| `backend/market_data/ingestion.py` | class `MarketDataIngestionService` | Service executing robust, idempotent ingestion runs into PostgreSQL. | `backend/api/v1/market_data.py` |
| `backend/market_data/ingestion.py` | `MarketDataIngestionService.get_or_create_data_source()` | Retrieves or creates the DataSource configuration. | not statically determined |
| `backend/market_data/ingestion.py` | `MarketDataIngestionService.ingest_symbol_history()` | Fetches and ingests historical prices for a given listing symbol. | `backend/api/v1/market_data.py` |
| `backend/market_data/pit_fundamentals_service.py` | `ensure_pit_metric_definitions()` | Ensures standard + XBRL point-in-time metric definitions exist in PostgreSQL. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `get_or_create_nse_xbrl_data_source()` | Returns canonical DataSource record for official NSE XBRL point-in-time filings. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `parse_nse_date()` | Parses NSE date strings like '31-Dec-2024', '30-SEP-2026', or '2024-12-31'. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `parse_nse_filing_datetime()` | Parses NSE filingDate / broadcast_Date into an IST timezone-aware datetime. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `_to_float()` | Parse a filing string as float, returning None for blanks, placeholders (`-`, `NA`, `null`), or invalid text. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `parse_nse_xbrl_bytes()` | Extracts normalized INR/ratio metrics from a single NSE XBRL XML instance file. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | class `NSEFilingSession` | Thin cookie-initialized HTTP session helper for official NSE JSON/XBRL downloads. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `NSEFilingSession._ensure_cookies()` | Warm NSE homepage cookies once (or refresh when `force=True`) before API or XBRL requests. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `NSEFilingSession.get_json()` | Fetch JSON from an NSE endpoint, refreshing session cookies once on a 401/403 response. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `NSEFilingSession.get_xbrl_bytes()` | Download an NSE XBRL XML filing (using `XBRL_CACHE_DIR` when enabled), returning None if invalid. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `collect_nse_xbrl_filings_list()` | Combines legacy (`corporates-financial-results`) and post-2025 (`integrated-filing-results`) filings for `symbol`, deduplicating by `period_... | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `upsert_pit_quarterly_metrics()` | Upserts extracted quarterly XBRL metrics into `fundamental_metrics` with exact `reported_at`. | not statically determined |
| `backend/market_data/pit_fundamentals_service.py` | `sync_pit_fundamentals_for_symbols()` | Ingests official NSE quarterly XBRL filings stamped by exact `reported_at` for all requested NSE symbols that map to a `Security` in the dat... | `backend/api/v1/market_data.py`, `scripts/sync_pit_history.py` |
| `backend/market_data/pit_fundamentals_service.py` | `get_pit_fundamentals_as_of()` | Computes strictly Point-in-Time fundamental metrics for `security_ids` using ONLY quarterly filings with `reported_at <= as_of_date 15:30 IS... | `backend/portfolio_engine/mode_b_strategy.py` |
| `backend/market_data/quality.py` | `data_source_priority()` | Deterministic feed ranking used to avoid mixing synthetic fallback rows with live feeds: 0 = authoritative live market / filing feed 1 = neu... | `backend/api/v1/portfolios.py`, `backend/portfolio_engine/candidate_selection.py`, `backend/portfolio_engine/factors.py` |
| `backend/market_data/quality.py` | `validate_price_record()` | Validates a single market price bar against mandatory quality rules. | `backend/market_data/ingestion.py`, `backend/services/market_data_scheduler.py` |
| `backend/market_data/quality.py` | `verify_listing_freshness()` | Verifies that market prices for a given listing are sufficiently fresh for portfolio generation. | `backend/portfolio_engine/candidate_selection.py` |
| `backend/market_data/regime.py` | `clear_regime_caches()` | Clears in-process regime TTL caches cleanly (used in test isolation or admin refresh). | not statically determined |
| `backend/market_data/regime.py` | `_mark_cache_hit()` | Tags a TTL-cached provider observation transparently as CACHED_PROVIDER_OBSERVATION. | not statically determined |
| `backend/market_data/regime.py` | `_is_ist_market_hours()` | Returns True during NSE/BSE regular equity session (Mon-Fri 09:15-15:30 IST). | not statically determined |
| `backend/market_data/regime.py` | `fetch_live_india_vix()` | Fetches India VIX (^INDIAVIX) from yfinance or cached DB observations. | not statically determined |
| `backend/market_data/regime.py` | `fetch_nifty50_trend()` | Evaluates market direction using Nifty 50 (^NSEI) closing prices, 50-day and 200-day moving averages, and 20-day price return slope. | not statically determined |
| `backend/market_data/regime.py` | `detect_market_regime()` | Evaluates market conditions combining two distinct analytical dimensions: 1. | `backend/agent/tools.py`, `backend/api/v1/market_data.py`, `backend/market_data/freshness.py` |
| `backend/market_data/regime.py` | `seed_macro_and_news_data()` | 6.4 & 6.5 Seeds canonical Indian macroeconomic indicators and structured news articles into PostgreSQL tables (EconomicIndicator, EconomicOb... | `backend/api/v1/market_data.py`, `database/seed_reference_data.py`, `scripts/init_database.py` |
| `backend/middleware/rate_limit.py` | class `InMemoryRateLimiterMiddleware` | Sliding window rate limiter using timestamp buckets per client IP. | not statically determined |
| `backend/middleware/rate_limit.py` | `InMemoryRateLimiterMiddleware.reset()` | Clears request history for testing. | `backend/services/llm_governance.py` |
| `backend/middleware/rate_limit.py` | `InMemoryRateLimiterMiddleware.dispatch()` | Enforce matching sliding-window limits per client IP and return HTTP 429 with `Retry-After` when exceeded. | not statically determined |
| `backend/models/agent.py` | class `AgentDefinition` | No description | `backend/agent/nodes.py` |
| `backend/models/agent.py` | class `AgentVersion` | No description | `backend/agent/nodes.py` |
| `backend/models/agent.py` | class `AgentExecutionRun` | No description | `backend/agent/nodes.py` |
| `backend/models/agent.py` | class `KnowledgeDocument` | No description | not statically determined |
| `backend/models/agent.py` | class `UserFeedback` | No description | not statically determined |
| `backend/models/agent.py` | class `Notification` | No description | `backend/services/notification_service.py` |
| `backend/models/agent.py` | class `AuditEvent` | No description | `backend/portfolio_engine/alternatives_service.py` |
| `backend/models/backtest.py` | class `BenchmarkIndexObservation` | Persisted official historical Total Returns Index (TRI) observations (Nifty 50 TRI, Nifty 500 TRI). | not statically determined |
| `backend/models/backtest.py` | class `SecurityCorporateAction` | Persisted corporate action history (dividends, splits, bonus issues, delistings) per listing. | not statically determined |
| `backend/models/backtest.py` | class `BacktestRun` | Persisted backtest job configuration, status lifecycle, metrics, provenance, and disclosures. | `backend/api/v1/backtests.py` |
| `backend/models/backtest.py` | class `BacktestEquityPoint` | Normalized daily valuation curve aligning Lucid portfolio, Nifty 50 TRI, and Nifty 500 TRI. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/models/backtest.py` | class `BacktestTrade` | Persisted ledger of simulated purchases, rebalances, and ex-date dividend credits. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/models/backtest.py` | class `BacktestStockContribution` | Per-security return, P&L, dividend, cost, and data coverage attribution for a backtest run. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/models/backtest.py` | class `HistoricalFeeSchedule` | Effective-dated registry of verified and disclosed estimated Indian equity fee regimes (Exchange transaction charges, NSE IPFT, statutory le... | not statically determined |
| `backend/models/backtest.py` | class `IndexConstituentHistory` | Effective-dated historical index constituent membership archive (e.g. | `backend/market_data/index_history_service.py` |
| `backend/models/broker.py` | class `BrokerProvider` | No description | not statically determined |
| `backend/models/broker.py` | class `UserBrokerAccount` | No description | not statically determined |
| `backend/models/broker.py` | class `BrokerOrder` | No description | not statically determined |
| `backend/models/broker.py` | class `BrokerOrderEvent` | No description | not statically determined |
| `backend/models/broker.py` | class `BrokerExecution` | No description | not statically determined |
| `backend/models/broker.py` | class `PortfolioPerformanceSnapshot` | No description | `backend/portfolio_engine/monitoring_service.py` |
| `backend/models/diagnosis.py` | class `ExistingPortfolio` | No description | `backend/api/v1/diagnosis.py`, `backend/portfolio_engine/conversational_assistant.py`, `scripts/demo_academic_workflow.py` |
| `backend/models/diagnosis.py` | class `ExistingPortfolioHolding` | No description | `backend/api/v1/diagnosis.py`, `backend/portfolio_engine/conversational_assistant.py`, `scripts/demo_academic_workflow.py` |
| `backend/models/diagnosis.py` | class `PortfolioDiagnosis` | No description | `backend/diagnosis/service.py` |
| `backend/models/diagnosis.py` | class `RebalanceSuggestion` | No description | `backend/diagnosis/service.py` |
| `backend/models/investor.py` | class `FinancialGoal` | No description | `backend/api/v1/goals.py`, `backend/api/v1/profile.py` |
| `backend/models/investor.py` | class `RiskQuestion` | No description | `backend/seed/seed_questionnaire.py` |
| `backend/models/investor.py` | class `RiskQuestionOption` | No description | `backend/seed/seed_questionnaire.py` |
| `backend/models/investor.py` | class `RiskAssessment` | No description | `backend/api/v1/profile.py`, `backend/api/v1/risk_assessments.py` |
| `backend/models/investor.py` | class `RiskAssessmentAnswer` | No description | `backend/api/v1/profile.py`, `backend/api/v1/risk_assessments.py` |
| `backend/models/market_data.py` | class `DataSource` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/market_data/ingestion.py`, `backend/market_data/pit_fundamentals_service.py` |
| `backend/models/market_data.py` | class `DataIngestionRun` | No description | `backend/market_data/ingestion.py`, `backend/services/market_data_scheduler.py` |
| `backend/models/market_data.py` | class `DataIngestionError` | No description | `backend/market_data/ingestion.py`, `backend/services/market_data_scheduler.py` |
| `backend/models/market_data.py` | class `SourceInstrumentMapping` | No description | not statically determined |
| `backend/models/market_data.py` | class `MarketPrice` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/market_data.py` | class `MetricDefinition` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/market_data/pit_fundamentals_service.py` |
| `backend/models/market_data.py` | class `FundamentalMetric` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/market_data/pit_fundamentals_service.py` |
| `backend/models/market_data.py` | class `EconomicIndicator` | No description | `backend/market_data/historical_regime_service.py`, `backend/market_data/regime.py` |
| `backend/models/market_data.py` | class `EconomicObservation` | No description | `backend/market_data/regime.py` |
| `backend/models/market_data.py` | class `MarketNewsArticle` | No description | `backend/market_data/regime.py`, `backend/services/news_risk_monitor.py` |
| `backend/models/market_data.py` | class `NewsArticleSecurity` | No description | `backend/market_data/regime.py`, `backend/services/news_risk_monitor.py` |
| `backend/models/portfolio.py` | class `InvestorPortfolio` | No description | `backend/api/v1/portfolios.py` |
| `backend/models/portfolio.py` | class `PortfolioGenerationRequest` | No description | `backend/api/v1/portfolios.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/models/portfolio.py` | class `StrategyDefinition` | No description | not statically determined |
| `backend/models/portfolio.py` | class `StrategyVersion` | No description | not statically determined |
| `backend/models/portfolio.py` | class `PortfolioVersion` | No description | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/models/portfolio.py` | class `PortfolioSecurityDecision` | No description | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/models/portfolio.py` | class `PortfolioVersionConstraint` | No description | `backend/agent/nodes.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/models/portfolio.py` | class `EvidenceItem` | No description | `backend/agent/schemas.py`, `backend/agent/tools.py` |
| `backend/models/portfolio.py` | class `RecommendationExplanation` | No description | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py` |
| `backend/models/portfolio.py` | class `ExplanationEvidence` | No description | `backend/agent/nodes.py` |
| `backend/models/portfolio.py` | class `PortfolioValidationRun` | No description | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py` |
| `backend/models/portfolio.py` | class `PortfolioValidationResult` | No description | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py` |
| `backend/models/portfolio.py` | class `PortfolioScenario` | No description | `backend/api/v1/portfolios.py` |
| `backend/models/schemas.py` | class `MarketRegime` | Market regime classification based on India VIX. | not statically determined |
| `backend/models/schemas.py` | class `Signal` | Trading signal. | not statically determined |
| `backend/models/schemas.py` | class `CritiqueSeverity` | Severity level for Critic's issues. | not statically determined |
| `backend/models/schemas.py` | class `StockData` | Individual stock data point. | not statically determined |
| `backend/models/schemas.py` | class `MarketDataSnapshot` | Complete market data snapshot for all tracked stocks. | not statically determined |
| `backend/models/schemas.py` | class `MacroIndicators` | Indian and global macroeconomic indicators. | not statically determined |
| `backend/models/schemas.py` | class `HistoricalNewsMatch` | A historically similar news headline with known market impact. | not statically determined |
| `backend/models/schemas.py` | class `NewsSentiment` | Sentiment analysis for a single news item. | not statically determined |
| `backend/models/schemas.py` | class `SentimentSnapshot` | Aggregated sentiment data for the current period. | not statically determined |
| `backend/models/schemas.py` | class `HistoricalEpisode` | A historical fund manager episode retrieved from the MFKG. | not statically determined |
| `backend/models/schemas.py` | class `MFKGQueryResult` | Result of querying the MFKG for similar historical episodes. | not statically determined |
| `backend/models/schemas.py` | class `PortfolioProposal` | A single portfolio allocation proposal from the Strategist. | not statically determined |
| `backend/models/schemas.py` | class `StrategistOutput` | Complete output from the Strategist agent. | `backend/agent/nodes.py`, `backend/agent/schemas.py` |
| `backend/models/schemas.py` | class `CritiqueIssue` | A single issue found by the Critic. | not statically determined |
| `backend/models/schemas.py` | class `CriticOutput` | Complete output from the Critic agent. | `backend/agent/schemas.py`, `backend/agent/tools.py` |
| `backend/models/schemas.py` | class `ModeratorOutput` | Final decision from the Moderator agent. | `backend/agent/nodes.py`, `backend/agent/schemas.py` |
| `backend/models/schemas.py` | class `PortfolioAllocation` | Final computed portfolio allocation. | not statically determined |
| `backend/models/schemas.py` | class `PortfolioMetrics` | Computed portfolio risk/return metrics. | not statically determined |
| `backend/models/schemas.py` | class `PortfolioResult` | Complete portfolio result sent to the frontend. | not statically determined |
| `backend/models/schemas.py` | class `UserProfile` | User investment profile. | `backend/api/v1/auth.py`, `backend/api/v1/profile.py`, `backend/auth/dependencies.py` |
| `backend/models/schemas.py` | class `PortfolioRequest` | User request for portfolio creation. | not statically determined |
| `backend/models/security.py` | class `Company` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/security.py` | class `Exchange` | No description | `backend/api/v1/market_data.py`, `backend/market_data/exchange_universe_sync.py`, `backend/portfolio_engine/conversational_assistant.py` |
| `backend/models/security.py` | class `Sector` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/security.py` | class `Industry` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/security.py` | class `CompanyIndustry` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/security.py` | class `Security` | No description | `backend/api/v1/auth.py`, `backend/api/v1/profile.py`, `backend/auth/dependencies.py` |
| `backend/models/security.py` | class `InstrumentListing` | No description | `backend/market_data/exchange_universe_sync.py`, `backend/seed/seed_market_universe.py` |
| `backend/models/security.py` | class `UserSectorPreference` | No description | `backend/api/v1/profile.py` |
| `backend/models/security.py` | class `UserSecurityPreference` | No description | `backend/api/v1/profile.py` |
| `backend/models/users.py` | class `AppUser` | No description | `backend/api/v1/auth.py`, `backend/auth/dependencies.py`, `database/seed_reference_data.py` |
| `backend/models/users.py` | class `UserProfile` | No description | `backend/api/v1/auth.py`, `backend/api/v1/profile.py`, `backend/auth/dependencies.py` |
| `backend/models/users.py` | `UserProfile.mobile_number()` | Expose the parent `AppUser.mobile_number` directly on the profile ORM object. | not statically determined |
| `backend/models/users.py` | class `UserPreference` | No description | not statically determined |
| `backend/models/users.py` | class `UserConsent` | No description | not statically determined |
| `backend/models/users.py` | class `UserVerificationCode` | No description | `backend/api/v1/auth.py` |
| `backend/models/users.py` | class `RevokedToken` | No description | `backend/api/v1/auth.py`, `backend/services/account_deletion_service.py` |
| `backend/models/users.py` | class `UserProfileVersion` | No description | `backend/api/v1/profile.py` |
| `backend/models/users.py` | class `InvestorProfileDraft` | User-isolated NLP extraction draft snapshots with revision and replacement/continuation lineage. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/allocation_rounding.py` | `calculate_integer_shares_and_amounts()` | Computes exact integer shares, actual invested capital, and unallocated cash. | `backend/agent/nodes.py`, `backend/portfolio_engine/alternatives_service.py`, `backend/portfolio_engine/service.py` |
| `backend/portfolio_engine/alternatives_service.py` | `_extract_base_portfolio_context()` | Extracts current holdings, sector weights, and weighted Beta for portfolio-aware scenario tailoring. | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_prefetch_db_fundamentals()` | Single-query prefetch of FundamentalMetric rows keyed by security_id to prevent N+1 loops. | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_prefetch_empirical_price_stats()` | Computes annualized empirical return, volatility, and Sharpe-momentum across top liquid listings in one SQL query for dynamic factor ranking... | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_resolve_factors()` | Resolves cached curated factors or DB FundamentalMetric map cleanly without per-symbol SQL. | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_score_and_select_for_strategy()` | Scores eligible candidates specifically for `spec`, optionally rotating away from `exclude_symbols` while guaranteeing SLSQP feasibility acr... | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_rank_strategies_for_portfolio()` | Determines which 3 strategy keys to generate next. | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `_build_single_scenario()` | Solves, sizes, evaluates, and attaches full parameter provenance for one strategy. | not statically determined |
| `backend/portfolio_engine/alternatives_service.py` | `generate_alternative_scenarios()` | Runs 3 parallel constrained solver passes using the same capital budget and eligible market universe as `base_version`, dynamically rotating... | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/alternatives_service.py` | `adopt_alternative_scenario()` | Promotes any chosen alternative strategy (across the 9-strategy catalog and exact rotated cohort parameters) into a brand-new immutable Port... | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/backtest.py` | `clear_benchmark_cache()` | Clears in-process benchmark evaluation cache. | not statically determined |
| `backend/portfolio_engine/backtest.py` | class `PortfolioBacktestEngine` | Quantitative backtester and baseline benchmark comparison suite. | `backend/api/v1/portfolios.py`, `scripts/demo_academic_workflow.py` |
| `backend/portfolio_engine/backtest.py` | `PortfolioBacktestEngine.run_benchmark_comparison()` | Executes comparative evaluation across 3 strategies: Strategy A: AI-Disciplined Constrained SLSQP Optimizer Strategy B: Equal-Weight Benchma... | `backend/api/v1/portfolios.py`, `scripts/demo_academic_workflow.py` |
| `backend/portfolio_engine/backtest.py` | `PortfolioBacktestEngine._prefetch_daily_returns_map()` | Batch-loads deduplicated, single-source historical OHLCV closes across candidate listings. | not statically determined |
| `backend/portfolio_engine/backtest.py` | `PortfolioBacktestEngine._compute_empirical_daily_returns()` | Builds a portfolio-weighted daily return Series from historical PostgreSQL MarketPrice close series if sufficient overlapping observations e... | not statically determined |
| `backend/portfolio_engine/backtest.py` | `PortfolioBacktestEngine._evaluate_strategy()` | Calculates statistical metrics over empirical DB price history (with GBM fallback). | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_round2()` | Round a numeric value to 2 decimal places for INR currency and percentage outputs. | `backend/portfolio_engine/transaction_costs.py` |
| `backend/portfolio_engine/backtest_engine.py` | `_round4()` | Round a numeric value to 4 decimal places for weights, ratios, and prices. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `check_mode_b_availability()` | Verifies whether genuine Point-in-Time historical fundamentals (`reported_at`), historical index constituent membership, and historical VIX/... | `backend/api/v1/backtests.py`, `backend/portfolio_engine/mode_b_strategy.py` |
| `backend/portfolio_engine/backtest_engine.py` | `_prepare_target_weights()` | Normalizes and strictly validates portfolio target weights + cash allocation. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_compute_drawdown_series()` | Computes drawdown % series (<=0), max drawdown magnitude %, average drawdown %, peak idx, trough idx. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_finite_round()` | Return round(val, digits) when val is finite, else None. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_compute_series_metrics()` | Computes comprehensive return and risk metrics, honoring short-period reliability rules. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_compute_periodic_returns()` | Computes actual calendar-year and monthly return matrices from portfolio equity curve. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_should_trigger_rebalance()` | Determines whether end-of-day close on cur_date triggers a next-trading-day rebalance. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `_compute_style_benchmark_rel()` | Computes relative beta, Jensen alpha, tracking error, and IR vs a style benchmark. | not statically determined |
| `backend/portfolio_engine/backtest_engine.py` | `simulate_backtest()` | Deterministic historical equity backtesting engine supporting both: Mode A: Historical Basket Simulation Mode B: Point-in-Time Reconstituted... | `broker_app/main.py` |
| `backend/portfolio_engine/backtest_engine.py` | `run_persisted_backtest_job()` | Executes a persisted BacktestRun lifecycle cleanly in a background thread without blocking FastAPI's event loop. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `sanitize_csv_cell()` | Neutralizes spreadsheet formula-injection payloads in CSV exports. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `_fmt_inr()` | Format a numeric amount as `'Rs. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `_fmt_pct()` | Format a percentage with an explicit sign to 2 decimals, returning `'Unavailable'` when None. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `_fmt_num()` | Format a scalar metric to 2 decimal places, returning `'Unavailable'` when None. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `export_performance_csv()` | Exports stored daily normalized portfolio & benchmark equity curves to CSV. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/portfolio_engine/backtest_export.py` | `export_trades_csv()` | Exports stored simulated trade & dividend ledger with effective-dated fee breakdown to CSV. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/portfolio_engine/backtest_export.py` | `export_contributions_csv()` | Exports stored stock-level return attribution & coverage quality to CSV. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/portfolio_engine/backtest_export.py` | `_build_line_chart_drawing()` | Renders crisp vector LinePlot directly from persisted BacktestEquityPoint rows. | not statically determined |
| `backend/portfolio_engine/backtest_export.py` | `export_backtest_pdf()` | Generates a multi-section ReportLab PDF strictly from stored backtest DB results. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/portfolio_engine/candidate_selection.py` | `_match_thematic_exclusions()` | Returns matched thematic exclusion label if security falls under any requested theme. | not statically determined |
| `backend/portfolio_engine/candidate_selection.py` | `_expand_sector_terms()` | Uppercase sector terms and expand each with known aliases from `SECTOR_EXCLUSION_ALIASES`. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/candidate_selection.py` | class `LiquidityTier` | Institutional liquidity tiers for Indian equities (NSE/BSE). | not statically determined |
| `backend/portfolio_engine/candidate_selection.py` | class `CandidateUniverseSelector` | Selects eligible securities based on status, exclusions, and market data freshness. | `backend/agent/nodes.py`, `backend/agent/tools.py`, `backend/market_data/exchange_universe_sync.py` |
| `backend/portfolio_engine/candidate_selection.py` | `CandidateUniverseSelector.select_eligible_candidates()` | Queries all active securities, filters against exclusions (and optional strict include-only sector allowlist), verifies market data freshnes... | `backend/agent/nodes.py`, `backend/market_data/exchange_universe_sync.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/portfolio_engine/candidate_selection.py` | `CandidateUniverseSelector.get_universe_audit_report()` | Returns structured audit metrics for the most recent candidate selection run. | `backend/market_data/exchange_universe_sync.py` |
| `backend/portfolio_engine/candidate_selection.py` | `CandidateUniverseSelector.rank_and_select_candidates()` | Scores and ranks eligible candidates based on multi-factor goal alignment, natural language prompt sentiment, optional preferred sectors (so... | `backend/agent/nodes.py`, `backend/agent/tools.py`, `backend/portfolio_engine/service.py` |
| `backend/portfolio_engine/changelog_service.py` | `build_narrated_change_log()` | Constructs a human-readable narrated changelog describing what changed between `version_a` and `version_b` across holdings, risk/return metr... | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/constraints.py` | class `PortfolioConstraints` | No description | `backend/portfolio_engine/alternatives_service.py`, `backend/portfolio_engine/backtest.py`, `backend/portfolio_engine/optimizer.py` |
| `backend/portfolio_engine/constraints.py` | `get_effective_constraints()` | Computes effective mathematical constraints enforcing the deterministic precedence hierarchy: effective_limit = min(HARD_POLICY_CEILING, RIS... | `backend/agent/nodes.py`, `backend/diagnosis/service.py`, `backend/portfolio_engine/service.py` |
| `backend/portfolio_engine/constraints.py` | `check_allocation_constraints()` | Validates a proposed allocation list against hard mathematical constraints. | `backend/portfolio_engine/validators.py` |
| `backend/portfolio_engine/conversational_assistant.py` | `get_universe_symbol_lookup()` | Returns a fast lookup mapping from company names, aliases, and tickers to canonical ticker symbols. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `get_security_market_info()` | Retrieves or synthesizes authoritative institutional market data for any symbol in the universe. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `get_rich_security_rationale()` | Returns a rich, multi-sentence fiduciary rationale for why this stock is recommended. | `backend/agent/nodes.py`, `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/conversational_assistant.py` | class `ConversationSession` | Represents an isolated multi-turn conversation session with entity extraction. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSession.add_message()` | Append a timestamped turn to session history and trim older turns beyond 30 messages. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSession.update_context()` | Store an extracted conversation slot value and refresh the session's `last_active_at` timestamp. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | class `ConversationSessionManager` | Thread-safe manager for user conversation sessions. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSessionManager._make_key()` | Build the composite dictionary key isolating sessions per `(user_id, session_id)`. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSessionManager.get_or_create()` | Return the existing session for `(user_id, session_id)` or create one thread-safely. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSessionManager.clear_session()` | Delete a single user session from memory if it exists. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSessionManager.clear_all_for_user()` | Removes all conversation sessions, memory caches, and multi-turn state for a user. | `backend/services/account_deletion_service.py` |
| `backend/portfolio_engine/conversational_assistant.py` | `ConversationSessionManager.prune_idle_sessions()` | Evict sessions idle longer than `max_idle_seconds` and return the number removed. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `parse_portfolio_holdings_from_text()` | Robustly parses holdings from natural language, colon-separated, comma-separated, or CSV text. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `extract_entities_from_text()` | Extracts financial amounts, horizons, goals, existing holdings, and symbols from user input. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `get_indian_market_temporal_info()` | Computes real-time day, date, Indian Standard Time, and NSE/BSE market trading status. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `evaluate_simple_math()` | Safely evaluates basic arithmetic and percentage expressions without eval vulnerabilities. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `classify_user_intent()` | Classifies user message into semantic intent categories using current message and conversation context. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `run_deterministic_stress_simulation()` | Computes holding-by-holding mathematical impact for macro tail risks: Crude oil spikes ($100+ Brent) RBI monetary policy repo rate hikes (+5... | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `format_comprehensive_stock_evidence()` | Formats an exhaustive quantitative, evidence-backed multi-agent deliberation for a stock. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `format_comprehensive_unrecommended_evidence()` | Formats an exhaustive quantitative, evidence-backed multi-agent rejection & exclusion deliberation for any unrecommended stock. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `generate_local_conversational_reply()` | Generates dynamic, context-aware responses adhering strictly to Examples A through H when external LLM is offline or not configured. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `call_configured_llm()` | Attempts to invoke the configured Gemini / LLM provider. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `process_conversational_query()` | Full end-to-end conversational processing pipeline: 1. | not statically determined |
| `backend/portfolio_engine/conversational_assistant.py` | `simulate_conversational_query()` | Backwards-compatible API adapter for simulate_conversational_query. | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/diagnosis_copilot_service.py` | `_safe_float()` | Convert `val` to float safely, returning `default` for None or unparseable values. | `backend/portfolio_engine/stock_why_service.py` |
| `backend/portfolio_engine/diagnosis_copilot_service.py` | `get_diagnosis_copilot_context()` | Reconstructs the full diagnostic and rebalancing context from PostgreSQL: Current holdings, prices, values, and weights Target holdings, wei... | not statically determined |
| `backend/portfolio_engine/diagnosis_copilot_service.py` | `generate_diagnosis_explanation()` | Builds the structured 7-part rebalancing analysis and dynamic follow-up prompts from the retrieved diagnosis context. | `backend/api/v1/diagnosis.py` |
| `backend/portfolio_engine/diagnosis_copilot_service.py` | `chat_with_diagnosis_copilot()` | Context-aware conversational Copilot answering user questions about their imported portfolio diagnosis and rebalancing trades. | `backend/api/v1/diagnosis.py`, `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/factors.py` | `get_equity_factors()` | Dynamically retrieves fundamental metrics for any NSE/BSE listed stock. | `backend/agent/nodes.py`, `backend/agent/tools.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/portfolio_engine/factors.py` | `determine_optimal_holding_count()` | Dynamically calculates the mathematically optimal number of holdings based on: 1. | `backend/agent/nodes.py`, `backend/portfolio_engine/service.py` |
| `backend/portfolio_engine/feasibility.py` | class `FeasibilityCheckResult` | No description | not statically determined |
| `backend/portfolio_engine/feasibility.py` | `check_portfolio_feasibility()` | Deterministically evaluates whether the requested portfolio can be constructed with the available data, eligible universe, and active policy... | `backend/agent/nodes.py` |
| `backend/portfolio_engine/math_engine.py` | `calculate_earnings_yield()` | Computes Earnings Yield (E/P). | not statically determined |
| `backend/portfolio_engine/math_engine.py` | `calculate_cagr()` | Computes Compounded Annual Growth Rate (CAGR). | not statically determined |
| `backend/portfolio_engine/math_engine.py` | `calculate_beta_and_volatility()` | Treats Systematic Beta and Total Volatility as distinct risk measures: Beta: Cov(R_i, R_m) / Var(R_m) Total Volatility: Std(R_i) * sqrt(252)... | not statically determined |
| `backend/portfolio_engine/math_engine.py` | `winsorize_and_zscore()` | Robust sector-relative normalization: Handles small sample sizes: if N < 3, returns neutral 0.0 scores with notice Handles zero variance: if... | not statically determined |
| `backend/portfolio_engine/math_engine.py` | `calculate_quality_factor()` | Computes a combined corporate quality factor score in [-1.0, 1.0]. | not statically determined |
| `backend/portfolio_engine/math_engine.py` | `compute_expected_annual_return()` | Computes expected annual return strictly in percentage units (% annualized). | not statically determined |
| `backend/portfolio_engine/mode_b_strategy.py` | `check_mode_b_availability()` | Fails closed when PostgreSQL lacks multi-year Point-in-Time (`reported_at`) filings, historical index membership, or historical VIX/Nifty re... | `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py` |
| `backend/portfolio_engine/mode_b_strategy.py` | `_score_pit_candidate()` | Computes pure deterministic Point-in-Time alpha score in [0.05, 0.98]. | not statically determined |
| `backend/portfolio_engine/mode_b_strategy.py` | `compute_mode_b_weights_as_of()` | Computes target portfolio weights and cash reserve strictly as-of `signal_date` using: Index constituents active on `signal_date` NSE XBRL f... | `backend/portfolio_engine/backtest_engine.py` |
| `backend/portfolio_engine/monitoring_service.py` | class `PortfolioMonitoringService` | Computes real-time dynamic portfolio revaluations, drifts, and health metrics. | not statically determined |
| `backend/portfolio_engine/monitoring_service.py` | `PortfolioMonitoringService.get_latest_prices_batch()` | Retrieves latest available market quotes for a batch of symbols. | not statically determined |
| `backend/portfolio_engine/monitoring_service.py` | `PortfolioMonitoringService.monitor_native_portfolio()` | Calculates dynamic valuation, current weights, and drift for a native Lucid PortfolioVersion. | `backend/api/v1/portfolios.py`, `backend/portfolio_engine/rebalancing_service.py`, `backend/services/monitoring_scheduler.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `is_hypothetical_query()` | Checks whether the user input is a hypothetical what-if question. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `detect_prompt_injection()` | Detects untrusted instruction-override attempts inside user free-text. | `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `split_preserving_numbers()` | Splits text into clauses on sentences/conjunctions without splitting decimals, Rs., or comma-formatted numbers. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `_strip_non_monetary_context()` | Removes age, target retirement/goal age, birth year, calendar target year, experience duration, share counts, and horizon duration tokens be... | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `parse_indian_currency_amount()` | Extracts a monetary amount from natural language text using explicit currency/scale cues. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `_extract_clause_monetary_value()` | Parses exact or negative monetary amounts inside a focused clause. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `_extract_range_from_clause()` | Detects monetary range such as '₹2–3 lakh' or 'between 1 lakh and 2 lakh'. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_financial_money_breakdown()` | Distinguishes investable capital (one-time, monthly, quarterly, annual, hybrid, range), undecided/refused/invalid states, monthly/annual sal... | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `parse_contribution_type()` | Backward-compatible wrapper returning (contribution_type, initial_lump_sum, monthly_contribution). | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `_mask_non_horizon_numeric_spans()` | Replaces non-horizon numeric durations/ages (user age, birth year, target retirement age, experience duration, emergency reserves, historica... | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_investment_horizon_detailed()` | Extracts investment horizon strictly from explicit duration/calendar-target evidence. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `parse_investment_horizon()` | Backward-compatible helper returning investment horizon in months cleanly without age/experience leakage. | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `is_horizon_explicitly_undecided()` | Return True when a clause explicitly states the investor is undecided or unsure about time horizon. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `_mask_non_investment_sector_nouns()` | Replaces sector words appearing inside occupations ('software architect'), bank reserve accounts ('bank FDs'), or generic non-sector idioms ... | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_sectors_detailed()` | Comprehensive sector preference & restriction parser. | `backend/api/v1/profile.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_sectors_and_restrictions()` | Backward-compatible helper returning (preferred_sectors, excluded_sectors, soft_exposure_limits). | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_sectors_from_text()` | Backward-compatible helper returning (preferred_sectors, excluded_sectors). | not statically determined |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_experience_years()` | Extracts explicit years of investing/market experience separately from investment horizon. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_personal_details()` | Extracts voluntarily stated personal details (name, age, DOB, age range, target retirement age, occupation, obligations). | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_multiple_goals()` | Detects explicitly stated financial goals and their individual horizons/targets. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_existing_holdings()` | Extracts existing equity holdings from freeform text via CompanyResolutionService. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_preferred_securities()` | Extracts positive company/ticker inclusions via CompanyResolutionService. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_ambiguous_security_mentions()` | Detects ambiguous group/umbrella names in exclusion clauses (e.g. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_excluded_securities()` | Extracts explicitly excluded stocks/companies via CompanyResolutionService. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_sector_constraints()` | Extracts quantitative sector allocation constraints (e.g. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_normalizers.py` | `extract_portfolio_constraints_and_style()` | Extracts advanced portfolio constraints (single-stock cap, sector cap, return/vol targets, cap-tier, rebalancing). | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_profile_extractor.py` | class `LLMExtractionUnavailableError` | Raised when strict LLM extraction is required and the provider fails or returns invalid output. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | class `_LLMGoalPayload` | No description | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | class `_LLMExtractionPayload` | Strictly typed validation contract for raw Gemini JSON responses (rejects wrong types cleanly). | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `compute_input_fingerprint()` | Produces a deterministic SHA-256 fingerprint for exact input + mode deduplication. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `_split_text_for_chunked_extraction()` | Splits long investor inputs at sentence/paragraph boundaries without cutting numbers/constraints. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `_normalize_canonical_sector()` | Map an informal sector term to Lucid's canonical sector name, recording unrecognized values in `unknown_sink`. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `deterministic_extract_investor_profile()` | High-fidelity deterministic extraction engine with strict non-fabrication rules. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `_sanitize_unsupported_claims()` | Strips unverified financial guarantees or compliance overclaims injected by LLM. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `_verify_sector_span_present()` | Prevents hallucinated sector preferences (e.g. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `_invoke_llm_for_chunk()` | Invokes configured Gemini model on a bounded untrusted chunk using the central prompt registry. | not statically determined |
| `backend/portfolio_engine/nlp_profile_extractor.py` | `extract_investor_profile_nlp()` | Main stateless extraction pipeline: 1. | `backend/api/v1/profile.py`, `backend/portfolio_engine/conversational_assistant.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `extract_experience_from_text()` | Extracts investment experience & duration strictly from explicit evidence; never equates age to experience. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `extract_emergency_and_liquidity()` | Extracts emergency reserve status, months covered, liquidity timeframe, and source span. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `detect_contradictions()` | Detects financial, horizon-liquidity, tolerance-capacity, and experience contradictions. | not statically determined |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `_extract_stated_risk_tolerance()` | Extracts ONLY explicitly stated psychological risk tolerance / drawdown comfort. | not statically determined |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `evaluate_separated_risk_assessment()` | Deterministically computes separated: 1. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `evaluate_completeness_and_clarifications()` | Deterministically computes missing fields, ambiguities, prioritized clarification questions, completion_status, and strict portfolio-generat... | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `map_profile_to_questionnaire_options()` | Translates ONLY explicitly evidenced investor profile fields into RiskQuestion / RiskQuestionOption UUIDs. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `compute_saved_profile_diff()` | Computes explicit differences between the confirmed user profile and the current unconfirmed draft. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `apply_continuation_update()` | Combines an existing draft profile with an explicit continuation follow-up. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/nlp_suitability_engine.py` | `merge_profile_with_extracted_data()` | Explicit merge helper used for manual questionnaire overrides or explicit continuation mode. | `backend/api/v1/profile.py` |
| `backend/portfolio_engine/optimizer.py` | `_sector_constrained_fallback()` | Deterministically computes an equal/balanced allocation that strictly satisfies BOTH individual stock bounds (w_i <= max_stock_frac) AND sec... | not statically determined |
| `backend/portfolio_engine/optimizer.py` | `optimize_portfolio_allocations()` | Computes optimal allocation weights among eligible candidates. | `backend/agent/nodes.py`, `backend/portfolio_engine/alternatives_service.py`, `backend/portfolio_engine/backtest.py` |
| `backend/portfolio_engine/policy.py` | class `RuleCategory` | No description | not statically determined |
| `backend/portfolio_engine/policy.py` | class `PolicyRule` | No description | not statically determined |
| `backend/portfolio_engine/policy.py` | class `RiskProfileBenchmark` | No description | not statically determined |
| `backend/portfolio_engine/policy.py` | `get_policy_rule()` | Retrieves an authoritative policy rule by its ID. | not statically determined |
| `backend/portfolio_engine/policy.py` | `get_risk_profile_policy()` | Retrieves the authoritative risk profile benchmark policy. | `backend/agent/nodes.py`, `backend/agent/tools.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/portfolio_engine/policy.py` | `get_portfolio_policy_limits()` | Returns unified, configurable risk policy limits for portfolio generation, monitoring, diagnosis, Critic, and rebalancing. | `backend/portfolio_engine/monitoring_service.py` |
| `backend/portfolio_engine/rebalancing_service.py` | class `RebalancingService` | Orchestrates drift threshold evaluation, whole-share trade previews, and notification alerts. | not statically determined |
| `backend/portfolio_engine/rebalancing_service.py` | `RebalancingService.evaluate_native_rebalancing()` | Evaluates drift for a native portfolio version. | `backend/api/v1/portfolios.py`, `backend/services/monitoring_scheduler.py` |
| `backend/portfolio_engine/regime_context_service.py` | `get_regime_aware_context()` | Maps the active market regime (VIX + Nifty 50 50/200-DMA trend) to historical Indian precedent regimes and actionable portfolio construction... | `backend/api/v1/market_data.py` |
| `backend/portfolio_engine/regime_context_service.py` | `compute_portfolio_crisis_replay()` | Replays a generated PortfolioVersion across historical Indian crisis episodes using holding-level beta and sector sensitivity multipliers. | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/risk_metrics.py` | `_compute_empirical_moments()` | Computes annualized mean returns (%) and annualized covariance matrix (%^2) from aligned DB MarketPrice histories when all symbols share >= ... | `backend/portfolio_engine/optimizer.py` |
| `backend/portfolio_engine/risk_metrics.py` | `compute_portfolio_metrics()` | Computes deterministic key risk and return metrics for a set of allocations. | `backend/agent/nodes.py`, `backend/diagnosis/service.py`, `backend/portfolio_engine/alternatives_service.py` |
| `backend/portfolio_engine/service.py` | class `PortfolioEngineService` | End-to-end deterministic portfolio calculation and validation service. | `backend/diagnosis/service.py`, `scripts/demo_academic_workflow.py` |
| `backend/portfolio_engine/service.py` | `PortfolioEngineService.generate_portfolio()` | Executes the full deterministic portfolio calculation pipeline. | `backend/diagnosis/service.py`, `scripts/build_lld_document.py`, `scripts/demo_academic_workflow.py` |
| `backend/portfolio_engine/service.py` | `PortfolioEngineService._build_explanations()` | Generates evidence-backed structured explanation cards. | not statically determined |
| `backend/portfolio_engine/stock_why_service.py` | `_safe_float()` | Convert `val` to float safely, returning `default` for None or unparseable values. | `backend/portfolio_engine/diagnosis_copilot_service.py` |
| `backend/portfolio_engine/stock_why_service.py` | `generate_stock_why_explanation()` | Assembles a comprehensive 10-section equity research analysis for a specific stock holding in a given portfolio version. | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/stock_why_service.py` | `chat_stock_why_assistant()` | Handles interactive follow-up questions about a specific stock holding while strictly preserving the stock context and portfolio math. | `backend/api/v1/portfolios.py` |
| `backend/portfolio_engine/transaction_costs.py` | class `ExchangeCode` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `TransactionSide` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `BrokerageModel` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `BrokerProfile` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `StatutoryFeeSchedule` | Effective-dated centralized Indian equity delivery statutory & exchange tariff schedule. | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `DPFeeSchedule` | Effective-dated Depository Participant (broker + depository + GST) charge record. | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `_round2()` | Rounds a decimal value strictly to 2 decimal places using standard half-up rounding. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/portfolio_engine/transaction_costs.py` | `_make_dp_schedule()` | Construct a `DPFeeSchedule` model from a seed tuple, computing base fee, 18% GST, and total charge. | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `resolve_dp_charge_schedule()` | Resolves the effective-dated DP fee schedule without inferring personal attributes from user profiles. | `backend/api/v1/backtests.py`, `broker_app/main.py` |
| `backend/portfolio_engine/transaction_costs.py` | `resolve_bse_exchange_rate()` | Resolves BSE equity transaction charge rate according to security group, exclusivity flag, dated historical classification, and client-facin... | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `build_custom_broker_profile()` | Resolves a named or custom broker tariff profile. | `backend/portfolio_engine/backtest_engine.py` |
| `backend/portfolio_engine/transaction_costs.py` | `get_active_statutory_schedule()` | Returns the statutory tariff schedule effective on `as_of` (defaults to today). | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `build_historical_fee_schedule_seed_rows()` | Builds canonical non-overlapping historical schedule rows for PostgreSQL persistence. | `backend/alembic/versions/b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py`, `backend/api/v1/backtests.py` |
| `backend/portfolio_engine/transaction_costs.py` | class `ItemizedTradeCost` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `TransactionCostBreakdown` | No description | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | class `TransactionCostEngine` | Computes effective-dated, exchange-aware, group-aware, and DP-grouped Indian equity delivery costs. | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `TransactionCostEngine._compute_brokerage()` | Compute order brokerage from the broker's pricing model, capped by any per-order limit and SEBI ceiling. | not statically determined |
| `backend/portfolio_engine/transaction_costs.py` | `TransactionCostEngine.calculate_transaction_costs()` | Calculates itemized and aggregate Indian equity delivery transaction costs using schedules effective on `as_of`, separate NSE tx/IPFT compon... | `backend/portfolio_engine/backtest_engine.py`, `scripts/build_lld_document.py` |
| `backend/portfolio_engine/transaction_costs.py` | `estimate_indian_equity_transaction_costs()` | Backwards-compatible helper function for existing services and test callers. | `backend/agent/nodes.py`, `backend/diagnosis/service.py`, `backend/portfolio_engine/rebalancing_service.py` |
| `backend/portfolio_engine/validators.py` | class `PortfolioValidator` | Validates candidate allocations against all mathematical, diversification, and regulatory constraints. | `backend/agent/nodes.py`, `backend/portfolio_engine/service.py` |
| `backend/portfolio_engine/validators.py` | `PortfolioValidator.validate_portfolio()` | Runs comprehensive validation. | `backend/agent/nodes.py`, `backend/portfolio_engine/service.py` |
| `backend/schemas/__init__.py` | class `RiskCategory` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `UserProfileBase` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `UserProfileUpdate` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `ChangePasswordRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `UserProfileRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `UserProfileVersionRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `AppUserRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `RequestVerificationRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `VerifyCodeRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `ForgotPasswordRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `ResetPasswordRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `LoginRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `FinancialGoalBase` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `FinancialGoalCreate` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `FinancialGoalUpdate` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `FinancialGoalRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `RiskQuestionOptionRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `RiskQuestionRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `RiskAnswerSubmit` | No description | `backend/api/v1/profile.py` |
| `backend/schemas/__init__.py` | class `RiskAssessmentSubmit` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `RiskAssessmentRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `MarketPriceRecord` | No description | not statically determined |
| `backend/schemas/__init__.py` | `MarketPriceRecord.validate_positive_close()` | Reject zero or negative closing prices before ingestion or optimization. | not statically determined |
| `backend/schemas/__init__.py` | class `IngestionRunRead` | No description | `backend/api/v1/market_data.py` |
| `backend/schemas/__init__.py` | class `PortfolioPreferences` | No description | not statically determined |
| `backend/schemas/__init__.py` | `PortfolioPreferences._merge_security_exclusion_aliases()` | Fold legacy `excluded_securities` entries into `excluded_instruments` without case-insensitive duplicates. | not statically determined |
| `backend/schemas/__init__.py` | class `PortfolioGenerationRequestCreate` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `PortfolioGenerationRequestRead` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `PortfolioHoldingItem` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `PortfolioValidationItem` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `RecommendationExplanationItem` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `PortfolioVersionDetail` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `PortfolioVersionSummaryItem` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `PortfolioSummary` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/__init__.py` | class `ScenarioRunRequest` | No description | not statically determined |
| `backend/schemas/__init__.py` | class `ScenarioRunResult` | No description | `backend/api/v1/portfolios.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractionStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ValidationStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `FieldCompletenessStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ContributionType` | No description | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/schemas/nlp_profile.py` | class `ContributionFrequency` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `CapitalAvailabilityStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `HorizonCategory` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `RiskCategoryEnum` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `SectorPreferenceMode` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ProfileCompletionStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `RiskAssessmentStatus` | No description | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ExtractedFieldMeta` | Evidence and provenance metadata for each extracted investor parameter. | `backend/portfolio_engine/nlp_profile_extractor.py`, `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedPersonalDetails` | Voluntarily stated personal context (never used alone to infer risk, sectors, or investment horizon). | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedGoalItem` | Structured financial goal extracted from conversation or text. | `backend/portfolio_engine/nlp_normalizers.py`, `backend/portfolio_engine/nlp_profile_extractor.py`, `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | `ExtractedGoalItem.target_horizon_months()` | Expose `horizon_months` under the legacy `target_horizon_months` alias. | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ExtractedExistingHolding` | Existing stock or portfolio holding mentioned by the investor. | `backend/portfolio_engine/nlp_normalizers.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedCapitalDetails` | Investment capital, recurring contribution schedule, income, and liquidity constraints. | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedRiskDetails` | Explicitly separates: 1. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedSecurityPreference` | Specific stock/security preferred or excluded by the investor. | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedSectorConstraint` | Quantitative sector exposure constraint extracted from natural language. | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `ConditionalConstraintItem` | Conditional or qualified requirement preserving nuance rather than forcing binary inclusion/exclusion. | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedInvestmentPreferences` | Preferences vs strict negative exclusions with explicit preference mode. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/schemas/nlp_profile.py` | class `ExtractedInvestorExperience` | Investment knowledge and market experience level (never fabricated or equated to investment horizon). | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `MappedQuestionnaireAnswerItem` | Direct mapping to existing RiskQuestion & RiskQuestionOption in PostgreSQL. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `ContradictionItem` | Identified conflict in investor requirements. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | `ContradictionItem.code()` | Expose `conflict_code` under the shorter `code` alias. | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ClarificationQuestionItem` | Targeted contextual follow-up prompt for missing, ambiguous, or conflicting fields. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `UnsupportedRequirementItem` | Requirements explicitly mentioned by user that fall outside Lucid's equity delivery engine scope. | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/schemas/nlp_profile.py` | class `SavedProfileDiffItem` | Explicit difference between existing user-confirmed profile data and current draft. | `backend/portfolio_engine/nlp_suitability_engine.py` |
| `backend/schemas/nlp_profile.py` | class `StructuredInvestorProfile` | Authoritative, validated investor profile draft generated from natural language. | `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/schemas/nlp_profile.py` | `StructuredInvestorProfile.missing_fields()` | Return field metadata entries that are unprovided, undecided, declined, ambiguous, invalid, or need confirmation. | not statically determined |
| `backend/schemas/nlp_profile.py` | `StructuredInvestorProfile.effective_investable_capital()` | Returns explicitly specified investable capital without inventing a synthetic fallback. | `backend/api/v1/profile.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/schemas/nlp_profile.py` | `StructuredInvestorProfile.to_extracted_profile_dict()` | Flatten this structured profile into the legacy dictionary format consumed by API responses and onboarding UI. | `backend/api/v1/profile.py` |
| `backend/schemas/nlp_profile.py` | `StructuredInvestorProfile.get()` | Return `__getitem__(item)` or `default` if the key or attribute is missing. | not statically determined |
| `backend/schemas/nlp_profile.py` | class `NaturalLanguageProfileRequest` | Request payload for stateless-by-default or explicit-continuation NLP profile extraction. | not statically determined |
| `backend/schemas/nlp_profile.py` | `NaturalLanguageProfileRequest.check_length_only()` | Enforce `MAX_NLP_INPUT_LENGTH` without altering or rejecting unusual user wording. | not statically determined |
| `backend/schemas/nlp_profile.py` | class `NaturalLanguageProfileResponse` | Structured extraction response with full traceability, completeness, and diff visibility. | `backend/api/v1/profile.py` |
| `backend/schemas/nlp_profile.py` | class `ProfileDraftConfirmRequest` | Explicit confirmation payload to apply reviewed draft (plus optional manual edits) to confirmed user profile. | not statically determined |
| `backend/schemas/nlp_profile.py` | class `ProfileDraftSaveRequest` | Saves an incomplete or undecided-capital draft for later completion without generating a portfolio. | not statically determined |
| `backend/seed/seed_market_universe.py` | `seed_market_universe()` | Seeds Indian equities universe and populates price history. | not statically determined |
| `backend/seed/seed_questionnaire.py` | `seed_risk_questions()` | Seeds or updates the risk assessment questionnaire. | `database/seed_reference_data.py`, `scripts/init_database.py` |
| `backend/services/account_deletion_service.py` | `delete_investor_portfolio()` | Deletes an individual InvestorPortfolio and all child entities in strict dependency order to satisfy all database RESTRICT foreign key const... | `backend/api/v1/portfolios.py` |
| `backend/services/account_deletion_service.py` | `delete_existing_portfolio()` | Deletes an imported/diagnosed portfolio and its holdings, diagnosis results, and rebalance suggestions in strict cascade order. | `backend/api/v1/diagnosis.py` |
| `backend/services/account_deletion_service.py` | `export_user_account_data()` | Compiles a comprehensive, structured JSON export of all data associated with the investor for GDPR/SEBI compliance and personal records. | `backend/api/v1/auth.py`, `backend/api/v1/profile.py` |
| `backend/services/account_deletion_service.py` | `delete_user_account()` | Permanently deletes a Lucid account and completely cascades deletion across all dependent tables, caches, files, and authentication tokens. | `backend/api/v1/auth.py`, `backend/api/v1/profile.py` |
| `backend/services/company_resolution_service.py` | class `MatchType` | No description | not statically determined |
| `backend/services/company_resolution_service.py` | class `CandidateMatch` | No description | not statically determined |
| `backend/services/company_resolution_service.py` | class `CompanyResolutionResult` | No description | not statically determined |
| `backend/services/company_resolution_service.py` | class `ResolvedCompanyEntity` | No description | not statically determined |
| `backend/services/company_resolution_service.py` | `normalize_company_name()` | Cleans company name for fuzzy and exact matching by stripping corporate suffixes, legal entity descriptors, and punctuation. | not statically determined |
| `backend/services/company_resolution_service.py` | class `SecurityMasterRepository` | In-memory indexed security master loaded from database and exchange registry. | not statically determined |
| `backend/services/company_resolution_service.py` | `SecurityMasterRepository.ensure_initialized()` | Lazily populate the in-memory security indexes from PostgreSQL on first lookup. | not statically determined |
| `backend/services/company_resolution_service.py` | `SecurityMasterRepository.refresh_index()` | Loads all active securities from PostgreSQL and builds search indexes. | not statically determined |
| `backend/services/company_resolution_service.py` | `SecurityMasterRepository.get_by_symbol()` | Look up security metadata by ticker symbol (case-insensitive), initializing indexes if needed. | not statically determined |
| `backend/services/company_resolution_service.py` | `SecurityMasterRepository.get_by_isin()` | Look up security metadata by ISIN (case-insensitive), preferring NSE alphabetic tickers over numeric BSE codes. | not statically determined |
| `backend/services/company_resolution_service.py` | `SecurityMasterRepository.search_candidates()` | Performs token and substring search across all indexed securities. | `backend/api/v1/market_data.py`, `broker_app/main.py` |
| `backend/services/company_resolution_service.py` | class `CompanyResolutionService` | High-level entity resolution engine for resolving user strings, company aliases, and natural-language mentions into validated security ident... | not statically determined |
| `backend/services/company_resolution_service.py` | `CompanyResolutionService.resolve_company()` | Dynamically resolves a single company query into a validated security identity. | `backend/api/v1/diagnosis.py`, `backend/api/v1/market_data.py`, `backend/market_data/historical_data_service.py` |
| `backend/services/company_resolution_service.py` | `CompanyResolutionService.extract_and_resolve_companies_from_text()` | Scans freeform natural language for company and ticker mentions, extracts candidate spans, and resolves each entity dynamically. | `backend/api/v1/market_data.py`, `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/services/exchange_registry.py` | `clean_equity_symbol()` | Normalize input equity ticker to uppercase clean symbol. | `backend/api/v1/links.py`, `backend/services/company_resolution_service.py` |
| `backend/services/exchange_registry.py` | `get_canonical_nse_announcements_url()` | Generate guaranteed canonical NSE corporate filings announcements URL. | not statically determined |
| `backend/services/exchange_registry.py` | `get_canonical_nse_results_url()` | Generate canonical NSE financial results disclosures URL. | not statically determined |
| `backend/services/exchange_registry.py` | `get_canonical_nse_quote_url()` | Generate canonical NSE stock quote overview URL. | not statically determined |
| `backend/services/exchange_registry.py` | `get_canonical_bse_announcements_url()` | Generate canonical BSE corporate announcements URL. | not statically determined |
| `backend/services/exchange_registry.py` | `get_canonical_bse_quote_url()` | Generate canonical BSE stock quote overview URL. | not statically determined |
| `backend/services/exchange_registry.py` | `resolve_stock_filings()` | Produce a complete, verified exchange filings descriptor for any Indian equity. | `backend/api/v1/links.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/stock_why_service.py` |
| `backend/services/financial_number_parser.py` | class `SemanticUnit` | No description | not statically determined |
| `backend/services/financial_number_parser.py` | class `SemanticType` | No description | not statically determined |
| `backend/services/financial_number_parser.py` | class `ComparisonOperator` | No description | not statically determined |
| `backend/services/financial_number_parser.py` | class `ParsedNumericValue` | No description | not statically determined |
| `backend/services/financial_number_parser.py` | `words_to_number()` | Parses complex natural-language word numbers like: 'one lakh twenty-five thousand' -> 125,000 'two crore fifty lakh' -> 25,000,000 'three hu... | `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/services/financial_number_parser.py` | class `FinancialNumberParser` | Context-aware financial number parser for Indian and global retail fintech. | not statically determined |
| `backend/services/financial_number_parser.py` | `FinancialNumberParser.parse_single_magnitude_expression()` | Parses a standalone or currency-prefixed magnitude expression, e.g.: '2.5 lakh' -> (250000.0, 'Lakh') '1.5 crore' -> (15000000.0, 'Crore') '... | not statically determined |
| `backend/services/financial_number_parser.py` | `FinancialNumberParser.extract_numerical_context()` | Infers whether a number represents a currency amount, percentage, share quantity, or investment horizon. | not statically determined |
| `backend/services/financial_number_parser.py` | `FinancialNumberParser.parse_expression()` | Main entry point for parsing any financial or quantitative expression. | `backend/api/v1/market_data.py`, `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/services/link_verification_service.py` | class `LinkStatus` | No description | not statically determined |
| `backend/services/link_verification_service.py` | class `ResourceType` | No description | not statically determined |
| `backend/services/link_verification_service.py` | class `LinkMetadata` | No description | not statically determined |
| `backend/services/link_verification_service.py` | `LinkMetadata.to_dict()` | Serialize this link metadata record to a JSON-safe dict with enum values converted to strings. | `backend/api/v1/links.py` |
| `backend/services/link_verification_service.py` | class `LinkVerificationService` | Production-grade URL verification engine with rate-limit friendly caching, soft-404 detection, and resilient exchange fallback resolution. | `scripts/build_lld_document.py` |
| `backend/services/link_verification_service.py` | `LinkVerificationService._determine_resource_type()` | Classify a URL and HTTP content type into PDF, CSV, exchange portal, regulatory filing, or HTML page. | not statically determined |
| `backend/services/link_verification_service.py` | `LinkVerificationService._detect_soft_404()` | Examine HTML page content for hidden 404 indicators where HTTP response is 200. | not statically determined |
| `backend/services/link_verification_service.py` | `LinkVerificationService._validate_public_external_target()` | Prevents SSRF by blocking loopback, link-local, metadata, and private RFC1918 addresses. | not statically determined |
| `backend/services/link_verification_service.py` | `LinkVerificationService.verify_url()` | Validate single URL with redirect tracking, status classification, and caching. | `backend/api/v1/links.py` |
| `backend/services/link_verification_service.py` | `LinkVerificationService.verify_batch()` | Verify list of items with keys: 'url', optional 'display_label', optional 'fallback_url'. | `backend/api/v1/links.py` |
| `backend/services/llm_governance.py` | `_estimate_token_rates()` | Return estimated `(input_usd_per_1m, output_usd_per_1m)` token tariffs for a model name. | not statically determined |
| `backend/services/llm_governance.py` | class `LLMGovernanceManager` | Thread-safe quota guard, circuit breaker, and token/cost telemetry tracker. | not statically determined |
| `backend/services/llm_governance.py` | `LLMGovernanceManager._reset_locked()` | Clear circuit-breaker state and daily telemetry counters (caller must hold `self._lock`). | not statically determined |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.sync_from_settings()` | Synchronizes governance limits from runtime Settings across every LLM entry point. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager._roll_day_if_needed_locked()` | Reset daily counters and budget/quota breakers when the UTC date advances (caller must hold `self._lock`). | not statically determined |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.reset()` | Resets all circuit breaker and daily usage counters (intended for isolated unit tests). | `backend/middleware/rate_limit.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.is_available()` | Returns (True, None) if a live LLM request is permitted, else (False, fallback_reason) so callers switch deterministically immediately. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.classify_error()` | Maps raw SDK exceptions to deterministic internal failure reasons. | not statically determined |
| `backend/services/llm_governance.py` | `LLMGovernanceManager._extract_tokens()` | Extracts (input_tokens, output_tokens) across LangChain response metadata variants. | not statically determined |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.record_attempt()` | Increment daily attempted request counters globally and for `user_id` if provided. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.record_success()` | Record token usage and estimated USD cost for a successful LLM call, closing the circuit breaker. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.record_failure()` | Classify an LLM exception, open the circuit breaker on quota/auth/rate/outage errors, and return the reason code. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.record_fallback()` | Increment the daily fallback counter and record the reason and UTC timestamp. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py` |
| `backend/services/llm_governance.py` | `LLMGovernanceManager.get_status()` | Return a thread-safe snapshot of circuit-breaker state, remaining cooldown, and daily token/cost telemetry. | `backend/main.py` |
| `backend/services/llm_governance.py` | `extract_llm_response_text()` | Normalizes plain string or Gemini 3/4 structured content-block outputs into clean text. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `backend/portfolio_engine/nlp_profile_extractor.py` |
| `backend/services/llm_governance.py` | `build_chat_gemini_llm()` | Builds a ChatGoogleGenerativeAI instance honoring configured model, thinking_level, and timeout. | `backend/agent/nodes.py`, `backend/portfolio_engine/conversational_assistant.py`, `scripts/test_gemini_live.py` |
| `backend/services/market_data_scheduler.py` | `is_nse_trading_day()` | Returns True for Mon-Fri dates not listed in official NSE/BSE exchange holidays. | not statically determined |
| `backend/services/market_data_scheduler.py` | `get_last_completed_nse_trading_day()` | Returns the most recent NSE/BSE trading day whose official EOD settlement has completed. | not statically determined |
| `backend/services/market_data_scheduler.py` | `evaluate_sync_need()` | Determines whether a market-data sync should run right now and why. | not statically determined |
| `backend/services/market_data_scheduler.py` | `collect_active_listings_for_sync()` | Collects NSE and BSE listings (active by default, or also suspended/delisted when `include_inactive_historical=True` for survivorship-bias-f... | not statically determined |
| `backend/services/market_data_scheduler.py` | `_to_clean_float()` | Convert a scalar or pandas Series element to a finite float, returning None if missing or non-finite. | not statically determined |
| `backend/services/market_data_scheduler.py` | `_extract_bars_from_frame()` | Extract normalized daily OHLCV dicts from a yfinance DataFrame, enforcing OHLC check invariants after rounding. | not statically determined |
| `backend/services/market_data_scheduler.py` | `_download_yahoo_batch()` | Downloads OHLCV daily bars for a batch of Yahoo Finance tickers. | not statically determined |
| `backend/services/market_data_scheduler.py` | `_refresh_benchmark_tri_safe()` | Refresh trailing 14-day Nifty 50/500 TRI series without failing the main stock price sync on errors. | not statically determined |
| `backend/services/market_data_scheduler.py` | `run_market_data_sync_cycle()` | Synchronizes recent daily OHLCV prices for all active NSE & BSE listings into PostgreSQL `market_prices` (`yfinance_historical`), enforces d... | `backend/api/v1/market_data.py`, `scripts/sync_market_prices.py` |
| `backend/services/market_data_scheduler.py` | `get_market_data_scheduler_status()` | Returns real-time status, schedule configuration, and latest ingestion run metrics. | `backend/api/v1/market_data.py` |
| `backend/services/market_data_scheduler.py` | class `BackgroundMarketDataScheduler` | Asynchronous background cron/scheduler refreshing NSE & BSE market prices. | `backend/main.py` |
| `backend/services/market_data_scheduler.py` | `BackgroundMarketDataScheduler._run_cycle_sync()` | Run one price-sync cycle inside a worker-owned DB session and optionally refresh up to 25 company fundamentals. | `backend/services/monitoring_scheduler.py` |
| `backend/services/market_data_scheduler.py` | `BackgroundMarketDataScheduler._run_loop()` | Sleep for the startup delay, then execute sync cycles in a worker thread on each interval until stopped. | `backend/services/monitoring_scheduler.py` |
| `backend/services/market_data_scheduler.py` | `BackgroundMarketDataScheduler.start()` | Start the background asyncio task if an event loop is running and the scheduler is not already active. | `backend/diagnosis/cas_parser.py`, `backend/main.py`, `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/services/market_data_scheduler.py` | `BackgroundMarketDataScheduler.stop()` | Mark the scheduler stopped and cancel its running asyncio background task. | not statically determined |
| `backend/services/market_data_scheduler.py` | `BackgroundMarketDataScheduler.is_running()` | Return True while the background market-data scheduler is marked active. | `backend/services/monitoring_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `try_acquire_scheduler_lock()` | Attempts to acquire a distributed session-level PostgreSQL advisory lock. | `backend/services/market_data_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `release_scheduler_lock()` | Releases the distributed PostgreSQL advisory lock if held. | `backend/services/market_data_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `get_current_ist_time()` | Returns the current wall-clock time in Indian Standard Time (IST). | not statically determined |
| `backend/services/monitoring_scheduler.py` | `is_indian_market_hours()` | Checks if the given time (or current time) falls within official NSE/BSE trading hours: Monday to Friday, 09:15 to 15:30 IST, excluding offi... | `backend/services/market_data_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `get_scheduler_status()` | Returns real-time health and execution status of the background monitoring scheduler. | `backend/api/v1/portfolios.py` |
| `backend/services/monitoring_scheduler.py` | `run_all_active_portfolios_monitoring()` | Scans all active investor portfolios in PostgreSQL. | `backend/api/v1/portfolios.py` |
| `backend/services/monitoring_scheduler.py` | class `BackgroundMonitoringScheduler` | Asynchronous background scheduler for unattended portfolio monitoring. | `backend/main.py`, `scripts/build_api_diagrams.py`, `scripts/build_lld_document.py` |
| `backend/services/monitoring_scheduler.py` | `BackgroundMonitoringScheduler._run_cycle_sync()` | Owns the SQLAlchemy Session lifecycle strictly inside the worker thread. | `backend/services/market_data_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `BackgroundMonitoringScheduler._run_loop()` | Run unattended portfolio monitoring sweeps in a worker thread every `interval_seconds` until stopped. | `backend/services/market_data_scheduler.py` |
| `backend/services/monitoring_scheduler.py` | `BackgroundMonitoringScheduler.start()` | Start the background monitoring task if an event loop is running and it is not already active. | `backend/diagnosis/cas_parser.py`, `backend/main.py`, `backend/portfolio_engine/nlp_normalizers.py` |
| `backend/services/monitoring_scheduler.py` | `BackgroundMonitoringScheduler.stop()` | Mark the monitoring scheduler stopped and cancel its background asyncio task. | not statically determined |
| `backend/services/monitoring_scheduler.py` | `BackgroundMonitoringScheduler.is_running()` | Return True while the background monitoring scheduler is marked active. | `backend/services/market_data_scheduler.py` |
| `backend/services/news_risk_monitor.py` | `classify_article_risk()` | Classifies a news item for corporate scandal or regulatory risk. | not statically determined |
| `backend/services/news_risk_monitor.py` | `_parse_entry_published_at()` | Parses RSS entry publication time into timezone-aware UTC datetime. | not statically determined |
| `backend/services/news_risk_monitor.py` | `_normalize_company_phrase()` | Lowercase a company name and strip common corporate suffixes so news text matches cleanly. | not statically determined |
| `backend/services/news_risk_monitor.py` | `_build_symbol_matcher()` | Build uppercase ticker and normalized company-name lookup maps (names >= 6 chars) for article matching. | not statically determined |
| `backend/services/news_risk_monitor.py` | `_match_symbols_in_text()` | Matches known NSE/BSE ticker symbols and company names referenced in an article. | not statically determined |
| `backend/services/news_risk_monitor.py` | `_fetch_and_ingest_live_rss_risks()` | Live RSS news fetcher and classifier for Indian equity risk headlines. | not statically determined |
| `backend/services/news_risk_monitor.py` | `scan_corporate_news_risks()` | Audits recent news and exchange disclosures for corporate scandals, SEBI actions, defaults, and adverse governance flags across the universe... | `backend/agent/tools.py`, `backend/api/v1/market_data.py` |
| `backend/services/notification_service.py` | class `NotificationService` | Manages user-scoped notifications and alert delivery. | `scripts/build_lld_document.py` |
| `backend/services/notification_service.py` | `NotificationService.create_notification()` | Creates and persists a notification with deduplication cooldown. | `backend/portfolio_engine/monitoring_service.py`, `backend/portfolio_engine/rebalancing_service.py`, `backend/services/news_risk_monitor.py` |
| `backend/services/notification_service.py` | `NotificationService.get_user_notifications()` | Fetches notifications scoped strictly to the authenticated user. | `backend/api/v1/notifications.py` |
| `backend/services/notification_service.py` | `NotificationService.get_unread_count()` | Returns the number of unread, non-dismissed notifications for the user. | `backend/api/v1/notifications.py` |
| `backend/services/notification_service.py` | `NotificationService.mark_as_read()` | Marks a single notification as read if owned by the user. | `backend/api/v1/notifications.py` |
| `backend/services/notification_service.py` | `NotificationService.mark_all_as_read()` | Marks all unread notifications for the user as read. | `backend/api/v1/notifications.py` |
| `backend/services/notification_service.py` | `NotificationService.dismiss_notification()` | Marks a notification as dismissed (soft delete from active view). | `backend/api/v1/notifications.py` |
| `broker_app/importer.py` | `_clean_number()` | Parses numeric text that may include currency symbols, commas, or percent signs. | `backend/diagnosis/cas_parser.py` |
| `broker_app/importer.py` | `_clean_cell()` | Strips surrounding whitespace and leading formula-guard apostrophes from CSV cells. | not statically determined |
| `broker_app/importer.py` | `_normalize_weights_from_amounts_or_equal()` | Normalizes holding weights cleanly: Uses explicit weight_pct when supplied across rows. | not statically determined |
| `broker_app/importer.py` | `parse_csv_basket()` | Parses Lucid Standard CSV, Zerodha Kite Basket CSV, or Backtest CSV Template. | `broker_app/main.py` |
| `broker_app/importer.py` | `parse_json_basket()` | Parses Lucid Order Basket JSON or cross-host handoff JSON payload. | `broker_app/main.py` |
| `broker_app/importer.py` | `parse_text_basket()` | Parses pasted Lucid Order Slip text, CSV text, JSON text, or plain SYMBOL[:WEIGHT] lines. | `broker_app/main.py` |
| `broker_app/importer.py` | `resolve_imported_basket()` | Validates parsed broker basket rows against NSE/BSE securities and attaches weights. | `broker_app/main.py` |
| `broker_app/main.py` | `_no_cache_broker_ui()` | Prevents stale browser caching of HTML/JS/CSS on the external broker host. | not statically determined |
| `broker_app/main.py` | class `BrokerHoldingInput` | No description | not statically determined |
| `broker_app/main.py` | class `ParseImportRequest` | No description | not statically determined |
| `broker_app/main.py` | class `HandoffCreateRequest` | No description | not statically determined |
| `broker_app/main.py` | class `BrokerBacktestRequest` | No description | not statically determined |
| `broker_app/main.py` | `_store_handoff_payload()` | Store a timestamped broker handoff basket in memory, evicting expired or oldest entries, and return its UUID. | not statically determined |
| `broker_app/main.py` | `_store_broker_run()` | Cache a broker backtest run record in memory, evicting oldest runs once `MAX_STORED_RUNS` is reached. | not statically determined |
| `broker_app/main.py` | `_resolve_dates()` | Resolve a preset or custom date bounds into a validated backtest range, raising HTTP 422 on invalid input. | not statically determined |
| `broker_app/main.py` | `_execute_broker_backtest_sync()` | Executes full benchmark fetch, price fetch, and deterministic backtest simulation. | not statically determined |
| `broker_app/main.py` | `_build_export_adapters()` | Converts an in-memory broker backtest record into attribute objects for backtest_export. | not statically determined |
| `broker_app/main.py` | `serve_broker_ui()` | Serves the standalone External Broker Backtesting Web UI. | not statically determined |
| `broker_app/main.py` | `broker_health()` | Health check endpoint confirming independent host operation. | not statically determined |
| `broker_app/main.py` | `broker_metadata()` | Returns rolling 5-year date bounds, broker tariff presets, and rebalance/DP options. | not statically determined |
| `broker_app/main.py` | `broker_search_securities()` | Searches NSE/BSE listed securities so users can add or adjust stocks inside the broker UI. | not statically determined |
| `broker_app/main.py` | `broker_parse_import()` | Parses and validates Lucid CSV, Zerodha CSV, Order Slip text, or JSON baskets. | not statically determined |
| `broker_app/main.py` | `broker_import_file()` | Accepts uploaded .csv, .json, or .txt basket files exported by Lucid. | not statically determined |
| `broker_app/main.py` | `create_broker_handoff()` | Receives a cross-origin basket handoff from Lucid and returns a short-lived handoff ID. | not statically determined |
| `broker_app/main.py` | `get_broker_handoff()` | Retrieves an imported basket handoff payload by ID. | not statically determined |
| `broker_app/main.py` | `run_broker_backtest()` | Validates imported holdings and executes full Nifty TRI + cost-adjusted backtest. | not statically determined |
| `broker_app/main.py` | `export_broker_backtest()` | Exports an institutional PDF or CSV report for a broker-host backtest run. | not statically determined |
| `database/seed_reference_data.py` | `seed_development_user()` | Ensures a safe local development test user and profile exist. | not statically determined |
| `database/seed_reference_data.py` | `main()` | Seed risk questions, the local dev user, macro/news baselines, and the full NSE/BSE security master. | pytest / CLI / runtime |
| `portfolio_database_design_package/validate_schema.py` | `split_top()` | Split a SQL CREATE TABLE body on top-level commas, ignoring commas inside quotes or parentheses. | not statically determined |
| `portfolio_database_design_package/validate_schema.py` | `parse()` | Extract table columns, unique keys, and foreign keys from CREATE TABLE blocks for integrity checks. | `backend/services/news_risk_monitor.py`, `scripts/compile_all_pdfs.js` |
| `portfolio_database_design_package/validate_schema.py` | `balance()` | Scan SQL text for unbalanced parentheses, unclosed quotes, dollar-quoted bodies, or block comments. | not statically determined |
| `scripts/build_agent_architecture_doc.py` | `build_agent_architecture()` | Write `AGENT_ARCHITECTURE.md` documenting Lucid's LangGraph StateGraph, shared state fields, and 13 nodes. | not statically determined |
| `scripts/build_api_contract_suite.py` | `generate_api_contract_suite()` | Inspect the live FastAPI OpenAPI schema and write `API_CONTRACT.md` and `API_INVENTORY.md`. | not statically determined |
| `scripts/build_api_diagrams.py` | `main()` | Write Mermaid `.mmd` API workflow sources under `docs/diagrams/api/` and render SVG/PNG assets via mermaid-cli. | pytest / CLI / runtime |
| `scripts/build_index_and_traceability.py` | `build_index_and_matrix()` | Write `DESIGN_DOCUMENTATION_INDEX.md` and `DESIGN_TRACEABILITY_MATRIX.md` indexing Lucid's design suite. | not statically determined |
| `scripts/build_lld_document.py` | `build_lld()` | Generate `LOW_LEVEL_DESIGN.md` using live SQLAlchemy table metadata and FastAPI OpenAPI routes. | not statically determined |
| `scripts/build_methodology_doc.py` | `build_methodology()` | Write `METHODOLOGY.md` covering Lucid's 22-step lifecycle and functional Flows A through H. | not statically determined |
| `scripts/build_system_architecture_doc.py` | `build_system_architecture()` | Write `SYSTEM_ARCHITECTURE.md` documenting Lucid's 8-layer runtime architecture and Mermaid blueprint. | not statically determined |
| `scripts/create_lld_doc.py` | `generate_lld()` | Write `LOW_LEVEL_DESIGN.md` from live SQLAlchemy `Base.metadata` tables and FastAPI OpenAPI paths. | not statically determined |
| `scripts/demo_academic_workflow.py` | `format_header()` | Print a formatted phase banner for the academic demonstration script. | not statically determined |
| `scripts/demo_academic_workflow.py` | `run_academic_demonstration()` | Run an end-to-end console walkthrough of suitability capping, SLSQP optimization, and rebalancing. | not statically determined |
| `scripts/init_database.py` | `ensure_database_exists()` | Checks if the configured database exists; if not, creates it via maintenance db. | not statically determined |
| `scripts/init_database.py` | `ensure_extensions()` | Ensures pgcrypto, uuid-ossp, and btree_gist extensions are installed. | not statically determined |
| `scripts/init_database.py` | `run_migrations()` | Runs Alembic migrations to bring schema to head, followed by self-healing ORM validation. | `backend/alembic/env.py` |
| `scripts/init_database.py` | `seed_data_if_needed()` | Idempotently populates reference data, questionnaire, and exchange universe. | not statically determined |
| `scripts/init_database.py` | `main()` | Provision the PostgreSQL database, extensions, Alembic migrations, and seed data, then verify table counts. | pytest / CLI / runtime |
| `scripts/sync_fundamentals.py` | `main()` | Parse CLI flags and sync company fundamentals (and optional yfinance sector taxonomy) into PostgreSQL. | pytest / CLI / runtime |
| `scripts/sync_market_prices.py` | `main()` | Parse CLI flags, run one market-price sync cycle, print JSON telemetry, and exit 0 on success or skip. | pytest / CLI / runtime |
| `scripts/sync_pit_history.py` | `main()` | Parse CLI flags and sync Mode B index archives, regime series, style benchmarks, prices, and optional XBRL filings. | pytest / CLI / runtime |
| `scripts/test_gemini_live.py` | `run_gemini_smoke_test()` | Run a single live Gemini prompt check if a valid API key is configured, otherwise report fallback mode. | not statically determined |
| `scripts/validate_documentation.py` | `check_required_documents()` | Verify all required root, mirrored `docs/design/`, and exported PDF design documents exist and are non-empty. | not statically determined |
| `scripts/validate_documentation.py` | `check_diagram_assets()` | Verify architecture, methodology, data-flow, and API diagram `.mmd`, `.svg`, and `.png` files exist and are non-empty. | not statically determined |
| `scripts/validate_documentation.py` | `check_database_model_consistency()` | Assert that SQLAlchemy `Base.metadata.tables` matches the expected 71 domain application tables. | not statically determined |
| `scripts/validate_documentation.py` | `check_no_active_unused_infrastructure()` | Ensure retired infrastructure (Neo4j, Redis, Celery, FAISS) is absent from config, requirements, and `.env.example`. | not statically determined |
| `scripts/validate_documentation.py` | `check_auth_and_llm_decisions()` | Verify Argon2id password hashing behavior and canonical default Gemini model and thinking-level settings. | not statically determined |
| `scripts/validate_documentation.py` | `check_openapi_endpoint_coverage()` | Verify FastAPI compiles the expected 112 OpenAPI paths and exposes all core documented routes. | not statically determined |
| `scripts/validate_documentation.py` | `check_relative_markdown_links()` | Scan top-level and `docs/` markdown files for broken relative file links, logging warnings without failing. | not statically determined |
| `scripts/validate_documentation.py` | `check_launcher_and_lifecycle_scripts()` | Verify required shell, PowerShell, and DB init scripts exist and that `.sh` launchers are executable. | not statically determined |
| `scripts/validate_documentation.py` | `main()` | Execute all documentation, schema, security, OpenAPI, link, and script checks and exit non-zero on failure. | pytest / CLI / runtime |
| `scripts/validate_env.py` | `check_python_version()` | Check that the active Python interpreter is version 3.12 or newer. | not statically determined |
| `scripts/validate_env.py` | `check_python_dependencies()` | Verify all core backend Python packages can be imported. | not statically determined |
| `scripts/validate_env.py` | `check_environment_file()` | Check for a `.env` file and confirm `backend.config.settings` loads without errors. | not statically determined |
| `scripts/validate_env.py` | `check_postgresql_connectivity()` | Connect to PostgreSQL and report the count of public base tables (warning if fewer than 72). | not statically determined |
| `scripts/validate_env.py` | `check_security_master()` | Confirm PostgreSQL has populated `Security` and `RiskQuestion` reference rows. | not statically determined |
| `scripts/validate_env.py` | `main()` | Run all five developer environment checks and exit 0 only if every check passes. | pytest / CLI / runtime |
| `scripts/verify_e2e.py` | `check_mark()` | Format a boolean check result as `'[PASS]'` or `'[FAIL]'`. | not statically determined |
| `scripts/verify_e2e.py` | `run_verification()` | Run end-to-end checks across runtime, DB, migrations, universe, OpenAPI, SLSQP, and Gemini config. | not statically determined |
| `scripts/verify_setup.py` | `main()` | Run quick assertions against security master counts, FastAPI OpenAPI routes, and SLSQP optimization. | pytest / CLI / runtime |

## 2. Frontend & JavaScript Symbols

| File | Function / Component | Responsibility | Called by |
|---|---|---|---|
| `broker_app/static/app.js` | `$()` | Shorthand wrapper around document.getElementById. | not statically determined |
| `broker_app/static/app.js` | `escapeHtml()` | Escapes HTML special characters to safely render dynamic strings inside innerHTML templates. | not statically determined |
| `broker_app/static/app.js` | `fmtInr()` | Formats a numeric value as a rounded Indian Rupee string (or em-dash if missing). | `frontend/src/components/BacktestResultsDashboard.tsx` |
| `broker_app/static/app.js` | `fmtInrExact()` | Formats a numeric value as an Indian Rupee string with two decimal places. | `frontend/src/components/BacktestCharts.tsx` |
| `broker_app/static/app.js` | `fmtPct()` | Formats a percentage with explicit +/- sign and two decimal places. | `frontend/src/components/BacktestResultsDashboard.tsx` |
| `broker_app/static/app.js` | `fmtNum()` | Formats a numeric ratio or metric to two decimal places (or em-dash if missing). | not statically determined |
| `broker_app/static/app.js` | `showError()` | Displays an error message in the global alert banner, or hides it when empty. | not statically determined |
| `broker_app/static/app.js` | `decodeBase64UrlUtf8()` | Decodes a URL-safe Base64 string into UTF-8 text for cross-host basket import payloads. | not statically determined |
| `broker_app/static/app.js` | `setImportTab()` | Switches the active import tab button and shows only the matching upload, paste, or manual panel. | not statically determined |
| `broker_app/static/app.js` | `formatImportFormatLabel()` | Maps backend import format codes to human-readable basket source labels. | not statically determined |
| `broker_app/static/app.js` | `renderImportSummary()` | Updates the imported basket summary box, stats grid, and target-vs-order weight basis toggle. | not statically determined |
| `broker_app/static/app.js` | `applyWeightBasis()` | Switches staged holdings between target equity weights and actual executed order percentages (+cash). | not statically determined |
| `broker_app/static/app.js` | `updateEmptyCardState()` | Updates the empty-state card to reflect either a staged imported basket or blank initial workspace. | not statically determined |
| `broker_app/static/app.js` | `resetBacktestWorkspace()` | Clears active results, errors, and URL handoff fragments, returning the workspace to its ready state. | not statically determined |
| `broker_app/static/app.js` | `applyImportedBasket()` | Loads parsed basket holdings and metadata into client state, surfaces row errors, and refreshes the UI. | not statically determined |
| `broker_app/static/app.js` | `renderHoldingsTable()` | Renders the editable staged holdings table with weight inputs and per-row remove buttons. | not statically determined |
| `broker_app/static/app.js` | `equalizeWeights()` | Distributes the investable weight (100% minus cash reserve) equally across staged holdings. | not statically determined |
| `broker_app/static/app.js` | `normalizeWeights()` | Proportionally rescales staged holding weights to sum to 100% minus the cash reserve percentage. | not statically determined |
| `broker_app/static/app.js` | `importFile()` | Uploads a CSV or JSON basket file to the broker import API and applies the validated holdings. | not statically determined |
| `broker_app/static/app.js` | `importText()` | Submits pasted or serialized basket text to the broker parser API and stages the imported holdings. | not statically determined |
| `broker_app/static/app.js` | `runBacktest()` | Sends staged holdings and simulation settings to the broker backtest API and renders results. | not statically determined |
| `broker_app/static/app.js` | `renderSvgLineChart()` | Renders an interactive SVG line chart for portfolio equity curves or drawdowns vs Nifty 50/500 TRI. | not statically determined |
| `broker_app/static/app.js` | `renderResults()` | Populates KPI cards, benchmark comparison, charts, risk ratios, costs, sector/annual breakdowns, and disclosures. | not statically determined |
| `broker_app/static/app.js` | `renderRebalancingTable()` | Renders periodic rebalancing summary metrics and per-event buy, sell, and hold activity rows. | not statically determined |
| `broker_app/static/app.js` | `renderTradesTable()` | Renders the trade execution ledger filtered by the currently selected ALL/BUY/SELL filter. | not statically determined |
| `broker_app/static/app.js` | `initMetadata()` | Fetches available backtest date bounds and broker fee profiles from the backend to populate controls. | not statically determined |
| `broker_app/static/app.js` | `checkIncomingLucidImport()` | Checks URL fragment or query parameters for a Lucid cross-host basket handoff and optionally auto-runs it. | not statically determined |
| `broker_app/static/app.js` | `wireEvents()` | Binds DOM event listeners for tabs, drag-and-drop import, ticker search, weight tools, filters, and buttons. | not statically determined |
| `frontend/src/app/layout.tsx` | `RootLayout()` | Wraps every page with configured font variables, metadata lang attribute, and base canvas classes. | not statically determined |
| `frontend/src/app/page.tsx` | `Home()` | Coordinates top-level app navigation, authentication state, and data flows across all dashboard tabs. | not statically determined |
| `frontend/src/app/page.tsx` | `handleOpenStockWhy()` | Opens the stock-level "Ask AI Why?" modal for the selected symbol and optional company name. | not statically determined |
| `frontend/src/app/page.tsx` | `handleBenchmarkRiskChange()` | Refreshes empirical benchmark comparison metrics when the investor switches risk category. | not statically determined |
| `frontend/src/app/page.tsx` | `openAuthView()` | Transitions the app shell to the authentication screen in either registration or login mode. | not statically determined |
| `frontend/src/app/page.tsx` | `handleDemoLogin()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handleLogout()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handlePortfolioDeleted()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handleSelectPortfolioOrVersion()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handlePortfolioUpdated()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handleGeneratePortfolio()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handleRunScenario()` | No description | not statically determined |
| `frontend/src/app/page.tsx` | `handleResetDiagnosis()` | Clears the current Demat diagnosis output and restores the default sample holdings text. | not statically determined |
| `frontend/src/app/page.tsx` | `handleAskAboutStock()` | Routes a stock symbol or natural-language question to the AI Copilot tab and scrolls to it. | not statically determined |
| `frontend/src/app/page.tsx` | `handleViewReasoningInExplainability()` | Switches to the Explainability tab, optionally pre-filtering to a chosen stock symbol. | not statically determined |
| `frontend/src/components/AllocationVisualizer.tsx` | `AllocationVisualizer()` | Renders an interactive donut chart and sorted sector distribution bar for the supplied holdings. | not statically determined |
| `frontend/src/components/AuthView.tsx` | `AuthView()` | Renders Lucid's sign-in and account creation screen with an optional one-click demo investor flow. | not statically determined |
| `frontend/src/components/AuthView.tsx` | `handleSubmit()` | Validates form fields and submits either investor registration or credential login requests. | not statically determined |
| `frontend/src/components/AuthView.tsx` | `handleDemoLogin()` | Signs into the shared demo investor account and triggers the parent authentication callback. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `fmtInrExact()` | Formats a numeric value as an Indian Rupee string with two decimal places. | `broker_app/static/app.js` |
| `frontend/src/components/BacktestCharts.tsx` | `fmtSignedInrExact()` | Formats a signed Indian Rupee delta with an explicit leading +/- sign and two decimal places. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `findFirstPositive()` | Returns the first finite positive numeric value extracted from a series of equity curve points. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `filterPointsByWindow()` | Slices equity curve points to the trailing zoom window (3Y, 1Y, 6M, 3M) relative to the final date. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `rebaseWindowPoints()` | Rebases sub-window portfolio and benchmark series to start from initialCapital for visual comparison. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `BacktestGrowthChart()` | Renders an interactive multi-series equity growth chart comparing Lucid against Nifty and style benchmarks. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `pctFromBase()` | Computes percentage return of a series value relative to initialCapital. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `handleMouseMove()` | Maps cursor X position inside the chart SVG to the nearest equity curve point index for hover readout. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `BacktestDrawdownChart()` | Renders an interactive drawdown SVG chart showing peak-to-trough declines vs Nifty 50/500 TRI. | not statically determined |
| `frontend/src/components/BacktestCharts.tsx` | `StockContributionBarChart()` | Renders horizontal PnL contribution bars scaled against the largest absolute stock contributor. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `BacktestConfigWizard()` | Collects holdings, dates, rebalancing, cost, and benchmark settings to validate and launch a backtest run. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleSelectPortfolio()` | Switches the selected Lucid portfolio and loads its latest version's holdings into the wizard. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleSelectVersion()` | Loads holdings from the chosen historical version of the currently selected portfolio. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleSearchStock()` | Queries NSE/BSE security master matches for the current manual stock search term. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleAddManualStock()` | Validates a selected stock candidate via the backend and appends it to the basket if eligible. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleCsvUpload()` | Uploads a holdings CSV file for server validation and adopts any valid rows into the staged basket. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleRunPreflight()` | Runs backend coverage and TRI benchmark preflight checks for the current basket and date range. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handlePitUniverseChange()` | Updates the Mode B point-in-time universe selection and refreshes eligible metadata bounds. | not statically determined |
| `frontend/src/components/BacktestConfigWizard.tsx` | `handleExecuteBacktest()` | Validates form inputs, submits the backtest run payload to the API, and polls until completion. | not statically determined |
| `frontend/src/components/BacktestResultsDashboard.tsx` | `slugMetricName()` | Converts a metric display label into a lowercase hyphenated slug for DOM ids and test selectors. | not statically determined |
| `frontend/src/components/BacktestResultsDashboard.tsx` | `fmtInr()` | Formats a nullable numeric amount as rounded Indian Rupees (or em-dash when unavailable). | `broker_app/static/app.js` |
| `frontend/src/components/BacktestResultsDashboard.tsx` | `fmtPct()` | Formats a nullable percentage with explicit +/- sign and two decimals (or "Unavailable"). | `broker_app/static/app.js` |
| `frontend/src/components/BacktestResultsDashboard.tsx` | `BacktestResultsDashboard()` | Renders full empirical backtest outputs, benchmark comparisons, interactive charts, and export actions. | not statically determined |
| `frontend/src/components/BacktestingWorkspace.tsx` | `BacktestingWorkspace()` | Manages navigation between saved backtest runs, configuration wizard, results dashboard, and baselines. | not statically determined |
| `frontend/src/components/BacktestingWorkspace.tsx` | `handleOpenResults()` | Fetches results, equity curve, trades, and contributions for a run in parallel and opens results view. | not statically determined |
| `frontend/src/components/BacktestingWorkspace.tsx` | `handleDuplicateFromId()` | Fetches an existing run's configuration and pre-populates the wizard to duplicate or change rebalance frequency. | not statically determined |
| `frontend/src/components/BacktestingWorkspace.tsx` | `handleDeleteBacktest()` | Deletes a saved backtest run, clears it if currently open, and refreshes the run history list. | not statically determined |
| `frontend/src/components/BenchmarksView.tsx` | `BenchmarksView()` | Displays quantitative benchmark metrics, SVG equity curves, and risk-category switcher controls. | not statically determined |
| `frontend/src/components/BenchmarksView.tsx` | `buildPolyline()` | Converts a series of curve points into an SVG polyline coordinate string scaled to plot bounds. | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `FormattedAssistantMessage()` | Parses markdown-like text (bold, tables, subheaders, lists, ratios) into rich accessible UI elements. | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `renderFormattedInline()` | Formats inline bold (**text**) and code (`ticker`). | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `ConversationalAssistant()` | Renders the multi-turn conversational AI copilot with portfolio context and quick-prompt suggestions. | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `handleScroll()` | No description | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `handleCopyText()` | Copies an assistant message text to the system clipboard and briefly marks it as copied. | not statically determined |
| `frontend/src/components/ConversationalAssistant.tsx` | `handleResetChat()` | Generates a fresh session ID, clears the input box, and resets the chat back to its welcome prompt. | not statically determined |
| `frontend/src/components/DeletePortfolioModal.tsx` | `toDeleteItem()` | Normalizes PortfolioSummary, PortfolioVersion, or DeletePortfolioItem inputs into a uniform display record. | not statically determined |
| `frontend/src/components/DeletePortfolioModal.tsx` | `DeletePortfolioModal()` | Renders an irreversible deletion confirmation dialog supporting single, batch, and delete-all modes. | not statically determined |
| `frontend/src/components/DeletePortfolioModal.tsx` | `handleDelete()` | Invokes the matching single, batch, or delete-all API endpoint and notifies parent on completion. | not statically determined |
| `frontend/src/components/DiagnosisCopilotModal.tsx` | `DiagnosisCopilotModal()` | Displays structured Demat portfolio diagnosis findings alongside a context-aware rebalancing chat tab. | not statically determined |
| `frontend/src/components/DiagnosisCopilotModal.tsx` | `handleSendMessage()` | Appends a user prompt, calls the diagnosis chat endpoint with prior history, and updates follow-ups. | not statically determined |
| `frontend/src/components/DiagnosisCopilotModal.tsx` | `formatCurrency()` | Formats a numeric value as a rounded Indian Rupee currency string. | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `DiagnosisView()` | Renders the multi-mode external holdings importer and diagnostic rebalancing summary interface. | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleDownloadTemplate()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleCsvFile()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleAddManualRow()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleRemoveManualRow()` | Removes a row from the manual holdings entry table while keeping at least one row. | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleUpdateManualRow()` | Updates a single field value on the matching row of the manual holdings table. | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `syncManualRowsFromStaged()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleEditStagedHoldings()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleStageManualRows()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleStageText()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleLoadPreset()` | No description | not statically determined |
| `frontend/src/components/DiagnosisView.tsx` | `handleCommitDiagnosis()` | No description | not statically determined |
| `frontend/src/components/ExplainabilityView.tsx` | `ExplainabilityView()` | Renders expandable stock investment theses, deterministic safety checks, and rebalancing explanations. | not statically determined |
| `frontend/src/components/ExplainabilityView.tsx` | `toggleAgentNotes()` | Toggles visibility of the detailed multi-agent notes drawer for a given stock symbol. | not statically determined |
| `frontend/src/components/ExplainabilityView.tsx` | `toggleMetric()` | Toggles an individual fundamental metric's expanded explanation row by key. | not statically determined |
| `frontend/src/components/Footer.tsx` | `Footer()` | Renders the global footer with statutory market-risk notices and regulatory link bar. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `HoldingsView()` | Renders the active portfolio overview, interactive holdings table, monitoring widgets, and action modals. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleAdoptAlternative()` | Persists a chosen alternative strategy variant as a new portfolio version and resets cached alternatives. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleTriggerLiveRiskScan()` | Triggers an on-demand live corporate news risk scan for the active portfolio's stock symbols. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleCheckDriftAndRebalance()` | Evaluates portfolio drift, opens the rebalance preview modal, and refreshes monitoring telemetry. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `toggleExpand()` | Expands or collapses the inline detail drawer for the clicked holding symbol. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleDownloadCSV()` | Exports portfolio trade orders as a standard or Zerodha-formatted CSV file download. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleCopyOrderSlip()` | Formats the active portfolio's whole-share buy orders as plain text and copies them to the clipboard. | not statically determined |
| `frontend/src/components/HoldingsView.tsx` | `handleVersionChange()` | Fetches the full payload for a selected historical portfolio version and activates it in view. | not statically determined |
| `frontend/src/components/LandingPage.tsx` | `LandingPage()` | Renders the hero overview, realistic sample holding card, benefit pillars, and onboarding CTAs. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `FieldStatusBadge()` | Renders a color-coded status pill summarizing how an extracted investor profile field was resolved. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `makeRequestId()` | Generates a unique client request identifier using crypto.randomUUID with a timestamp fallback. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `NLPOnboardingSection()` | Provides free-text investor requirement analysis, confirmation controls, and guided wizard handoff. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `invalidateForTextEdit()` | Aborts in-flight extraction requests, advances input revision, and marks prior results stale if edited. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleInputChange()` | Updates the free-text requirement input and invalidates any superseded extraction state. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleQuickPromptClick()` | Populates the prompt box with a sample investor scenario and clears prior extraction results. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleResetAnalysis()` | Aborts pending analysis and resets input text, follow-ups, notices, and extracted draft state. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleAnalyzeReplacement()` | Validates free-text input length, aborts prior calls, and triggers a fresh replacement NLP extraction. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleSaveIncompleteDraft()` | Saves an incomplete extracted profile draft server-side without fabricating missing fields. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleConfirmProfileOnly()` | Confirms the current extracted profile draft and saves it to the user's versioned account profile. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleConfirmAndGenerate()` | Confirms an eligible profile draft (if persisted) and proceeds directly to portfolio generation. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `openManualEditor()` | Pre-populates manual correction inputs from the extracted profile and toggles the editor drawer. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `handleSaveManualEdits()` | Collects changed manual correction fields and submits them as explicit overrides to the draft. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `isFieldEdited()` | Returns true if the given profile field key was explicitly edited by the investor. | not statically determined |
| `frontend/src/components/NLPOnboardingSection.tsx` | `formatCapitalDisplay()` | Formats extracted capital status, range, lump-sum, or SIP amount into readable INR text. | not statically determined |
| `frontend/src/components/Navbar.tsx` | `Navbar()` | Renders primary branding, tab navigation, live freshness indicator, notifications, and profile controls. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `NotificationsPanel()` | Renders the notification bell trigger and polling alert popover with read/dismiss controls. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `handleMarkRead()` | Marks a single notification read on the server and decrements the local unread counter. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `handleMarkAllRead()` | Marks every notification read via the API and zeroes the local unread badge. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `handleDismiss()` | Dismisses a notification via DELETE and updates the local list and unread counter. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `handleNotificationClick()` | Marks the clicked notification read and routes the user to its corresponding dashboard tab. | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `formatTimeAgo()` | Formats an ISO timestamp as a compact relative duration (e.g., "Just now", "12m ago", "3d ago"). | not statically determined |
| `frontend/src/components/NotificationsPanel.tsx` | `getNotifIcon()` | Selects an appropriate status icon based on notification type (drift, risk, agent, or info). | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `OnboardingWizard()` | Walks investors through goals, capital, horizon, risk profiling, and sector exclusions before portfolio creation. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `handleApplyNLPToWizard()` | Copies validated fields from an NLP extraction response into the guided wizard's form state. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `handleNext()` | No description | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `handleBack()` | Navigates to the previous wizard step and smoothly scrolls back to the top of the viewport. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `computeFiduciaryRiskCategory()` | No description | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `handleSelectAnswer()` | Records a questionnaire option choice, syncs knowledge level if applicable, and recalculates risk tier. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `toggleSectorExclusion()` | Toggles a sector in the exclusion list and removes it from preferred sectors if newly excluded. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `togglePreferredSector()` | Toggles a sector in the preferred list and removes it from excluded sectors if newly preferred. | not statically determined |
| `frontend/src/components/OnboardingWizard.tsx` | `handleFinalSubmit()` | Verifies authentication, persists profile/goal/risk updates best-effort, and launches portfolio generation. | not statically determined |
| `frontend/src/components/PortfolioGenerator.tsx` | `PortfolioGenerator()` | Renders portfolio creation parameter inputs, capital presets, sector toggles, and generation progress. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `ProfileAuthModal()` | Displays investor profile, security settings, portfolio management, export, and account deletion tabs. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleToggleSelectPortfolio()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleToggleSelectAll()` | Selects all portfolios for bulk deletion, or clears selection when all are already selected. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleRequestDeleteSingle()` | Opens the deletion confirmation modal scoped to a single portfolio summary row. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleRequestDeleteSelected()` | Opens the deletion confirmation modal for all currently checked portfolio IDs. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleRequestDeleteAll()` | Opens the deletion confirmation modal in delete-all mode targeting every user portfolio. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handlePortfoliosDeleted()` | Clears selection state, shows a success notice, refreshes portfolio listings, and notifies parent. | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleSaveProfile()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleSavePreferences()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleRequestVerification()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleVerifyCode()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleChangePassword()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleSignOut()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handleExportData()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `handlePermanentAccountDeletion()` | No description | not statically determined |
| `frontend/src/components/ProfileAuthModal.tsx` | `formatHorizonLabel()` | No description | not statically determined |
| `frontend/src/components/RebalancePreviewModal.tsx` | `RebalancePreviewModal()` | Renders the rebalancing trade preview, post-trade allocation view, copy slip, and apply controls. | not statically determined |
| `frontend/src/components/RebalancePreviewModal.tsx` | `handleCopy()` | Formats the proposed rebalancing trades and turnover summary and copies them to the clipboard. | not statically determined |
| `frontend/src/components/RebalancePreviewModal.tsx` | `handleApply()` | Applies the rebalancing proposal via API, switches to preview tab, and notifies parent of the new version. | not statically determined |
| `frontend/src/components/RiskQuestionnaireView.tsx` | `RiskQuestionnaireView()` | Renders the investor suitability questionnaire with completion progress and submit control. | not statically determined |
| `frontend/src/components/Skeletons.tsx` | `MetricCardSkeleton()` | Renders an animated placeholder skeleton matching a KPI metric summary card. | not statically determined |
| `frontend/src/components/Skeletons.tsx` | `HoldingsTableSkeleton()` | Renders an animated placeholder skeleton matching a five-row portfolio holdings table. | not statically determined |
| `frontend/src/components/Skeletons.tsx` | `ExplainabilitySkeleton()` | Renders an animated placeholder skeleton matching the explainability dashboard layout. | not statically determined |
| `frontend/src/components/StockWhyModal.tsx` | `StockWhyModal()` | Fetches and displays the 10-section stock thesis modal with expandable fundamentals and Q&A chat. | not statically determined |
| `frontend/src/components/StockWhyModal.tsx` | `toggleParam()` | Toggles the Level 2 deep-dive card expansion state for a named fundamental parameter. | not statically determined |
| `frontend/src/components/StockWhyModal.tsx` | `handleSendChat()` | Sends a stock-scoped question to the backend chat endpoint and appends the assistant's reply. | not statically determined |
| `frontend/src/components/StressScenariosView.tsx` | `StressScenariosView()` | Renders macro stress-test triggers, historical crisis replay results, and the conversational AI copilot. | not statically determined |
| `frontend/src/components/VersionComparisonModal.tsx` | `VersionComparisonModal()` | Compares any two portfolio versions across holdings, weights, capital, and projected metrics. | not statically determined |
| `frontend/src/components/VersionComparisonModal.tsx` | `handleSwapSides()` | No description | not statically determined |
| `frontend/src/components/WelcomeWalkthrough.tsx` | `WelcomeWalkthrough()` | Renders an introductory guide card with dismissal and onboarding launch controls. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconShield()` | Renders a shield-with-check icon indicating security, compliance, or fiduciary safety checks. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconChartBar()` | Renders a vertical bar chart icon representing portfolio analytics and quantitative metrics. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconLightbulb()` | Renders a lightbulb icon indicating explanations, rationale, and investment insights. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconRefresh()` | Renders a circular refresh arrow icon for rebalancing, syncing, or reloading state. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconBolt()` | Renders a lightning bolt icon highlighting stress tests, triggers, or quick AI actions. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconTrendingUp()` | Renders an upward-trending line icon representing positive returns, growth, or backtesting. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconTrendingDown()` | Renders a downward-trending line icon representing negative returns or portfolio drawdowns. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconTarget()` | Renders a concentric bullseye target icon representing financial goals and risk profiling. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconSliders()` | Renders horizontal/vertical sliders icon for configuration parameters and constraint controls. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconLock()` | Renders a padlock icon indicating authentication, security, or protected account settings. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconCheck()` | Renders a checkmark icon confirming completed steps, valid checks, or copied states. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconAlertTriangle()` | Renders a warning triangle icon flagging risk alerts, drift notices, or validation caveats. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconInfo()` | Renders a circled information icon marking neutral guidance or explanatory tooltips. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconArrowUpRight()` | Renders a diagonal up-right arrow icon indicating external links or positive deltas. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconArrowDownRight()` | Renders a diagonal down-right arrow icon indicating downward shifts or negative deltas. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconUser()` | Renders a user silhouette icon representing investor profile and account actions. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconX()` | Renders a close cross icon for dismissing modals, drawers, alerts, and tags. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconMenu()` | Renders a three-line hamburger menu icon for mobile navigation drawers. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconLayers()` | Renders stacked layers icon representing portfolio versions, allocations, or asset groups. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconSparkles()` | Renders a sparkles icon denoting AI-assisted analysis, copilot chat, or NLP profiling. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconChevronDown()` | Renders a downward chevron icon for collapsed dropdowns and expandable detail rows. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconChevronUp()` | Renders an upward chevron icon for expanded dropdowns and collapsible detail sections. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconCompare()` | Renders opposing horizontal arrows representing side-by-side portfolio version comparison. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconArrowRight()` | Renders a right-pointing arrow icon indicating forward navigation or action continuation. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconHelpCircle()` | Renders a circled question mark icon for inline metric help and contextual documentation. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconDownload()` | Renders a downward tray arrow icon for CSV, JSON, and PDF file downloads. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconClipboard()` | Renders a clipboard icon representing copy-to-clipboard actions for order slips and replies. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconMail()` | Renders an envelope icon representing email addresses and email verification flows. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconPhone()` | Renders a telephone icon representing mobile numbers and SMS verification flows. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconEdit()` | Renders a pencil-in-box icon for editing profile fields or extracted draft parameters. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconGlobe()` | Renders a globe icon representing macro-economic context and market-wide indicators. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconNewspaper()` | Renders a newspaper icon representing corporate news feeds and sentiment scanning. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconFileText()` | Renders a text document icon representing reports, disclosures, or uploaded statements. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconBriefcase()` | Renders a briefcase icon representing investor holdings, goals, or professional profiles. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconAcademicCap()` | Renders an academic cap icon indicating beginner learning resources and educational notes. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconSun()` | Renders a sun icon symbolizing calm market regimes or long-term wealth clarity. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconScale()` | Renders a balance scale icon representing risk-return trade-offs and fiduciary weighting. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconRocket()` | Renders a rocket icon symbolizing growth-oriented goals or launching portfolio creation. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconSearch()` | Renders a magnifying glass icon for NSE/BSE security search inputs. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconBuilding()` | Renders a building icon representing corporate issuers, sectors, or brokerage institutions. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconExternalLink()` | Renders a box-with-arrow icon indicating actions that open a separate external origin tab. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconTrash()` | Renders a trash can icon for destructive delete portfolio, backtest, or account controls. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconDownloadCloud()` | Renders a cloud-download icon for DPDP personal data archive exports. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconAlertCircle()` | Renders an alert glyph icon warning of errors, irreversible actions, or critical states. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconSend()` | Renders a paper-plane send icon for submitting copilot chat messages. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconBell()` | Renders a notification bell icon toggling the drift, regime, and risk alerts dropdown. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconPlus()` | Renders a plus sign icon for adding holdings or creating a new backtest/portfolio. | not statically determined |
| `frontend/src/components/icons.tsx` | `IconUpload()` | Renders an upward tray arrow icon for CSV and CAS PDF file uploads. | not statically determined |
| `frontend/src/lib/api.ts` | `getApiBase()` | API client library for the Intelligent Portfolio Creation Backend. | not statically determined |
| `frontend/src/lib/api.ts` | `setAuthToken()` | Stores or clears the active JWT token in memory and localStorage while removing any legacy key. | not statically determined |
| `frontend/src/lib/api.ts` | `getAuthToken()` | Reads the cached JWT token from memory or localStorage (migrating the legacy key if present). | `frontend/src/app/page.tsx`, `frontend/src/components/NLPOnboardingSection.tsx`, `frontend/src/components/OnboardingWizard.tsx` |
| `frontend/src/lib/api.ts` | `getHeaders()` | Builds request headers with optional JSON content type and Bearer JWT authorization. | not statically determined |
| `frontend/src/lib/api.ts` | `loginDemoUser()` | Authenticates the demo investor (deduplicating in-flight requests) and caches the resulting JWT. | `frontend/src/app/page.tsx`, `frontend/src/components/AuthView.tsx` |
| `frontend/src/lib/api.ts` | `run()` | Executes the demo login POST against /auth/login with fallback retry to /auth/token. | pytest / CLI / runtime |
| `frontend/src/lib/api.ts` | `registerUser()` | Registers a new investor account with email, optional password, and mobile number, storing its JWT. | `frontend/src/components/AuthView.tsx` |
| `frontend/src/lib/api.ts` | `loginWithCredentials()` | Logs in with email/password credentials via /auth/login (retrying /auth/token) and persists the JWT. | `frontend/src/components/AuthView.tsx` |
| `frontend/src/lib/api.ts` | `fetchCurrentUser()` | Fetches the currently authenticated user's account record from /auth/me, or null if unauthorized. | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `verifyAuthSession()` | Validates the stored JWT against /auth/me and clears it when rejected with 401, 403, or 404. | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `changePassword()` | Submits a password change request for the authenticated investor account. | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `extractProfileFromText()` | Sends free-text investor input (or structured update payload) to the NLP profile extraction endpoint. | `frontend/src/components/NLPOnboardingSection.tsx` |
| `frontend/src/lib/api.ts` | `saveProfileDraft()` | Persists an incomplete NLP-extracted profile draft server-side with optional user notes. | `frontend/src/components/NLPOnboardingSection.tsx` |
| `frontend/src/lib/api.ts` | `confirmProfileDraft()` | Confirms an NLP profile draft at the given input revision, optionally saving goal and risk assessment. | `frontend/src/components/NLPOnboardingSection.tsx` |
| `frontend/src/lib/api.ts` | `fetchProfile()` | No description | `frontend/src/app/page.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `updateProfile()` | Patches the authenticated investor's profile preferences and personal metadata. | `frontend/src/components/AuthView.tsx`, `frontend/src/components/OnboardingWizard.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchRiskQuestions()` | Retrieves the list of active suitability risk-profiling questions and weighted options. | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `submitRiskAssessment()` | Submits selected risk-question answers and returns the computed SEBI-aligned risk assessment. | `frontend/src/components/OnboardingWizard.tsx` |
| `frontend/src/lib/api.ts` | `fetchLatestAssessment()` | Loads the investor's most recent risk assessment, returning null on HTTP 404. | `frontend/src/app/page.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchGoals()` | Fetches all financial goals saved under the authenticated investor account. | `frontend/src/app/page.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `createGoal()` | Creates a new financial goal with name, goal type, and target corpus amount. | `frontend/src/components/OnboardingWizard.tsx` |
| `frontend/src/lib/api.ts` | `generatePortfolio()` | No description | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolios()` | Retrieves summaries and version histories of all portfolios owned by the investor. | `frontend/src/app/page.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchExplanations()` | Fetches structured explanation entries for a specific generated portfolio version. | not statically determined |
| `frontend/src/lib/api.ts` | `fetchPortfolioVersions()` | Lists all versions for a given portfolio ID, returning an empty array on failure. | `frontend/src/components/VersionComparisonModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolioVersion()` | Loads the full holdings and metadata payload for a specific portfolio version ID. | `frontend/src/components/HoldingsView.tsx`, `frontend/src/components/VersionComparisonModal.tsx` |
| `frontend/src/lib/api.ts` | `comparePortfolioVersions()` | Compares two portfolio versions side by side (within one portfolio or across portfolios). | `frontend/src/components/VersionComparisonModal.tsx` |
| `frontend/src/lib/api.ts` | `runScenarioStressTest()` | Executes a macro shock or sector drawdown stress test against the specified portfolio. | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `downloadCsvTemplate()` | No description | `frontend/src/components/DiagnosisView.tsx` |
| `frontend/src/lib/api.ts` | `uploadHoldingsCsv()` | Uploads an external broker holdings CSV file for server-side parsing and preview validation. | `frontend/src/components/DiagnosisView.tsx` |
| `frontend/src/lib/api.ts` | `uploadCasPdf()` | Uploads an optionally password-protected CAS PDF statement for holdings extraction and preview. | `frontend/src/components/DiagnosisView.tsx` |
| `frontend/src/lib/api.ts` | `parseHoldingsText()` | Parses pasted holdings text (ticker/quantity lines) into a validated import preview. | `frontend/src/components/DiagnosisView.tsx` |
| `frontend/src/lib/api.ts` | `createExistingPortfolio()` | Saves an external Demat portfolio snapshot so it can be diagnosed against target allocations. | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `listExistingPortfolios()` | Lists all saved external Demat portfolios belonging to the authenticated investor. | not statically determined |
| `frontend/src/lib/api.ts` | `analyzeExistingPortfolio()` | Runs diagnostic scoring and rebalancing gap analysis on a saved external Demat portfolio. | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `fetchBenchmarkEvaluation()` | No description | `frontend/src/app/page.tsx` |
| `frontend/src/lib/api.ts` | `chatWithPortfolioAssistant()` | Sends a question and optional chat history to the portfolio-scoped AI Fiduciary Copilot endpoint. | `frontend/src/components/ConversationalAssistant.tsx` |
| `frontend/src/lib/api.ts` | `chatWithGeneralAssistant()` | Sends a general or contextual investment question to the top-level /chat assistant endpoint. | `frontend/src/components/ConversationalAssistant.tsx` |
| `frontend/src/lib/api.ts` | `fetchStockWhyExplanation()` | Retrieves the 10-section equity research rationale for a single holding in a portfolio version. | `frontend/src/components/StockWhyModal.tsx` |
| `frontend/src/lib/api.ts` | `sendStockWhyChat()` | Posts a follow-up question scoped to one stock within a specific portfolio version. | `frontend/src/components/StockWhyModal.tsx` |
| `frontend/src/lib/api.ts` | `requestVerification()` | No description | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `verifyCode()` | Submits an email or mobile OTP verification code to verify the investor's contact method. | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `forgotPassword()` | Requests password-reset instructions for the specified investor email address. | not statically determined |
| `frontend/src/lib/api.ts` | `resetPassword()` | Resets the investor's password using the emailed verification code and new password. | not statically determined |
| `frontend/src/lib/api.ts` | `logoutUser()` | Calls the server logout endpoint best-effort and clears the local JWT token state. | `frontend/src/app/page.tsx`, `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `getProfileVersions()` | Fetches historical investor profile revision snapshots, returning an empty list on error. | not statically determined |
| `frontend/src/lib/api.ts` | `getMarketRegime()` | Fetches the active India VIX market volatility regime (optionally evaluated at a custom VIX level). | not statically determined |
| `frontend/src/lib/api.ts` | `getMacroIndicators()` | Retrieves latest domestic and global macroeconomic indicators from the market-data API. | not statically determined |
| `frontend/src/lib/api.ts` | `getMarketNews()` | Fetches market news items globally or filtered to an optional stock symbol. | not statically determined |
| `frontend/src/lib/api.ts` | `exportPortfolioOrders()` | Exports execution orders for a portfolio version as JSON, standard CSV, or Zerodha basket CSV. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `deletePortfolio()` | Permanently deletes an individual investor portfolio and all dependent records. | `frontend/src/components/DeletePortfolioModal.tsx` |
| `frontend/src/lib/api.ts` | `deletePortfoliosBatch()` | Permanently deletes multiple selected portfolios in a single batch operation. | `frontend/src/components/DeletePortfolioModal.tsx` |
| `frontend/src/lib/api.ts` | `deleteAllPortfolios()` | Permanently deletes ALL portfolios belonging to the authenticated user. | `frontend/src/components/DeletePortfolioModal.tsx` |
| `frontend/src/lib/api.ts` | `deleteImportedPortfolio()` | Permanently deletes an imported / diagnosed portfolio and its diagnoses. | not statically determined |
| `frontend/src/lib/api.ts` | `exportUserData()` | Exports all user data, profiles, preferences, financial goals, risk assessments, * and portfolio versions as structured JSON (GDPR & SEBI da... | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `deleteAccount()` | Permanently deletes the investor account, active tokens, and all associated personal data. | `frontend/src/components/ProfileAuthModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchDiagnosisExplanation()` | Fetches the 7-part AI Copilot explanation for an imported brokerage portfolio diagnosis. | `frontend/src/components/DiagnosisCopilotModal.tsx` |
| `frontend/src/lib/api.ts` | `sendDiagnosisChat()` | Chats with the Diagnosis Copilot regarding an imported portfolio's rebalancing plan. | `frontend/src/components/DiagnosisCopilotModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchNotifications()` | Retrieves investor notifications (optionally filtered to unread items), returning [] on error. | `frontend/src/components/NotificationsPanel.tsx` |
| `frontend/src/lib/api.ts` | `fetchUnreadNotificationCount()` | Fetches the count of unread investor notifications, returning 0 on request failure. | `frontend/src/components/NotificationsPanel.tsx` |
| `frontend/src/lib/api.ts` | `markNotificationRead()` | Marks a single notification read via PUT and returns whether the request succeeded. | `frontend/src/components/NotificationsPanel.tsx` |
| `frontend/src/lib/api.ts` | `markAllNotificationsRead()` | Marks every notification for the current investor as read via PUT. | `frontend/src/components/NotificationsPanel.tsx` |
| `frontend/src/lib/api.ts` | `dismissNotification()` | Deletes/dismisses a single notification record and returns whether the request succeeded. | `frontend/src/components/NotificationsPanel.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolioMonitoring()` | Fetches live drift, freshness, and monitoring metrics for a portfolio, or null on failure. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `checkPortfolioDriftAndTrigger()` | Evaluates portfolio drift thresholds server-side and returns a rebalance preview if triggered. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `fetchRebalancePreview()` | Retrieves the current proposed rebalancing trades without persisting a new portfolio version. | not statically determined |
| `frontend/src/lib/api.ts` | `applyPortfolioRebalance()` | Executes a rebalance for the given portfolio and drift thresholds, returning the new PortfolioVersion. | `frontend/src/components/RebalancePreviewModal.tsx` |
| `frontend/src/lib/api.ts` | `fetchMarketDataHealth()` | Checks market-data service health and freshness metadata, returning null if unreachable. | `frontend/src/components/DiagnosisView.tsx`, `frontend/src/components/Navbar.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolioCrisisReplay()` | Retrieves historical crisis replay drawdown and recovery simulations for a portfolio. | `frontend/src/components/StressScenariosView.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolioAlternatives()` | Requests alternative strategy portfolio variants with optional refresh round and symbol exclusions. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `adoptPortfolioAlternative()` | Adopts a chosen alternative strategy variant as a new persisted version of the portfolio. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `fetchPortfolioChangeLog()` | Fetches the narrated change log explaining edits between successive portfolio versions. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `fetchCorporateRiskAlerts()` | Fetches cached or live-scanned corporate news risk alerts for optional ticker symbols. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `triggerCorporateNewsRiskScan()` | Triggers an active corporate news risk scan for the supplied symbols and returns updated alerts. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/api.ts` | `searchMarketSecurities()` | Searches NSE/BSE securities matching a ticker or company-name query string. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestMetadata()` | Fetches backtest date bounds, broker profiles, universes, and config metadata from the API. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestImportSources()` | Loads the user's saved portfolios and versions eligible for import into the backtest wizard. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `downloadBacktestCsvTemplate()` | Downloads the sample backtest holdings CSV template file directly in the browser. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `validateBacktestImport()` | Validates manually supplied backtest holdings against the exchange security master. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `uploadBacktestCsv()` | Uploads a CSV basket file for server-side ticker and weight validation prior to backtesting. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `runBacktestPreflight()` | Checks historical price coverage and TRI benchmark availability for a proposed backtest run. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `createBacktestRun()` | Submits a new Mode A or Mode B backtest configuration to start or deduplicate a simulation job. | `frontend/src/components/BacktestConfigWizard.tsx` |
| `frontend/src/lib/api.ts` | `listBacktestRuns()` | Lists summary metadata for all backtest runs belonging to the authenticated investor. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestStatus()` | Retrieves current execution status and configuration snapshot for a single backtest run. | `frontend/src/components/BacktestConfigWizard.tsx`, `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestResults()` | Fetches aggregated summary metrics, costs, and disclosures for a completed backtest run. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestEquityCurve()` | Retrieves daily equity curve points comparing the simulated basket against benchmark series. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestTrades()` | Fetches the chronological trade execution ledger recorded during a backtest run. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `fetchBacktestContributions()` | Fetches per-stock and per-sector return and PnL attribution breakdowns for a backtest run. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `cancelBacktestRun()` | Requests cancellation of an in-progress backtest simulation job. | not statically determined |
| `frontend/src/lib/api.ts` | `deleteBacktestRun()` | Permanently deletes a saved backtest run and its stored results. | `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/api.ts` | `exportBacktestFile()` | Downloads a backtest export artifact (PDF report or performance/trades/contributions CSV). | `frontend/src/components/BacktestResultsDashboard.tsx`, `frontend/src/components/BacktestingWorkspace.tsx` |
| `frontend/src/lib/brand.ts` | `formatINR()` | Formats a numeric value as a rounded Indian Rupee currency string using en-IN grouping. | `frontend/src/components/NLPOnboardingSection.tsx`, `frontend/src/components/OnboardingWizard.tsx` |
| `frontend/src/lib/brand.ts` | `formatPercent()` | Formats a numeric percentage with one decimal place and a trailing percent sign. | not statically determined |
| `frontend/src/lib/brokerHandoff.ts` | `getBrokerAppBaseUrl()` | Resolves the external broker host base URL from env config or flips localhost/127.0.0.1 for origin isolation. | not statically determined |
| `frontend/src/lib/brokerHandoff.ts` | `encodeBase64UrlUtf8()` | Encodes a UTF-8 string into URL-safe Base64 without padding for URL fragment transport. | not statically determined |
| `frontend/src/lib/brokerHandoff.ts` | `buildBrokerBasketPayload()` | Converts a Lucid PortfolioVersion into the normalized basket payload consumed by the external broker host. | not statically determined |
| `frontend/src/lib/brokerHandoff.ts` | `buildBrokerHandoffUrl()` | Constructs the cross-origin broker host URL embedding the Base64URL-encoded basket in the hash fragment. | not statically determined |
| `frontend/src/lib/brokerHandoff.ts` | `openInExternalBroker()` | Opens the external broker host in a new browser tab, preloading the given portfolio basket when supplied. | `frontend/src/components/BacktestingWorkspace.tsx`, `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/brokerHandoff.ts` | `downloadBrokerBasketJson()` | Triggers a browser download of the portfolio's normalized broker basket JSON file. | `frontend/src/components/HoldingsView.tsx` |
| `frontend/src/lib/linkUtils.ts` | `cleanSymbol()` | Normalizes equity ticker to uppercase clean symbol without exchange suffixes. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getNseAnnouncementUrl()` | Returns canonical NSE corporate filings announcements URL. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getNseResultsUrl()` | Returns canonical NSE financial results disclosures URL. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getNseQuoteUrl()` | Returns canonical NSE stock quote overview URL. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getBseAnnouncementUrl()` | Returns canonical BSE corporate announcements URL. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getBseQuoteUrl()` | Returns canonical BSE quote overview URL. | not statically determined |
| `frontend/src/lib/linkUtils.ts` | `getExchangeFilingLinks()` | Generates verified exchange filing destinations with resilient primary and fallback URLs. | not statically determined |
| `scripts/capture_screenshots.js` | `capture()` | Launches headless Chromium, captures viewport and scrolled screenshots of localhost:3000, and saves PNGs. | not statically determined |
| `scripts/compile_all_pdfs.js` | `convertDoc()` | Renders a single Markdown design document as styled HTML, prints it to A4 PDF, and copies it to root. | not statically determined |
| `scripts/compile_all_pdfs.js` | `main()` | Launches Puppeteer once and converts each document in the configured design suite list to PDF. | pytest / CLI / runtime |
| `scripts/render_diagrams.js` | `renderDiagram()` | Generates an SVG via mermaid-cli, renders tight PDF and 2x PNG via Puppeteer, and copies them to report/images/. | not statically determined |
| `scripts/render_diagrams.js` | `main()` | Iterates through all configured Mermaid diagram names and renders each into SVG, PDF, and PNG. | pytest / CLI / runtime |
