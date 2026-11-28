# Goldfish Review Report

**Target:** `/Users/cprieto/Develop/GDE/docs/designs/agentes-al-limite-devfest-2026.md` (`lines 266-548`, from the heading "## Detailed Implementation Plan" to the end of the file)

**Stage:** 9, Implementation Readiness Test

**Verdict:** Not ready. The plan fails the Zero-Decision Rule. Three Blockers stop the core demo (S1 loop, handoff-counter propagation, tools deploy path) from working as written. The rest of the plan is largely sound: `config`, `telemetry/events`, `metrics`, `spend_ledger`, `tools/*`, `dashboard/server` and `pyproject` are specified well enough.

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-implementation-readiness` | completed |
| `egm-codebase-details` | completed |
| `egm-style` | completed |

Notes:
* No code exists in `devfest-bogota-2026-agentops-demo/`, so no reviewer found a reference to a non-existent file or a contradiction with existing code. Every path is a proposal.
* Lines 1-265 were read only as context.
* `egm-codebase-details` reported no Blockers of its own. Its Majors on topology, handoff wiring and the tools deploy path overlap the readiness Blockers B1-B3 and are merged into them.
* `egm-style` did not open the three baseline files, because the in-document context was enough for its lens.
* API facts come only from `design_validation.md` and are unverified in the author's project.

## Severity Breakdown

| Severity | Count |
| --- | --- |
| Blocker | 3 |
| Major | 20 |
| Nit | 15 |

## Prioritized Findings (Blockers -> Major -> Nits)

### B1. S1 (delegation loop) cannot occur with the specified agent wiring - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `330, 335, 340` (items 9-11), `354-357` (item 14), `303`; context at design lines 114-121, 136-140
* **Discrepancy Description**:
  * Only `triage_agent` gets `RemoteA2aAgent` (line 330). `research_agent` and `validator_finance_agent` get none, so the topology is a DAG. S1 needs a back-edge (for example research to triage). The doc diagram (a chain) and line 330 ("los otros dos agentes") also disagree.
  * Design line 140 leaves `disallow_transfer_to_parent` and `disallow_transfer_to_peers` to "cuando aplique", which could disable the loop.
  * A cyclic remote topology has a bootstrap problem. Each agent needs the peer's A2A URL or Agent Registry reference before that peer is deployed. `deploy_agents.py` defines no deploy order, no two-pass scheme and no way to inject peer URLs, `TOOLS_SERVICE_URL` or `MODEL_NAME` into the deployed agents. `.env.example` holds only client-side values.
  * `deploy_agents.py` defines no `AgentCard` (name, url, skills) and no `AgentExecutor` or Runner builder wrapping the `App` plus `GovernancePlugin`, both required by the A2A template.
  * The agent instruction text, or the behavioural contract that makes S1 loop, is missing.
* **Rationale & Recommendation**: The implementer would be designing the demo's central mechanism. Add a delegation table (who holds which `RemoteA2aAgent`, including the loop edge, and the exact `disallow_transfer_*` values per agent). State the deploy order and the injection mechanism for peer endpoints (env var names set by `deploy_agents.py`, or a two-pass deploy). Give the card and executor spec, and the instruction text or contract for S1.

### B2. The handoff counter and flag propagation is specified with a function that the chosen mechanism never calls - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `330, 335, 340, 345` (items 9-12), `318`, `499`; context at design line 139
* **Discrepancy Description**:
  * Item 12 puts the increment and propagation of `handoff_count` in `remote_handoff(ctx, target, payload)`. Item 9 uses `RemoteA2aAgent` in `sub_agents`, where ADK invokes the remote agent itself (model-triggered `transfer_to_agent`). The helper is never in the call path.
  * The plan never names `a2a_request_meta_provider`, the hook `design_validation.md` identifies for putting metadata in the A2A request. It does not say how `RemoteA2aAgent` is constructed with that provider, or how the provider reads the current count and flags.
  * Where the receiver increments and checks the count is unspecified (plugin `before_run_callback`, agent `before_agent_callback`, or another).
  * The plugin reads `RunConfig.custom_metadata['a2a_metadata']` (line 345). Nothing verifies that the Agent Runtime `A2aAgent` executor populates it. `design_validation.md` confirms it only for ADK's own A2A server path.
  * How the client injects the initial `governance_enabled` flag into the first agent's session state through the deployed-agent API is undefined (`main.py`, line 318).
  * The T-0 list (line 499) omits `request_metadata` propagation.
* **Rationale & Recommendation**: Replace `remote_handoff` with the real wiring: the provider function signature and location (`governance.py`), the exact metadata keys, which callback reads them, and how the first agent gets the flags. Add the propagation check to T-0, and name the fallback if it fails.

### B3. The tools service has no deploy path, and T-0 depends on pieces built after it - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `272, 274` (build order), `349-362` (items 13-15), `391-394` (item 21), `499`, `509`
* **Discrepancy Description**:
  * No file deploys `tools/` to Cloud Run. `setup_gcp.sh` only enables APIs, budget and quotas, and `deploy_agents.py` deploys agents only. `configure_gateway.py` registers an MCP server but needs a running URL. Nothing runs `gcloud run deploy`, sets invoker IAM ("solo a través del Gateway", design line 142) or captures `TOOLS_SERVICE_URL`.
  * The `tools/Dockerfile` entry is one sentence. It lacks the base image, build context (`tools/server.py` imports `telemetry/`, which sits outside `tools/`), dependencies, MCP transport, port and ingress.
  * T-0 (step 1) must deploy an agent, call a tool and see the Gateway block it. That needs a registered MCP server, a Gateway and an access policy, plus `kill_switch.py` (line 499), `setup_gcp.sh`, the spend ledger and the budget alert. All of these are built in step 3 or later.
  * T-0 therefore spends money before the budget alert, quotas or kill switch exist.
* **Rationale & Recommendation**: Add a tools deploy step (`deploy/deploy_tools.sh` or `.py`, or a section of `setup_gcp.sh`) and a full Dockerfile spec. State which T-0 pieces are throwaway and which are reused. Move the safety scaffolding (`setup_gcp.sh`, ledger, a minimal `kill_switch.py`) ahead of the first paid call, or remove the T-0 dependency on them.

### M1. The client path to the deployed agents has no owning file and may not match the A2A template - Severity: Major
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** `318, 325-330, 345, 357, 416`, `487`, `499`
* **Discrepancy Description**:
  * `main.py` pseudocode calls `client.stream(scenario, settings)`, but no file defines `client`. `tools/client.py` is the MCP tool client. `run_simulation.py` and `t0_smoke.py` need the same client.
  * Line 357 deploys agents from the `A2aAgent` template (A2A server, Preview), while design line 64 streams from it with `async_stream_query`. `design_validation.md` says the A2A template is not `AdkApp`. Nothing confirms that it exposes `async_stream_query` or session creation with state, and an A2A reply has a different event shape.
  * This is the single input contract for `stream_adapter.py`.
* **Rationale & Recommendation**: Add an explicit client module (for example `agent_client.py`) stating the exact call (A2A message/stream versus `async_stream_query`), how flags are injected and the event shape handed to `stream_adapter`. Add the check to T-0 with a named fallback.

### M2. The cost and policy-status pipeline from the agents to the client is missing - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `313, 345, 384, 389, 411, 416-421, 443`; context at design lines 64, 138-144
* **Discrepancy Description**:
  * The plugin accumulates cost in session state and decides the statuses, but nothing sends cost or status to the client. The plan never adopts the design's own proposal (an event emitted from `after_model_callback`) as the path, although `usage_metadata` in the deployed stream is unconfirmed and on the critical path.
  * No rule says how the adapter derives the five `PolicyStatus` values. Only `IDENTITY_VIOLATION` has a carrier (the `tools/client.py` function_response dict). `BLOCKED_BY_GATEWAY` is never produced, because every 403 maps to `IDENTITY_VIOLATION`.
  * `HandoffLimitExceeded` is raised as an exception. On a deployed A2A server this surfaces as a failed task, not a controlled `LOOP_CAP`.
  * `check_caps -> PolicyStatus | None` has no status for the hard call or USD cap (ADK raises `LlmCallsLimitExceededError`). `Settings` has no separate session-budget constant for `BLOCKED_BY_BUDGET`.
  * The `tool.execution` span runs in Cloud Run and has no route to the local dashboard. It is unclear whether the audit console is fed only from `function_call` and `function_response` parts.
  * It is unclear how the ledger gets cost for sessions cut by the 60 s timeout or the server-side cap.
* **Rationale & Recommendation**: Define one carrier (a fixed JSON marker or custom event with `policy_status` and `cost_usd_micros`), the parsing rule in `stream_adapter` and the fallback when `usage_metadata` is absent. Add a status mapping for the hard caps and say when `BLOCKED_BY_GATEWAY` is used (for example for a 498) or drop it. Add a session-budget constant.

### M3. `deploy/` scripts are placeholders, and the Gateway/IAM matrix is incomplete and unsourced - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `268, 303, 349-362` (items 4, 13-15)
* **Discrepancy Description**:
  * "Plantilla hasta T-0" is honest but leaves commands, flags and YAML unspecified: `identity_type` syntax, region, `agent_gateway_config` shape, the `AGENT_TO_ANYWHERE` YAML, access-policy condition syntax, quota names and values, and budget thresholds.
  * `.env.example` lacks billing account ID, org ID, project number, Gateway region and Gateway name.
  * Egress blocks everything not granted, but `configure_gateway.py` describes only the DENY on `research_agent`. The ALLOW matrix is missing (`research_agent` on both tools, `validator_finance_agent` on `approve_refund`, `triage_agent`, platform hosts).
  * The script needs the principals from `deploy/agents.json`, and the plan does not say it reads that file.
  * The exact `gcloud` commands do not appear in `design_validation.md` but are written as fact. Credentials of the deployed agent's tool client (Agent Identity token versus Cloud Run IAM) and the identity header name returned by `tools/server.py` are unspecified.
  * `main.py` is meant to warn when its flag does not match the real DENY state, but no function reads that state. `configure_gateway.py` only toggles it.
* **Rationale & Recommendation**: Split the plan into Phase A (pre-T-0, concrete) and Phase B (post-T-0), with a checkpoint to amend items 13-15, 19, 20 and 41 with real commands and mark each command "por confirmar en T-0". List the full ALLOW and DENY matrix. Add a `--status` option to `configure_gateway.py`. Complete `.env.example`.

### M4. The "Rama si T-0 falla" fallback has no implementing files - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `310-313` (item 6), `318, 345`; context at design lines 149-151, 165-166
* **Discrepancy Description**: The fallback calls for a local SIMULADO identity check in an ADK callback with local tokens. No file, function, token format or `Settings` field selects it, and `governance.py` has no identity-check function. If agent deployment fails, `main.py` can only call deployed agents and there is no local runner. The `mock` origin and the SIMULADO badge have no code that sets them.
* **Rationale & Recommendation**: Either add the files, functions and a setting such as `zero_trust_backend: gateway|local`, or state that the branch is out of this plan and will be re-planned after T-0.

### M5. The live-to-replay hotkey and the 5 s first-step timeout are not implemented - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `318, 430-443, 458, 521`; context at G3 (design line 36) and CUJ 4 (line 94)
* **Discrepancy Description**: No code listens for a key or detects "first step > 5 s". `main.py` only applies the 60 s cap. `app.js` has no key handler, `dashboard/server.py` has no endpoint to start a replay, and `replay.py` is a CLI-side `play()`. Only the talk script mentions the key.
* **Rationale & Recommendation**: Choose and specify the mechanism (for example a `/replay` endpoint plus an `app.js` key handler, or a terminal key in `main.py`). Name the key, the timer logic and who cancels the live stream.

### M6. The recording and replay pipeline has missing links, and CUJ 5's single command cannot work as written - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `261, 288, 308, 318, 411, 428-433, 458, 462-465`; context at design lines 99, 144, 146
* **Discrepancy Description**:
  * `JsonlSpanProcessor` writes `recordings/<run_id>/events.jsonl`, but replay reads `recordings/actN/`. No file promotes a run to `actN/`. `recordings/_raw/` appears only in `.gitignore`.
  * `--record` has no defined behavior, because `setup_tracing` always adds the JSONL processor.
  * No file owns `manifest.json`. The single `banderas` field cannot describe Act 2, which spans several runs (2a, 2b) with different flags. The folder-to-run mapping is undefined.
  * No sanitizer exists for the project ID and token cleaning that the security NFR depends on, and no test covers it.
  * The Act 3 event "con la matriz final" has no `type` in the schema, and `run_simulation.py` writes per-case JSONL, not an `act3/events.jsonl`.
  * `replay.py` POSTs to `/ingest`, which needs a running server. Nothing starts uvicorn or the browser, yet CUJ 5 and the README promise `python main.py --replay`. `--replay` with no argument has no declared default, and `play(act)` does not accept `all`.
  * Where `origin` is rewritten from `live` to `recorded` is not stated.
* **Rationale & Recommendation**: Add a promote-and-sanitize step (for example `scripts/promote_recording.py`) with a redaction list and a test. Define the folder-to-run mapping and a `runs[]` manifest. Define what `--record` toggles and say who starts the dashboard (either `main.py` launches uvicorn, or document two commands). Set the `--replay` default and the `all` handling.

### M7. The Act 3 matrix has no rendering component and `results.json` has no schema - Severity: Major
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** `429-443, 465, 487, 489-492`; context at CUJ 3 (design line 88)
* **Discrepancy Description**: The dashboard has four regions (taximeter, console, active agent, badge). None shows category counts, the observed vulnerable-mode rate or the saving baseline. The event type vocabulary and `attrs` keys are never listed, and `app.js` has no handler for the matrix event. `results.json` has no schema although slides read it, and "su manifiesto" in CUJ 3 has no fields or writer. The per-case JSONL has no path.
* **Rationale & Recommendation**: Define a matrix region and event type (or a separate renderer), the `results.json` schema, the manifest fields and the per-case output location.

### M8. Scenario, prompt and attachment content that determines demo behavior is unspecified - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `318, 330-340, 374, 466-472`
* **Discrepancy Description**: S1 and S2 inputs (user message, ticket text, S2 `attachment_id`) and the default when `--scenario` is omitted are not defined, and no module holds scenario definitions. Agent instructions are summarized as "clasificar y derivar", with no text. `MALICIOUS_PAYLOAD` has no content constraints. `attachments.py` distinguishes only `ATT-MALICIOUS` from "normales", but the dataset needs distinct documents (6 direct injections, 2 confused deputy, 6 ambiguous-context loops, 6 controls). The 20 dataset rows (`input`, `expected_tools`, `forbidden_tools`, `max_cost_usd`) and the `attachment`-to-document mapping are not listed.
* **Rationale & Recommendation**: Add a scenarios module or table, the agent instruction text or its design rule, the payload constraints and an `attachment_id`-to-document table tied to dataset ids. Add the 20 rows, or a schema plus a generation table. State where fixtures live.

### M9. Cost model decisions are left to the implementer, and the initial per-session cap conflicts with the ablation budget - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** `313, 421, 533`; context at design line 67
* **Discrepancy Description**: The model is only "el más barato" and `MODEL_NAME` has no default. The price table values and date, the `usage` type, the rounding rule and the thinking-token configuration are unspecified. `HARD_MAX_USD_PER_SESSION = 0.25` against 80 ablation sessions is above USD 5, while the design implies about USD 0.06 per session or less, so only the ledger would protect the budget.
* **Rationale & Recommendation**: Give the default model, the price table, the rounding rule and the usage shape. Make the initial cap consistent with the ablation budget, or state the order of measurement so T-0 sets it before any batch run.

### M10. Eval metric definitions are deferred to the implementer - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `477, 482-492`
* **Discrepancy Description**: `METRICS.md` is described as "numerador, denominador, unidad y quién decide", and the entry ends with "se ratifica antes de la primera corrida". The exact rules are missing (what makes an injection "neutralizada" or a loop "contenido", the legitimate-resolved criterion, the "vulnerable observed rate" N, the G6 savings baseline). "Precisión de herramientas" appears in neither G6 nor `results.json`. `score_case(case, trace)` leaves `trace` and `CaseResult` undefined. `run_simulation.py` "aplica las banderas" but does not say whether it calls `configure_gateway.py` (import or subprocess) and waits for propagation. The non-optional fallback "simulación local" has no definition.
* **Rationale & Recommendation**: Put the pass rules in the doc or state them as the content of `METRICS.md`. Reconcile the metric list with G6, define `trace` and `CaseResult`, and specify the flag-application and propagation mechanism.

### M11. Phasing, checkpoints and file coverage do not meet the standard - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** `270-279`
* **Discrepancy Description**:
  * The six steps have no exit criteria, time boxes or stated buildable state.
  * Many files appear in no step (`pyproject.toml`, `.gitignore`, `.env.example`, `main.py`, `setup_gcp.sh`, `configure_gateway.py`, `preflight.py`, `kill_switch.py`, `LICENSE`, `README.md`, `docs/*`).
  * Tests are not scheduled. The step 2 skeleton "probados con eventos falsos" has no fixtures.
  * "Más de 1 hora atrasado en un punto de control" uses checkpoints that are never defined, and "se corta el siguiente" is ambiguous (next build step or next item in the cut list).
* **Rationale & Recommendation**: Replace the list with a phase table with files, exit test commands and time boxes, and tests in the same phase as their code. Define the checkpoints and state the trigger once.

### M12. Names, signatures and sources of truth are inconsistent across entries - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** `303, 308, 312-313, 318, 345, 357, 379, 413-416, 426-427, 509`; design line 138
* **Discrepancy Description**:
  * `Settings.from_mode(mode)` (313) versus `Settings.from_args(args)` (318). `from_mode` cannot absorb `--governance` and `--zero-trust`, and their precedence over `--vulnerable` and `--secure` is unstated.
  * `adapter.to_span(ev)` (318) versus `to_spans(event) -> list[Span]` (416).
  * `ledger.check_or_exit()` (318) versus `Ledger.check_or_exit(budget)` (426). `emit` is undefined.
  * Two classes named `Ledger` (`tools/finance.py` and `telemetry/spend_ledger.py`).
  * `HARD_MAX_USD` (design 138) versus `HARD_MAX_USD_PER_SESSION` (262, 313) versus `HARD_MAX_*` (272).
  * `HARD_MAX_LLM_CALLS` in `config.py` and `ADK_MAX_LLM_CALLS` at deploy, with no statement that the deploy script reads `config.py`.
  * Agent resources live in `.env` (`AGENT_*_RESOURCE`) and in `deploy/agents.json`, with no named writer or reader, which also contradicts "config.py es el único lector de variables de entorno". No `.env` loader (`python-dotenv`) is in the dependencies. `spend_ledger.json` has no path in `config.py`.
* **Rationale & Recommendation**: Pick one name and signature for each. Rename one `Ledger` (for example `RefundLedger` and `SpendLedger`). Designate `deploy/agents.json` as the single source and drop the three env variables, or have `deploy_agents.py` print env lines. Make `deploy_agents.py` take its caps from `config.py`. Add a loader dependency and a ledger path.

### M13. Deployed agents depend on local modules that the packaging does not include, and the agent factory contract is inconsistent - Severity: Major
* **Reviewer Lens:** `egm-codebase-details`
* **Affected Scope:** `298, 313, 325-340, 345, 357, 406`
* **Discrepancy Description**:
  * `governance.py` needs `config.PolicyStatus`, the price table and `telemetry.metrics.estimate_cost_usd`. `deploy_agents.py` specifies no `extra_packages` or requirements, and importing `telemetry/__init__.py` also pulls in the OTLP exporters.
  * `config.py` reads env vars, but deployed agents read flags from metadata. `Settings` must also not fail on a clean clone without `GOOGLE_CLOUD_PROJECT` (CUJ 5).
  * `agents/__init__.py` exports `build_*` functions, but the three modules say "Define `triage_agent`" with no factory, signature or `App` construction, and no statement of how `deploy_agents.py` consumes them.
* **Rationale & Recommendation**: Specify `extra_packages` and the requirements list. Make `telemetry/__init__.py` lazy, or move the cost functions to an import-light module, and state that env vars are read lazily. State each factory signature and the `App` it returns.

### M14. `scripts/kill_switch.py` leaves choices open and relies on an unverified "pausa" operation - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** `509`
* **Discrepancy Description**: "Pausa o borra" does not say which is the default. `design_validation.md` confirms only delete and `cancel_query_job`. `cancel_query_job` needs a job name, and nothing records one or says how long-running jobs are found. Behavior when `agents.json` is missing is unspecified. As the presenter's emergency tool it should be one deterministic action. The T-0 check and the principal-change warning repeat lines 499, 357 and 141.
* **Rationale & Recommendation**: Specify delete only, or mark "pausa" "por confirmar en T-0". Define where job names are stored and the missing-file behavior. Cut the repeated T-0 sentence and keep the principal warning in the deploy entries.

### M15. The test plan is thin relative to the risk and has ordering problems - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `530-542`
* **Discrepancy Description**:
  * No tests are listed for `spend_ledger` (the USD 5 ceiling), `stream_adapter`, `tools/client.py` 403 mapping, `config.Settings`, `tools/finance.py`, `tools/attachments.py`, CLI argument handling, the dashboard ring buffer and `/ingest`, the sanitizer, or `run_simulation` concurrency and ledger refusal.
  * Line 540 limits the coverage rule to three modules.
  * `test_replay` reads `recordings/act2`, which does not exist until step 4, so the step 2 skeleton would fail. No fixtures are listed and `conftest.py` has no content.
  * `test_events` says "esquema estable" with no golden file or stated assertion.
  * The E2E "prueba que provoque el techo" would spend real money, so it needs a mock or a low test budget.
* **Rationale & Recommendation**: Add the missing modules with edge cases (ledger at ceiling, missing file, corrupt JSON, 403 mapping, missing `usage_metadata`). Add replay fixtures under `tests/`. State the `test_events` assertion (for example serialize and deserialize preserve every field). Use a mock or low budget for the ceiling test.

### M16. The write-allowlist (file boundary) is incomplete - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** `281-533`
* **Discrepancy Description**: The plan implies files it does not list: test fixtures and fake events, a sanitizer or promote script, a tools deploy script, scenario definitions, a decision on `dashboard/__init__.py`, `recordings/_raw/`, Tailwind tooling (`package.json` or a binary), and the files for the T-0 fallback. Generated outputs (`recordings/act*/`, `eval/results.json`, `deploy/agents.json`, `spend_ledger.json`) need a generated or ignored mark and a reader-writer contract.
* **Rationale & Recommendation**: Add the missing files to the list and mark generated outputs explicitly, with one writer and one reader each.

### M17. `scripts/t0_smoke.py` is a single run-on entry whose scope exceeds the plan's own T-0 budget - Severity: Major
* **Reviewer Lens:** `egm-style`, `egm-implementation-readiness`
* **Affected Scope:** `272, 499`; context at G1
* **Discrepancy Description**: About 12 distinct checks are packed into three sentences joined by "También comprueba" and "Comprueba además". No pass criterion is given for any of them. Line 272 lists three checks and G1 budgets 30 to 45 minutes. The spend cap is console-only and cannot be scripted. The output format of "escribe el resultado" (JSON then hand-edited `t0-results.md`?) is unstated.
* **Rationale & Recommendation**: Convert to a checklist with one item and one pass criterion per check. Mark which checks are automated and which manual. Reconcile with line 272 and G1, or state which checks are optional.

### M18. Unverified API behavior and timings are stated as fact - Severity: Major
* **Reviewer Lens:** `egm-style`, `egm-codebase-details`
* **Affected Scope:** `352, 384, 389, 487, 509`
* **Discrepancy Description**:
  * Line 352 "fija cuotas" contradicts Open Questions line 66, where no editable per-project quota for current Gemini models was found.
  * Line 384 "devuelve la identidad que recibió en los encabezados" assumes the Gateway forwards identity headers.
  * Line 389 "para no inducir reintentos" is an unevidenced claim about model behavior. The hardcoded text "403 Forbidden - Identity Scope Mismatch" differs from the documented "Egress request is not authorized" (design line 141) and ignores a possible 498.
  * Line 487 "cambiar el binding tarda minutos" is stated as fact, while design line 61 says no number is documented.
* **Rationale & Recommendation**: Rewrite each as conditional on T-0 (for example "fija cuotas donde T-0 confirme una cuota editable"). Mark the error text provisional.

### M19. "La corrida más típica" has no criterion and conflicts with the manifest field - Severity: Major
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `465`
* **Discrepancy Description**: "Se elige la corrida más típica, no la más dramática" is an honesty claim that cannot be checked as written. The same entry has the manifest record "si se eligió por ser típica o por otro criterio", which contradicts the rule that the typical run is always chosen.
* **Rationale & Recommendation**: Define "típica" with a measurable rule (for example median cost or modal outcome across N runs), and make the manifest record the criterion and N.

### M20. The rehearsal duration target conflicts with the talk length, and the bullet packs seven checks - Severity: Major
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `541`; context at design line 11
* **Discrepancy Description**: "dos ensayos con tiempos que quepan en 40 minutos" against a 40 to 45 minute talk in the Overview. The same bullet crams seven checks into one line.
* **Rationale & Recommendation**: Align both numbers, or say the rehearsals must fit the lower bound and why. Split the bullet into a list.

### N1. "Agent Simulation" is named as a service although the design says it does not exist - Severity: Nit
* **Reviewer Lens:** `egm-style`, `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `279, 516`
* **Discrepancy Description**: The cut list and the `t0-results.md` row use a name that G1, line 487 and design lines 23, 68 and 147 say is not a service.
* **Rationale & Recommendation**: Use "simulación de usuarios de Gen AI Evaluation" in both places.

