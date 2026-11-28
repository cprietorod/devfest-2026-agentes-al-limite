# Goldfish Review Report

**Target:** `/Users/cprieto/Develop/GDE/docs/designs/agentes-al-limite-devfest-2026.md` (`Lines 1-265`, everything before "## Detailed Implementation Plan")

Standards applied: `feature-spec-standard` (egm-design, egm-structural); egm-style had no standard. The three author-resolved contradictions (live run with real Gemini and no script; no amount/account policy; Flash/Pro routing shown only as a policy) were excluded from all reviewers' findings. Context files (`design_validation.md`, `concepts_brief.md`, `brainstorm_context.md`) were treated as background, not ground truth.

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-design` | completed |
| `egm-structural` | completed |
| `egm-style` | completed |

## Severity Summary

| Severity | Count |
| --- | --- |
| Blocker | 1 |
| Major | 16 |
| Nit | 14 |

Findings reported by more than one reviewer were merged. The `Reviewer Lens` field lists every reviewer that raised the point. Severities follow the highest rating given by any reviewer, except where noted.

## Prioritized Findings (Blockers -> Major -> Nits)

### The USD 5 hard limit has no confirmed defense against a cross-agent runaway loop - Severity: Blocker
* **Reviewer Lens:** `egm-design` (related: `egm-style` M12)
* **Affected Scope:** `Lines 40, 138, 139, 143, 157, 262` (G7, Technical Plan components 2-3 and 6, Failure conditions, NFR)
* **Discrepancy Description**: Scenario S1 is an unbounded loop run live and unscripted in vulnerable mode, and the USD 5 ceiling is the project's only hard constraint. Each layer of defense fails on inspection:
  * The per-process cap (`HARD_MAX_LLM_CALLS` / `RunConfig(max_llm_calls)`, `GovernancePlugin` budget) is per process and per invocation (line 138 admits there is no global chain cap). With A2A, each hop likely starts a new invocation in the receiving service, so the counter may reset on every hop.
  * The only cross-hop counter (`handoff_count`, line 139) exists only under `GOVERNANCE_ENABLED`. In vulnerable mode, which is the mode that shows the loop, nothing counts hops.
  * The 60 s cap and the on-disk spend ledger (line 143) depend on events the client receives. After a disconnect they cannot see server-side work (the document's own fact 6, line 28). In CUJ 4, the replay key does not stop the live cloud session.
  * Spend caps are per service or per project, and not confirmed for Agent Runtime (line 66). Gemini API, Agent Platform and Cloud Run would each need a cap, so the aggregate bound is not USD 5. They are also not instantaneous and, once tripped, can kill the live demo.
  * The kill switch is manual, and it is unproven that deleting an agent stops in-flight work (line 66).
* **Rationale & Recommendation**: The hard constraint rests on unmeasured T-0 behavior, and the cap that fires may be the wrong one. Add an always-on hop cap (for example `HARD_MAX_HANDOFFS`) carried in `request_metadata` and independent of both flags. Make a T-0 acceptance test: a deliberately looping deployed pair must be stopped in the cloud by an in-agent mechanism, with real cost measured, before any vulnerable S1 run. State the worst case once (for example, N services x per-session cap) and how per-service spend caps are split so their sum is at most USD 5. Have the replay key also trigger the kill switch. Do not proceed to implementation until this is resolved.

### No Risks & Mitigations section - Severity: Major
* **Reviewer Lens:** `egm-structural` (supported by `egm-design`)
* **Affected Scope:** whole document, mainly `Lines 57-68, 149-158, 259-264`
* **Discrepancy Description**: The standard requires a Risks & Mitigations / Risks & Limits area. Risk material is scattered across "Condiciones de falla" (four bullets), Open Questions, the T-0 fallback branch and the NFRs, with no risk-to-mitigation mapping. Real risks appear only as open questions with no fallback:
  * Org policy `disableAccessPolicyBindings` may need an org admin (65).
  * `ENFORCED` mode cutting platform calls with 498/403 (65).
  * IAM propagation of "unos minutos" against a talk slot (61).
  * A2A is Preview (62).
  * Spend cap may not cover Agent Runtime and needs Billing Admin (66).
  * Behavior on client close is unknown (63).
  * Agent Runtime quotas (60 A2A POST/min, 90 streamQuery/min), Gateway region constraints and the 15 min streamQuery maximum appear in `design_validation.md` but not in the design.
  * The per-process-only cap (138) is not listed as a risk.
  * Security discussion is limited to repo secrets (261). Callbacks enforcing policy inside the trust boundary of the agent being attacked (the reason Alternative E was rejected), flags forwarded in client-controlled `request_metadata`, and the live prompt-injection demo are not discussed.
* **Rationale & Recommendation**: Add an H2 "Risks & Mitigations" as a table (risk, trigger, impact, mitigation or fallback, T-0 check that resolves it). Move the failure conditions into it and point Open Questions at it.

### S1 loop is not specified in the chosen topology - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-structural`, `egm-style`
* **Affected Scope:** `Lines 112-132 (diagram), 136, 139, 140`
* **Discrepancy Description**: The diagram and component 1 show a linear chain (triage -> research -> validator), while component 1 says triage derives to either agent. A delegation loop needs a back edge, which is neither drawn nor described. With `RemoteA2aAgent` and Agent Registry, a cycle implies a circular deployment dependency. Line 140 says triage and research use `disallow_transfer_to_parent` / `disallow_transfer_to_peers` "cuando aplique". Those options are loop prevention, so if deploy-time they prevent S1 in vulnerable mode. If per-run, no mechanism is given. Their behavior with remote sub-agents is unverified. A hop that drops `governance_enabled` fails open, and no fail-closed default is stated. "Supera `max_handoffs=3`" is ambiguous about the third or fourth hop. The return flow and multiple Gateway egress paths are not drawn.
* **Rationale & Recommendation**: Draw the real transfer graph, state how the cycle is created and deployed, say in which mode and for which agents the `disallow_*` options apply, define fail-closed behavior, and add a loop-induction check to T-0.

