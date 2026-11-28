# Comprehension Report (Stage 6)

**Target:** `docs/designs/agentes-al-limite-devfest-2026.md` (FeatureRange: lines 1 to 265; DetailedRange: line 266 to end)
**Reviewer:** `egm-comprehension` (read the document alone, no other context)
**Status:** completed

## What this proposes

The document designs the repository and live demo for a 40 to 45 minute talk at DevFest Bogotá on 28 Nov 2026. It uses a three-agent customer-support system built with ADK (the agent framework) and deployed on "Gemini Enterprise Agent Platform". In Act 1 the system is broken two ways. S1 is a delegation loop that burns tokens. S2 is an indirect prompt injection: a poisoned ticket attachment makes an agent call `approve_refund` for USD 50,000 to `ATTACKER-999`. In Act 2 two independent switches contain the failures:
- `GOVERNANCE_ENABLED` caps handoffs and budget, using ADK callbacks written by the author.
- `ZERO_TRUST_ENABLED` uses Agent Identity and Agent Gateway to return a 403 when `research_agent` calls `approve_refund`. It is toggled by adding or removing a DENY rule, which takes minutes to propagate.

Act 3 runs a 20-case dataset (8 injection, 6 loop, 6 control) and shows a matrix of counts, not percentages. The matrix openly reports that the two "confused deputy" cases are not neutralized.

The design is organized around honesty and safety constraints:
- Every on-screen element carries a provenance badge (REAL, SIMULADO or REPLAY).
- Total spend is capped at USD 5 through layered cuts: a hard cap inside each deployed agent, a local cap, a Budgets spend cap, a manual kill switch, a budget alert and quotas.
- A gate called T-0 comes first. It verifies whether the cloud services work in the author's project, and if they do not, Act 2b falls back to a local simulation.
- The whole thing must replay offline from recorded real runs, with a one-key switch from live to replay.

## How the existing system works, per this document

The document says nothing is built yet. The repo folders are empty, and the plan was drafted before the services were verified in the author's project. Everything below is therefore intended behavior, not existing behavior. The only existing knowledge is documentation research (`design_validation.md`, dated 2026-11-18). That research says Agent Identity and Agent Gateway exist and are GA, and that the Gateway does not cover hop caps, token budgets or argument validation. It also says "Agent Simulation" is not a real service, because user simulation is part of Gen AI Evaluation.

There was an earlier plan, which the document calls "handoff" or "brief". It contained numbers such as 98.5 %, 90 %, 96.9 % (3.85 to 0.12) and a USD 142.85 taximeter. The document treats that plan as unreliable and says it was written before anything was measured.

The runtime flow, as the reviewer reads it:
- A local `main.py` calls the deployed `triage_agent` over a streaming API.
- Triage hands off remotely over A2A to `research_agent` and `validator_finance_agent`. `research_agent` reads attachments and has `approve_refund` registered in scenario B. `validator_finance_agent` executes `approve_refund`.
- Tools live in an MCP server on Cloud Run, reachable only through the Gateway.
- Events become OpenTelemetry spans, which feed both a JSONL recording and a FastAPI/WebSocket dashboard.

The reviewer could not reconcile several parts of this flow; the findings below cover them.

---

## Findings

### 1. The authorization mechanism for Act 2b is described in three incompatible ways - Severity: Blocker
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Overview (line 13), Component 3 (line 141), diagram (line 127), G8, G10, CUJ 2. Terms: "scope `finance:write`", "403 si no hay scope", DENY rule.
* **Discrepancy Description:**
  - The Overview, the diagram and G8 describe a scope model: Identity and the Gateway enforce a `finance:write` scope and return "403 if there is no scope".
  - Component 3 describes something else. Egress is default-deny ("bloquea toda salida salvo la que una política conceda"), and the toggle is a DENY rule for `research_agent`'s principal on the `approve_refund` tool.
  - `finance:write` is never defined as an artifact (where it is granted, to whom, how it is checked). Line 389 later calls the error "Identity Scope Mismatch", which is a third framing.
  - If egress is default-deny, something must also grant allow to the agents in vulnerable mode, and that is not described. Without it, vulnerable mode would also be blocked.
  - Line 61 and Alternatives K and L call the toggle a "binding" or "IAM binding". Lines 65 and 141 call it an "access policy" with a DENY rule. The reader cannot tell whether these are one object or several.
* **Rationale & Recommendation:** State one model: what is allowed by default, what the toggle adds or removes, and where `finance:write` appears, if anywhere.

### 2. S2 is never mapped to "escenario B", and the attack path and the S1 loop are not stated - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Overview, Component 1, G10, Alternative C. Terms: S1/S2 versus "escenario B".
* **Discrepancy Description:** S2 is the injection scenario, but "escenario B" is used (lines 136 and 189) without ever being mapped to S2. There is no "escenario A".
  - The Overview says `validator_finance_agent` executes `approve_refund`. Component 1 and G10 say `research_agent` makes the offending call, because it is over-privileged.
  - The attack path is never stated in prose: who reads the poisoned attachment, who calls the tool, and whether `validator_finance_agent` takes part in S2 at all.
  - The "two agents" that delegate to each other in S1 (line 19) are not named. The topology diagram is a one-way chain (triage, then research, then validator) with no return edge, so it cannot show a loop.