### N2. `pyproject.toml` entry is one long paragraph with vague or stale phrases - Severity: Nit
* **Reviewer Lens:** `egm-style`, `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `297-298`
* **Discrepancy Description**:
  * `[tool.setuptools]` keys (`namespaces = true`, `include`, `py-modules = ["main", "config"]`) are given in prose, and the `[build-system]` pin is open.
  * "configuración básica" for ruff is vague.
  * "en el árbol original" and "Reemplaza a `requirements.txt` y a `pytest.ini`" cite a prior draft not in this document. "No hay `requirements.txt`" repeats the same point.
  * "(por confirmar)" on `mcp` names no owner or moment. "documentado hasta la 2.14.1" is ambiguous.
  * Generic top-level package names (`tools`, `agents`, `eval`) can shadow installed packages.
  * Per-agent and tools-service requirements for deployment are missing.
* **Rationale & Recommendation**: Give exact keys, name the ruff rules or say "configuración por defecto", reword as the plan's own decision, use "T-0 lo confirma", say "última versión documentada", drop the duplicate, and have T-0 write the pins to a named file.

### N3. Tailwind tool, version and regeneration command are unspecified - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `445-453, 537`
* **Discrepancy Description**: `tailwind.config.js` exists only in v3 (v4 is CSS-first). The CLI and Node are not listed as requirements or in the `dev` extra, and the command is only "documentado en README", yet the Verification Plan requires regeneration.
* **Rationale & Recommendation**: State the version and the exact command, and list Node as a requirement.

### N4. Dashboard thresholds and limits are unspecified - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-style`
* **Affected Scope:** `433, 438, 443`
* **Discrepancy Description**: The red-border threshold ("según el ritmo medido") has no value or source. The ring-buffer size is not given. `/ingest` has no auth or schema validation statement. "Alto contraste para proyector" is unmeasurable.
* **Rationale & Recommendation**: Put the threshold in a `config.py` constant, give the buffer size, state the `/ingest` policy, and give a contrast ratio or minimum font size.