### T-0 fallback does not match the claim "las demás piezas no cambian" - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-structural`, `egm-style` (M2, M11)
* **Affected Scope:** `Lines 13, 15, 62, 149-151, 160-169`
* **Discrepancy Description**: The branch covers both "Gateway/Identity unusable" and "agents not deployable in time", yet line 151 says nothing else changes. If agents run locally, there is no A2A transport or `request_metadata`, no cloud runaway or orphaned work (fact 6, line 28), telemetry comes from local spans, and `handoff_count` moves to session state. The provenance table (162-169) marks the cap and budget "Igual" and has no rows for A2A handoff, tool hosting, spend cap or replay. Partial failures are not covered: A2A fails but Identity works, org policy blocks Gateway binding, Gateway returns 498, stream lacks `usage_metadata`. There is no T-0 deadline or numeric go/no-go thresholds (propagation time, per-session cost, proportion of runs that produce the failure) in a 10-day window. The Overview (13, 15) presents the real services as settled, while only G10 carries "si T-0 lo confirma".
* **Rationale & Recommendation**: Replace the single branch with a decision table by T-0 outcome (Gateway/Identity fails; deploy or A2A fails; stream lacks `usage_metadata`), each with thresholds, a date, what changes and the resulting provenance label. Add the conditional "si T-0 lo confirma" to the Overview.

### Dev loop is incompatible with redeploy, rebind and recording invalidation - Severity: Major
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** `Lines 26, 136, 138, 141`
* **Discrepancy Description**: A redeploy gives a new principal, and IAM bindings are not inherited (141). Environment constants such as `ADK_MAX_LLM_CALLS` also require a redeploy (138). IAM changes take "unos minutos". Every prompt tweak needed to make real Gemini loop or follow the injection costs a deploy, a rebind and a propagation wait. The 6 h estimate predates deployment. Any change after recording invalidates the REAL recordings.
* **Rationale & Recommendation**: Tune prompts locally with ADK and deploy only against a frozen prompt set. Record a deployment version in `manifest.json`. Freeze agent code before final recordings. Re-estimate the effort.