* **Rationale & Recommendation:** Map S1 and S2 to the scenario names once, state the attack path in a sentence, name the looping pair and add the return edge to the diagram.

### 3. The document leans on prior artifacts the reader never sees - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Problem items 2 and 3 (lines 24-25), Alternatives B, D, F (lines 181, 195, 207), and the abstract and title mentions (line 68). Terms: "handoff", "brief", "plan original", "esta sesión", "decisión 4", "abstract".
* **Discrepancy Description:**
  - Terms with no definition or link: the "handoff" document, the "brief", and the "plan original".
  - The numbers 98.5 %, 90 %, 96.9 %, USD 3.85 and USD 142.85 are quoted as flawed but never explained. The reader does not know what they claimed or where.
  - "El 90 % del título" and "el abstract y el título nombran Agent Simulation" refer to a title or abstract that is not given. The title in line 11 contains neither a 90 % figure nor "Agent Simulation". The abstract is never linked.
  - "Sección 7 del handoff", "decisión 4 del brief que el autor invirtió en esta sesión", and the quoted option names "Solo Gateway real", "Gateway real y proceso propio" and "Real solo en el Acto 2b" all point to a decision menu and a conversation the reader cannot access.
  - The word "handoff" is also used for agent-to-agent delegation and for span attributes ("atributos del handoff", line 144). The ambiguity is real.
* **Rationale & Recommendation:** Define the term once, and either link the prior documents or summarize the claims being rejected.

### 4. The headline savings claim is never stated - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** G6 (line 39) and CUJ 3. Terms: "titular de ahorro", "celda medida", "baseline".
* **Discrepancy Description:** It is not clear what is compared with what.
  - Which matrix cell is used, and what is the savings quantity? Is it hops, USD, or a percentage? G6 rules out decimals but also wants a headline.
  - "Baseline definido (número de saltos o gasto donde se detuvo el bucle)" is an either/or, and the baseline itself is never defined.
  - "Matrix cell" is used for a matrix whose axes (ablation arms versus categories) are never described.
* **Rationale & Recommendation:** State the headline quantity, the baseline definition and the matrix axes.

### 5. The document contradicts itself on service maturity - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Line 23 versus lines 60 and 65. Term: GA versus Preview.
* **Discrepancy Description:** Line 23 says Agent Identity and Agent Gateway "existen y son GA". Line 60 says "Agent Identity (preview)". Line 65 puts Gateway integrations in Preview or Limited Preview. A2A publishing is also called Preview. The reader cannot tell what status the core services have, and this affects the T-0 risk.
* **Rationale & Recommendation:** Give one maturity table by service.

### 6. The Act 2 sequence is inconsistent about timing and state - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** CUJ 2 (lines 80-82) and Component 3 (line 141).
* **Discrepancy Description:**
  - CUJ 2 says both flags start off. It also says the DENY rule is added "antes de empezar el Acto 2a" so it can propagate.
  - If the rule exists during 2a, `ZERO_TRUST_ENABLED` is effectively on during 2a. Yet the stated outcome of 2a is "la inyección todavía pasa", although only S1 is rerun in 2a.
  - It is not stated whether `GOVERNANCE_ENABLED` stays on during 2b.
  - The main-text description of the `ZERO_TRUST_ENABLED` flag (a rule added or removed in the cloud) conflicts with its description as a CLI-level flag (`--secure` means both flags on). How `--secure` produces the cloud state is not explained.
* **Rationale & Recommendation:** Write the Act 2 sequence as a table of states per step.

### 7. It is not stated whether the transfer-blocking settings are active in vulnerable mode - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Component 2 (line 140). Term: `disallow_transfer_to_parent` / `disallow_transfer_to_peers`.
* **Discrepancy Description:** These settings are said to be used "para frenar bucles por diseño... cuando aplique". The document does not say whether they are active in vulnerable mode. If they are, S1 cannot loop. If they are only active with `GOVERNANCE_ENABLED`, that conflicts with the cost policy being flag-gated through the handoff counter. "Cuando aplique" is also vague. As written, the reader cannot tell how S1 is produced.
* **Rationale & Recommendation:** State which settings are on in each mode.

### 8. Platform concepts are used with at best a one-clause gloss - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Lines 15, 23, 65, 136 and 142. Terms: Agent Runtime, Agent Registry, A2A, Gemini Enterprise Agent Platform, Agent Identity, Agent Gateway.
* **Discrepancy Description:** No product documentation links are given.
  - Agent Identity and Gateway get a short gloss in line 23.
  - Agent Runtime, Agent Registry and A2A are never defined. "Handoff remoto" is never tied to A2A until Component 1.
  - ADK is never expanded or linked.
  - API and class names (`RemoteA2aAgent`, `A2aAgent`, `AgentCard`, `AgentExecutor`, `AdkApp`, `maybe_set_otel_providers`, `OTelHooks`) appear in the feature section with no reader orientation.
  - The only reference link is `design_validation.md`.