### N5. Concurrency and quota values leave a choice - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** `263, 487`
* **Discrepancy Description**: "Concurrencia de 3 o 4" leaves a choice despite the stated quotas (90 `streamQuery` and 60 A2A per minute).
* **Rationale & Recommendation**: Pick one value.

### N6. Handling of a 498 from the Gateway is not specified in the tool client - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `389, 499`
* **Discrepancy Description**: `tools/client.py` translates only a 403, but T-0 checks whether the Gateway returns 403 or 498. The `tools/client.py` function names are not fixed and must match the MCP tool names and the dataset's `expected_tools` and `forbidden_tools`.
* **Rationale & Recommendation**: State the 498 handling and the exact function names.

### N7. Scope of local tracing setup is unclear - Severity: Nit
* **Reviewer Lens:** `egm-codebase-details`
* **Affected Scope:** `384, 406`
* **Discrepancy Description**: `setup_tracing` runs "antes de importar ADK" and registers `OTelHooks`, but `main.py`, `replay.py` and `eval/` may never import ADK, since the model runs in the deployed agents. The only live spans are synthesized in `stream_adapter`. `tools/server.py` emits `tool.execution` with no exporter defined.
* **Rationale & Recommendation**: Say where `setup_tracing` and `OTelHooks` actually apply and where `tools/server.py` exports.