### The "real unscripted failure" premise has no measured gate and no budget allocation - Severity: Major
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** `Lines 36, 39, 59, 67, 143, 156`
* **Discrepancy Description**: Nothing in T-0 measures how often the chosen cheap model, with the chosen prompts, loops or follows the injection. G6 asks for a rate "sobre N" without defining N. Live runs share the USD 5 with T-0, recordings (S1 and S2, vulnerable and secure), observed-rate runs, 20-case evals and the 80-session ablation, with no breakdown and no talk-day reserve. The pre-run check against USD 5 (143) can itself block the live demo if rehearsals spent the money. Agent Compute, Gateway egress charges (from 2026-07-13), Cloud Run and Trace are unpriced.
* **Rationale & Recommendation**: Add a budget table with a reserved talk-day amount, state N and a minimum go/no-go rate, and say what happens if the rate is low. If the vulnerable prompt is engineered to comply, declare it to the audience, consistent with the document's honesty principle.

### Alternatives Rule: rejection rationales state process history, not trade-offs - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-design`, `egm-style` (M10)
* **Affected Scope:** `Lines 177, 183, 189, 195, 201, 207, 213, 219, 225, 231, 237, 243, 249, 255`
* **Discrepancy Description**: Nearly every "Reason for Rejection" opens with "Rejected by author" and then states a preference or chronology ("se prefirió", "se eligió primero... luego se reemplazó", "decisión 4 del brief, que el autor invirtió en esta sesión").
  * Alternatives A, E, F, G and N state preference or process only.
  * D (195) is the most consequential: it trades stage determinism against live non-determinism and the risk that the audience sees no failure, and the Cons never mention that risk.
  * J's reason is "al elegir Solo Gateway real" (231), and its text "cerraría" overclaims against its own Cons.
  * I (225) is circular ("no son tres agentes con tres identidades").
  * E variants (JWT signed locally, ports and adapters `GatewayPort`/`IdentityPort`, 201) and F variants ("Gateway real y proceso propio", "Real solo en el Acto 2b", 207) are dismissed with "tampoco fueron elegidas" and no pros, cons or reason.
  * Costs or time are given only for E, F and G.
  * "The brief", "el handoff" and "sección 7 del handoff" are unresolvable for a fresh reader.
* **Rationale & Recommendation**: Rewrite each rationale as one technical or scope trade-off (for example F: "adds 1-2 h and a second layer to explain, while the real Gateway already provides the trust boundary"). For D, state the cost-certainty versus no-failure-on-stage comparison. Remove session-history phrasing. Give each variant a line of cons or drop it. Give cost or time per alternative where known.

### Key architectural choices lack an Alternatives entry - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-design`
* **Affected Scope:** `Lines 62, 136, 140, 142, 171-255`
* **Discrepancy Description**: The riskiest, least-verified choice, remote A2A handoff between three separately deployed Preview agents, appears only as an Open Question (62). Missing alternatives:
  * One deployed agent with in-process `sub_agents`, plus identity separation for the tool call only.
  * Two pre-bound `research_agent` deployments (with and without the binding), selected by the client, which avoids minutes of IAM propagation. Alt K (two servers) is not the same.
  * Flags at deploy time instead of per-run metadata (140).
  * A shared counter or ledger store (for example Firestore) for a real global cap.
  * Cloud Run MCP versus other tool hosting (142).
  * Local-only agents calling the Gateway.
  Alt I scopes the question to agent count, not handoff transport.
* **Rationale & Recommendation**: Add alternatives, at least for handoff transport or fewer deployed agents and for the global-cap mechanism, each with a concrete rejection reason tied to the T-0 fallback.

### Telemetry "single source of events" is not yet a viable data path - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style` (M4, M15)
* **Affected Scope:** `Lines 64, 108, 143-145, 158, 169`
* **Discrepancy Description**: Principle 3 says OTel spans are the single source, yet the client synthesizes spans from stream events (143), deployed-agent spans go separately to Cloud Trace (144), and line 158 adds a Cloud Trace read path. The stream is documented with `author`, `content` and `id` only. Cost, `security.policy_status` and hop information must be derived or emitted by agents as custom events, and line 64 says `usage_metadata` is not confirmed. Lines 143-144 nevertheless assert it. The taxímetro, the Act 1 centerpiece, has only Cloud Trace (not live) as a fallback (158), and no custom-event schema is specified. Gateway 403 versus 498 is not mapped to a status. A Gateway block caused by a platform host missing from the allow-list (65) would look identical to the demo's scope block. `LlmCallsLimitExceededError` termination has no status.
* **Rationale & Recommendation**: Reword the principle as "single source on the client (local spans derived from the response)", with Cloud Trace as a separate export. Define the custom event schema agents emit. Add T-0 pass criteria for the live cost channel. Make audit entries identify policy and tool name. Add a status for hard-cap termination.