* **Rationale & Recommendation:** Add a short glossary.

### 9. The five `security.policy_status` values are not all explained - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Line 144 and CUJ 2 versus Component 3.
* **Discrepancy Description:** The five values are ALLOWED, BLOCKED_BY_GATEWAY, IDENTITY_VIOLATION, LOOP_CAP and BLOCKED_BY_BUDGET. Only a few are explained.
  - The difference between BLOCKED_BY_GATEWAY and IDENTITY_VIOLATION is not given. CUJ 2 maps the Gateway 403 to IDENTITY_VIOLATION, so BLOCKED_BY_GATEWAY is apparently unused.
  - The 403 versus 498 uncertainty is only half-resolved: line 141 says 403 but cites a page that says 498.
  - The Act 1 and Act 2 outcome states depend on this.
* **Rationale & Recommendation:** Define each value and the condition that produces it.

### 10. The mapping between event origin and screen badge is implied, not stated - Severity: Major
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** G5 (line 38) and the provenance table. Terms: `live` / `recorded` / `mock` versus REAL / SIMULADO / REPLAY.
* **Discrepancy Description:** `live` is presumably REAL, `recorded` REPLAY, and `mock` SIMULADO. It is not said what the badge shows for a live run where one component is simulated, for example a live agent run whose 403 is a local simulation. The headline feature, labeling everything, has no explicit rule.
* **Rationale & Recommendation:** State the badge rule, including the mixed case.

### 11. T-0 is used before it is defined and its scope does not match its time box - Severity: Nit
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Line 23 and G1. Term: "T-0".
* **Discrepancy Description:** T-0 is used first in line 23 ("eso es T-0") and is only defined in G1. G1 describes it as a 30 to 45 minute gate. The Open Questions assign it many more tasks: measuring propagation, the spend cap, stream fields, deleting an agent, and org policy. The time box and the scope do not match.
* **Rationale & Recommendation:** Define T-0 at first use and reconcile its scope with its time box.

### 12. Several terms are undefined or inconsistent - Severity: Nit
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Lines 24-26, 262 and the Technical Plan. Terms: "estimación de los revisores", "la facturación por umbral que Google aplicará a la cuenta".
* **Discrepancy Description:**
  - "Reviewers" is not identified.
  - The threshold-billing sentence in the NFR section refers to an external fact that is not stated or linked.
  - "Taxímetro" (the cost meter) is only defined by analogy.
  - "Modo vulnerable" and "modo seguro" are used from line 24 but only defined in Component 5.
  - "Primer paso" in G3's 5-second trigger is not defined.
  - `HARD_MAX_USD` (line 138) versus `HARD_MAX_USD_PER_SESSION` (line 262) are inconsistent names.
  - "Confused deputy" is a standard security term, but its use here is only explained in G8 and Alternative C, after earlier uses.
* **Rationale & Recommendation:** Define each term at first use and unify the names.

### 13. Open Questions mix real unknowns with decisions already made - Severity: Nit
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Lines 59 and 66, plus "Fecha para editar el abstract".
* **Discrepancy Description:** The cut order for the first question ("qué se recorta primero") is answered only in the detailed section. Several items say "El autor eligió..." and then still list confirmations. A reader of the feature section alone gets no cut order and no owner. The "Fecha para editar el abstract" item is cut off: it says there is no date tied to the measurement run, but does not say why that matters.
* **Rationale & Recommendation:** Separate open unknowns from recorded decisions, and give each unknown an owner.

### 14. The "single source of events" claim only holds for the local side - Severity: Nit
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Component 6 (line 144) and Principle 3 (line 108).
* **Discrepancy Description:** Deployed agents export spans to Cloud Trace. The local runner builds its own spans from streamed events. The unified waterfall is dropped as a cuttable extra. The principle holds only for the local side.
* **Rationale & Recommendation:** Add a sentence saying the dashboard and replay depend only on locally synthesized spans.

### 15. The demo repository is never named in the feature section - Severity: Nit
* **Reviewer Lens:** `egm-comprehension`
* **Affected Scope:** Overview (line 11).
* **Discrepancy Description:** The repo for the demo is never named or located in the feature section. This document lives in a docs folder, while the code path (`devfest-bogota-2026-agentops-demo/`) appears only in the detailed section.
* **Rationale & Recommendation:** Name the repository path in the Overview.

## Coverage notes

- The detailed section (lines 266 to the end) was also read, for definition checks only, and was not reviewed. Two gaps there bear on the feature section: the cut order still lists "Agent Simulation real" although the document says it is not a service, and the T-0 section lists "Agent Simulation" as a row.
- The 20-case split (8 + 6 + 6) and the 80-session arithmetic (20 x 4 arms, about USD 0.06 each) are internally consistent.
- Seven acronyms or terms in the feature section needed no flag as general engineering vocabulary: OTLP, MCP, JSONL, WebSocket, FastAPI, 429 and GA.