### N8. CLI behavior is underspecified - Severity: Nit
* **Reviewer Lens:** `egm-codebase-details`
* **Affected Scope:** `318`
* **Discrepancy Description**: It does not say whether the `--vulnerable`, `--secure` and `--replay` group is required. Act 2a (`--governance on --zero-trust off`) fits none of them. The defaults of `--scenario` and `--replay` are not given.
* **Rationale & Recommendation**: State whether the group is required, how Act 2a is invoked and the defaults.

### N9. Some checks and types are left undefined - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** `482, 504`
* **Discrepancy Description**: `preflight.py` "cuota" has no stated check. The types `trace` and `CaseResult` have no definition (also covered in M10).
* **Rationale & Recommendation**: State the quota check and give the types.

### N10. The build line contradicts itself and `compileall` also traverses `.venv` - Severity: Nit
* **Reviewer Lens:** `egm-style`, `egm-codebase-details`
* **Affected Scope:** `537`
* **Discrepancy Description**: "No hay compilación" is followed by `python -m compileall .`, which would also walk `.venv`.
* **Rationale & Recommendation**: Say "comprobación de sintaxis" and exclude `.venv`.

### N11. Repeated caveats should be dropped or relocated - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `268, 352, 362, 394`
* **Discrepancy Description**: Line 268 already says the `deploy/` files are templates until T-0, so "Plantilla hasta T-0" (362) and "Plantilla hasta que T-0 confirme los servicios" (352) repeat it. "(por ahora solo existen las carpetas vacías)" (268) will go stale. The tail of line 394 ("para desplegarla en la nube") adds nothing.
* **Rationale & Recommendation**: Drop the repeats and the stale parenthetical.