### Evaluation validity and metric definitions - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style` (M13)
* **Affected Scope:** `Lines 33, 35, 39, 53, 88, 100, 147`
* **Discrepancy Description**:
  * "Neutralizadas x/8" counts model refusals as policy wins unless separated. The baseline proposed separating "bloqueado por política" from "rechazado por el modelo", and the design dropped that.
  * It also includes the two confused-deputy cases the design says are not neutralized (88), so it can never reach 8/8.
  * The savings headline comes from one measured cell, and n=1 is not declared.
  * "Bucles contenidos x/6" tests the mechanism that enforces it, which is circular.
  * CUJ 3 pre-asserts the confused-deputy cells "aparecen como no neutralizadas", contradicting G6 (measure first).
  * "Tasa observada", "tickets legítimos resueltos" and N are undefined.
  * "Menos de 10 minutos" (G2, CUJ 5) does not say what is timed (clone-to-running, install, or replay duration).
  * Whether the 20 cases use user simulation is not stated (147).
* **Rationale & Recommendation**: Split policy blocks from model refusals in `results.json`, report the 6 regular and 2 limitation cases separately, define each count in one line, state n for every figure, and rephrase CUJ 3 as "reports the measured result". Define what the 10 minutes covers.

### "finance:write scope" names a mechanism the design does not use - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style` (M5)
* **Affected Scope:** `Lines 13, 41, 128, 141`
* **Discrepancy Description**: The mechanism in the Technical Plan is an IAM egress DENY rule on the tool name `approve_refund` for the `research_agent` principal. There is no OAuth-style scope or token claim, and the diagram's "403 si no hay scope" does not match a DENY that fires when the rule exists. Gateway egress is deny-by-default, so a one-tool DENY can read as the staged "just do not register the tool" criticism raised about scenario B, and "ZERO_TRUST" overstates a single DENY.
* **Rationale & Recommendation**: Define "scope" as shorthand for "permiso sobre `approve_refund`" or replace it with the real mechanism, and use one name throughout. Address the theater criticism explicitly, for example by explaining why DENY (not absence of ALLOW) is used.

### ZERO_TRUST_ENABLED is called a flag but is an IAM binding state, and CUJ 2 is inconsistent about it - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-style` (M6, M7), `egm-design`
* **Affected Scope:** `Lines 37, 61, 80-82, 139-143, 183`
* **Discrepancy Description**: Line 140 says flags are passed per run and toggled live without redeploy. Line 141 says ZERO_TRUST is a DENY rule that takes minutes to propagate. The CLI defines only `--vulnerable`, `--secure` ("ambas encendidas") and `--replay` (143). The partial states for Acts 2a/2b and the 2x2 ablation (G4) have no CLI definition. Line 81 says the DENY is added before 2a, but also that the presenter "activa ZERO_TRUST_ENABLED (Acto 2b)", and the 2a Given ("apagado") then no longer holds. Line 81 says 2a repeats S1 only, but line 82 says "la inyección todavía pasa" in 2a, though S2 is not run there. No pre-flight probe confirms the policy state before an act, so a flapping policy would run the act in the wrong mode.
* **Rationale & Recommendation**: Make GOVERNANCE_ENABLED a per-run flag and ZERO_TRUST_ENABLED an environment state set by the operator. Say whether `--secure` asserts or only records it, and how the four ablation states are sequenced. Fix the CUJ 2 timeline: which scenario runs in each step and which state shows the injection passing. Add a probe call before each act.

### Status, badge and label vocabularies are undefined - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-style` (M8), `egm-design`
* **Affected Scope:** `Lines 30, 34, 38, 82, 144-147, 162-169`
* **Discrepancy Description**: Event origin is `live`/`recorded`/`mock`, and the badge is REAL/SIMULADO/REPLAY, with the mapping only implied. `BLOCKED_BY_GATEWAY` and `IDENTITY_VIOLATION` are both listed (144), while CUJ 2 uses the second for the Gateway 403, and which component sets which is not stated. "Simulación" carries four meanings (Gen AI Evaluation user simulation, the local `run_simulation.py`, the SIMULADO label, and the nonexistent "Agent Simulation" service), so a SIMULADO badge on Act 3 is ambiguous. `BLOCKED_BY_BUDGET` (139) versus the hard cap has no named status.
* **Rationale & Recommendation**: Add one mapping table (origin to badge, status to producing component and trigger) and a glossary line for the term "simulación".

### Preview/GA status and unverified behavior are stated as settled - Severity: Major
* **Reviewer Lens:** `egm-style` (M1, M3, M4)
* **Affected Scope:** `Lines 23, 28, 41, 43, 60, 63, 65, 82, 128, 136, 141, 142, 166`
* **Discrepancy Description**: Line 23 says Agent Identity and Agent Gateway "existen y son GA", but line 60 says "preview", and line 65 and `design_validation.md` §2.4 say `agentidentity.googleapis.com` is Preview, A2A is Preview and Cloud Run with Gateway is Limited Preview (the design relies on the latter at 142, "accesible solo a través del Gateway"). Line 65 says "Preview o Limited Preview" without assigning each feature. Problem item 6 (28) states as fact that a cloud loop does not stop on client close, while line 63 says the behavior is undocumented. The "403" is committed to in lines 43, 82, 128, 141 and 166, while line 141 itself and line 65 mention a documented 498.
* **Rationale & Recommendation**: Replace "GA" with a per-component status matching the evidence, and mark Cloud Run plus Gateway as Limited Preview and unconfirmed. Reword item 6 as "puede no detenerse; la documentación no lo cubre". Write "403 (o 498; T-0 lo confirma)" everywhere.

### `kill_switch.py` and the cost-cut ladder have no component entry and are restated four times - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-style` (M12)
* **Affected Scope:** `Lines 40, 66, 136-147, 157, 262`
* **Discrepancy Description**: `scripts/kill_switch.py` is cited in G7, Failure conditions and NFR but is not among the nine components or in the topology. What it does (delete agents, disable a service, revoke IAM) is not stated, and line 66 notes that it is unknown whether deleting an agent stops in-flight work. The spend-cap / alert / quota / kill-switch layering is repeated in four places with differing wording, and line 40 and line 262 claim a "tope duro" more strongly than line 138 supports.
* **Rationale & Recommendation**: Add one component or risk entry for the cost-cut ladder with a stated worst case, and reduce the other mentions to one-line pointers.

### Undefined terms and unlinked references - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-style` (M9, M17, M18)
* **Affected Scope:** `Lines 11, 23-25, 34, 43, 59-68, 81, 136, 139, 144, 181, 195, 223`
* **Discrepancy Description**:
  * "T-0" is used at line 23 and characterized only in G1 (34), with no link to `docs/t0-results.md`. G1 gives 30-45 min, while the Open Questions add three agent deployments, IAM measurement, A2A viability, stream field check, client-close test, quota search, spend-cap coverage and an org-policy toggle, which is well beyond a smoke test.
  * "Acto 2a/2b" is used in G4 and G10 before CUJ 2 (81), and the Overview does not describe the split.
  * "El handoff" (24, 25, 144, 181, 223) refers to an unintroduced source document, while "handoff remoto" and the span `agent.handoff` mean agent-to-agent delegation.
  * "El brief" and "decisión 4 del brief" (195) are undefined.
  * "El 90 % del título" (24), "servicios del título" (23) and the edit at line 68 refer to the abstract, but the title at line 11 contains neither.
  * `design_validation.md` is linked at line 23 but cited as plain code at line 66.
  * "Taxímetro" (13) and "waterfall" (144) are undefined.
* **Rationale & Recommendation**: Add a short glossary or inline definitions at first use. Link or restate the brief and handoff content the design needs. Say "abstract" where that is meant. Keep one numbered list of T-0 checks, each with a pass criterion, and re-estimate or relabel the duration.

### G3 failover triggers are not observable - Severity: Major
* **Reviewer Lens:** `egm-style` (M14)
* **Affected Scope:** `Lines 36, 76, 93-94`
* **Discrepancy Description**: "El primer paso tarda más de 5 segundos" does not say what the first step is (first dashboard event or first model token), and "el modelo no produce el fallo" has no observable criterion or time, so the presenter has no on-stage decision rule. A cold start of Agent Runtime could fire the 5 s fallback, and it is not stated whether the switch is automatic or manual. CUJ 1's "Then" (76) asserts the S2 audit entry unconditionally despite the run being unscripted.
* **Rationale & Recommendation**: Use observable triggers, for example "no event reaches the dashboard in 5 s" and "no `approve_refund` call with `ATTACKER-999` in N s". Add a warm-up step, say whether the switch is automatic, and qualify CUJ 1 with "si el modelo sigue la inyección".