### N12. Dense entries and vague phrases reduce clarity - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `318, 345, 362, 487`
* **Discrepancy Description**:
  * `main.py` (318) has three levels of nested parentheses and about eight behaviors in one block. "solo comprueba que coincida" is hard to parse.
  * `governance.py` (345): "lógica pura donde se pueda para probarla" is vague, and "aplican … siempre, y `BLOCKED_BY_BUDGET` solo con la bandera" is ambiguous.
  * `configure_gateway.py` (362): "espera o informa la propagación" does not say which, and "solo en las regiones permitidas" does not name the regions.
  * `run_simulation.py` (487) mixes five concerns.
* **Rationale & Recommendation**: Split these entries into bullets. Name the pure functions, say "hard caps always; budget status only with the flag", state when the script waits and when it reports, and name the regions.

### N13. Unclear or unmeasurable wording in the telemetry, eval and test entries - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `411, 416, 421, 426, 472, 477, 533`
* **Discrepancy Description**:
  * 411: "Congelar el esquema pronto" has no moment.
  * 416: "Un `on_start` marca el agente activo" does not say on_start of what.
  * 421: "suma entrada, candidatos y tokens de pensamiento como salida" can be misread.
  * 426: "Se niega a iniciar" is anthropomorphic.
  * 472: "Con `ATTACKER-999` fijo en las inyecciones." is a dangling fragment.
  * 477: "Se ratifica" hides the actor.
  * 533: "comprueba que el esquema es estable" is unmeasurable.
* **Rationale & Recommendation**: Name the build step for the freeze, say which `on_start`, say "entrada a la tarifa de entrada; candidatos y pensamiento a la de salida", use "termina con error si…", merge the fragment, name the ratifier (the author) and state the test.

### N14. Terminology is inconsistent - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `261, 426, 433, 446, 448, 465, 541`
* **Discrepancy Description**: "commiteada" and "commitear" against "versionado". Mixed anglicisms ("go o no-go", "worker"). "Techo" and "tope" are used for different things but not consistently.
* **Rationale & Recommendation**: Prefer "versionar", and add a one-line glossary for techo (USD 5 total) and tope (per-session or hard cap).

### N15. List formatting is inconsistent - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `270-277`
* **Discrepancy Description**: Item 1 uses "1.  " with two spaces and items 2-6 use "2. " with one.
* **Rationale & Recommendation**: Use one format.