### Overly dense components and Open Questions that mix decisions with questions - Severity: Nit
* **Reviewer Lens:** `egm-structural`, `egm-style`
* **Affected Scope:** `Lines 19, 57-68, 141, 144`
* **Discrepancy Description**: Components 3 and 6 (141, 144) run 150-330 words with unrelated facts (IAM principal format, Gateway behavior, `maybe_set_otel_providers`, `OTelHooks`, toggling). Open Questions 61 and 66 record resolved decisions ("El autor eligió..."), and 68 is a to-do. Open Questions sit before the CUJs and Technical Plan they reference. Line 66 is about 250 words. Repeated facts: Gateway/A2A Preview and 403/498 (65, 136, 141), "Agent Simulation no existe" (23, 68, 147), concurrency 3-4 (147, 263), and the fallback ladder (36, 93-94, 155-156, 264).
* **Rationale & Recommendation**: Use sub-bullets, move implementation details to the plan, move decided items to the Technical Plan, split line 66 into "Decidido" and "Pendiente de T-0", and give each open question an owner or resolution step (68 needs an owner and a date; the talk is 28 Nov).

### Traceability gaps between goals, CUJs and non-goals - Severity: Nit
* **Reviewer Lens:** `egm-structural`
* **Affected Scope:** `Lines 32-55, 70-100`
* **Discrepancy Description**: Goals have IDs G1-G10, while CUJs and Non-Goals do not, and no CUJ references a goal. G7 (cost cuts and kill switch), G9, the G10 fallback (a simulated 2b) and the G4 2x2 ablation have no CUJ. Non-Goals carry no rationale.
* **Rationale & Recommendation**: Add goal references to CUJs, a CUJ for the budget-cut emergency and one for the T-0-fails (SIMULADO) path, and one-line rationales for Non-Goals.

### Security hygiene gaps - Severity: Nit
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** `Lines 65, 141, 142, 155, 261`
* **Discrepancy Description**: If the Cloud Run MCP service is publicly invokable (Gateway integration is Limited Preview), it is an unauthenticated URL that could leak through the public repo and add billing risk. Recordings and manifests contain principals with org and project numbers (141), and the scrubbing step (261) has no automated check. Venue failure modes lose expired ADC credentials and 429 on stage (155 covers only no network).
* **Rationale & Recommendation**: State the MCP auth requirement (private ingress or IAM) and verify at T-0. Add a pre-commit scan for identifiers. Add expired credentials and 429 to the failure conditions. Raise to Major if the MCP service cannot be made private at T-0.

### Non-goal on figures conflicts with the live taxímetro - Severity: Nit
* **Reviewer Lens:** `egm-design`, `egm-style`
* **Affected Scope:** `Lines 53, 143`
* **Discrepancy Description**: The non-goal forbids "cualquier cifra que no salga de un archivo grabado", but the live taxímetro shows an unrecorded estimate. Line 143 says defaults for the ceiling "se ajustan después de T-0", which conflicts with a fixed USD 5 ceiling (what T-0 adjusts is `HARD_MAX_*`).
* **Rationale & Recommendation**: Scope the non-goal to headline and summary figures, and reword line 143.

### Naming drift for the same control - Severity: Nit
* **Reviewer Lens:** `egm-structural`, `egm-style`
* **Affected Scope:** `Lines 138, 262`
* **Discrepancy Description**: `HARD_MAX_USD` (138) versus `HARD_MAX_USD_PER_SESSION` (262). Line 138 also names `RunConfig(max_llm_calls)` and `ADK_MAX_LLM_CALLS` together without saying the env var is the deployed form.
* **Rationale & Recommendation**: Align the names and clarify the relation between the env var and `RunConfig`.

### Topology diagram issues - Severity: Nit
* **Reviewer Lens:** `egm-structural`, `egm-style`
* **Affected Scope:** `Lines 112-132`
* **Discrepancy Description**: Beyond the missing back edge (see the S1 finding), line 127 appears one column wider than its neighbors, so the right border is misaligned (hand-counted, hedged). The return stream to the laptop and the callback/IAM interplay are not shown.
* **Rationale & Recommendation**: Fix the border and add the return flow.

### Replay path layout mismatch - Severity: Nit
* **Reviewer Lens:** `egm-structural`, `egm-style`
* **Affected Scope:** `Lines 86, 144, 146`
* **Discrepancy Description**: Telemetry writes `recordings/<run_id>/events.jsonl` (144), replay reads `recordings/act{1,2,3}/events.jsonl` plus `manifest.json` (146), and CUJ 3 adds `results.json` (86). How a run id maps to an act directory is unspecified, and it is unclear whether 2a and 2b have separate recordings.
* **Rationale & Recommendation**: Give one directory convention.

### Defensive caveats to drop or relocate - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `Lines 67, 141, 262`
* **Discrepancy Description**: Line 262 ("La facturación por umbral... cambia cuándo se cobra, no cuánto se puede gastar") and line 67 ("las corridas del modo vulnerable también gastan") name no reader decision. Line 141 ("Un redespliegue da un principal nuevo y los permisos IAM no se heredan") governs when to redeploy. Lines 63, 64, 65, 66 and the "cálculo propio, sin precios verificados" in 67 are tied to T-0 checks and should stay.
* **Rationale & Recommendation**: Drop 262 and 67's truism, and relocate 141's caveat to the deploy step.

### Unmeasurable or unanchored wording - Severity: Nit
* **Reviewer Lens:** `egm-style`
* **Affected Scope:** `Lines 19, 145, 164, 175-176, 187, 193, 206, 229, 248`
* **Discrepancy Description**:
  * Line 19: "Una audiencia técnica... Lo que no ve" is an unmeasurable generalization, and "La charla quiere mostrar" personifies the talk.
  * Line 145: "y no con USD 0.50 por segundo" refers to a baseline value never introduced.
  * Line 164: "Gemini real (el más barato)" names no model and uses a moving superlative.
  * Alternatives: "se ve bien en un proyector" (A), "ataque más realista" (C), "costo... casi cero" (D), "1 a 2 horas más" (F). J's "cerraría" overclaims. M says "borrar recursos de forma irrecuperable", while line 66 says the pattern unbinds billing and disables services.
* **Rationale & Recommendation**: Rephrase or drop, name the model or the selection criterion after T-0, and align M's wording with line 66.

### Alternative H compares only the downsides of the rejected option - Severity: Nit
* **Reviewer Lens:** `egm-structural`
* **Affected Scope:** `Lines 219, 158`
* **Discrepancy Description**: The rationale never states what is lost by choosing spans (for example the Cloud Trace export latency noted at 158).
* **Rationale & Recommendation**: Add the cost of the chosen path for a balanced rationale.

### Heading names and section order depart from the standard - Severity: Nit
* **Reviewer Lens:** `egm-structural`
* **Affected Scope:** `Lines 17-30, 102, 259`
* **Discrepancy Description**: "The Problem" and "Technical Plan (Architecture)" map to "Problem Statement" and "Proposed Architecture". This is acceptable but non-canonical. The Problem section mixes problem statement with constraints and the proposed solution (30). Non-Functional Requirements sit after Alternatives, outside the standard's order. Horizontal rules appear only at lines 7 and 257. Alternatives use English labels (Pros/Cons/Reason for Rejection, Given/When/Then) in an otherwise Spanish body.
* **Rationale & Recommendation**: Consider moving the solution framing to the Overview, use rules consistently or not at all, and keep English labels only if the template requires them.

### Miscellaneous small items - Severity: Nit
* **Reviewer Lens:** `egm-design`, `egm-style`
* **Affected Scope:** `Lines 35, 47, 99-100`
* **Discrepancy Description**: "Sin credenciales ni red" in under 10 minutes (G2/CUJ 5) does not say whether dependency installation counts, and install needs network. The dashboard rejection (Alternative on line 47) compares only layout, not performance or time. G2's agenda assumes about 27 minutes of content.
* **Rationale & Recommendation**: State what is excluded from the 10 minutes, and add a time trade-off to the TUI-versus-dashboard comparison.
