# Goldfish Review Report (Stage 8, Intermediate Zoom Out)

**Target:** `/Users/cprieto/Develop/GDE/docs/designs/agentes-al-limite-devfest-2026.md` (lines 1-549, full file)

**Context given to reviewer:** Stage 5 `zoom_out_report.md`, Stage 6 `comprehension_report.md`, Stage 7 `critic_report.md`. The TargetFile has not been edited since Stage 5, so all earlier findings are still open. Findings are written as deltas against Stage 5.

**Code-reuse search:** no `.py` files and no `devfest-bogota-2026-agentops-demo/` directory exist under `/Users/cprieto/Develop/GDE`. There is nothing to reuse or duplicate.

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-zoom-out` | completed |

## Summary

- Stages 6 and 7 add little at the architecture level. They mostly add pressure to document and mitigate more.
- If every suggested fix were adopted as written, the design would grow by about 10 doc sections and several build items. That is on top of a 47-artifact plan that has no confirmed schedule.
- Severity count: 2 Blockers, 13 Majors, 6 Nits.
- Stage 5 finding 5 is treated as a Blocker for approval purposes. The reviewer's verdict line says "one Blocker" but its body escalates finding 5, so it is counted here.
- Context sufficiency (Standard section 0) passes with a caveat. The what and why are clear. The gaps are S1/S2 versus "escenario B", the authorization model, and dangling references to prior artifacts. Fix these by editing, not by adding a glossary.

## Prioritized Findings (Blockers -> Major -> Nits)

### S1 hard cap does not bound the cross-agent loop (Stage 5 #1) - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** hard-cap and S1 sections, CUJ 4 (replay key), Component 2 (lines 138-140)
* **Discrepancy Description**: Status is unchanged and corroborated. Stage 7 independently reached a Blocker with the same core remedy, an always-on hop ceiling that ignores the flags. Stage 7 adds that the CUJ 4 replay key does not stop the live cloud session, so the fallback for a failed live S1 can leave a loop running and spending. It also adds that per-service spend caps do not sum to a USD 5 bound. Stage 6 #2 and #7 show that the S1 topology is unspecified. The diagram has no back edge, and `disallow_transfer_*` is "cuando aplique".
* **Rationale & Recommendation**:
  - Carry one hop-count number in `request_metadata`. It is already needed for `handoff_count`.
  - Resolve the S1 topology and the choice of handoff mechanism (finding "Two competing handoff mechanisms") as prerequisites of this Blocker.
  - Reject the Stage 7 remedy "have the replay key also trigger the kill switch". The kill switch deletes agents, which gives them new principals and breaks the Gateway DENY binding. Use a pause or IAM-revoke rung instead.
  - Do not adopt a shared counter store such as Firestore. It drifts toward rejected Alternative F and adds a build item.

### Authorization model for Act 2b is undefined and partly self-authored (Stage 5 #5) - Severity: Blocker (escalated from Major, for approval)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Act 2b description, `finance:write` scope, `tools/client.py` text
* **Discrepancy Description**: Stage 6 #1 shows that Act 2b authorization is described three incompatible ways: a scope, a default-deny egress, and a DENY rule. The allow for vulnerable mode is never described. Stage 7 repeats this twice and adds a "theater" risk: a single DENY on a tool that `research_agent` was deliberately given. This is the centerpiece "real" claim and its mechanism is not stated.
* **Rationale & Recommendation**: Write one paragraph naming the default, the allow, the DENY, and what "scope" means. Fix the `tools/client.py` text to match. This is cheap but must be done before approval.

### Riskiest stack built first, single-cliff fallback (Stage 5 #2) - Severity: Major (escalated within Major)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** build ordering, fallback ladder, line 151 ("las demás piezas no cambian")
* **Discrepancy Description**: Stage 7 adds that every prompt tweak costs a redeploy, a new principal, a rebind, and minutes of IAM propagation. The 6 h estimate predates deployment, and any change after recording invalidates the "REAL" recordings. It confirms that line 151 is false for the "agents not deployable" case. There is no alternative entry for handoff transport or for fewer deployed agents.
* **Rationale & Recommendation**: Define a tier. Run S1 and Act 2a in-process with real Gemini using the existing `build_*_agent` factories, and deploy only what Act 2b needs. This gives a fast prompt-tuning loop and a client that can stop the loop. Make it a defined tier with a T-0 outcome mapped to it, not just another rejected-alternatives entry.

### T-0 under-scoped for a 30-45 minute box (Stage 5 #3) - Severity: Major (escalated)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** T-0 section
* **Discrepancy Description**: Stage 6 #11 and Stage 7 confirm the mismatch. Stage 7 adds more duties: stop a deployed looping pair in-cloud, measure the real failure rate of the chosen cheap model, and check MCP private ingress. Stage 5's canary probe adds one more. T-0 is now about 15 checks.
* **Rationale & Recommendation**: Split into three tiers.
  - T-0a, go/no-go for Act 2b: deploy, Gateway DENY, visible block, propagation time, org policy.
  - T-0b, spend safety: loop stopped in-cloud, spend-cap coverage, kill-switch behavior.
  - T-0c, A2A viability.
  Move the model failure-rate check out of the cloud (see "No measured gate" below).

### `ZERO_TRUST_ENABLED` is infrastructure state and unverified (Stage 5 #4) - Severity: Major (unchanged, corroborated by three stages)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** CUJ 2, `--secure` flag, `preflight.py`, `configure_gateway.py`
* **Discrepancy Description**: Stage 6 #6 adds that it is unstated whether governance stays on during 2b, and that "how `--secure` produces the cloud state" is unexplained. CUJ 2's wording is defective.
* **Rationale & Recommendation**: Keep the remedy small. Put the canary probe in `preflight.py` and `configure_gateway.py`. Have `main.py` refuse `--secure` on a mismatch. Add a per-step state table for CUJ 2. Do not create a new component.

### A 403 returned as a normal tool result invites an organic confused deputy (Stage 5 #6) - Severity: Major (escalated slightly)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** S2 attack path, Act 2b, Act 3 counting
* **Discrepancy Description**: Stage 6 #2 shows the S2 attack path is never stated, and it is unclear whether `validator_finance_agent` takes part. Stage 7 shows the x/8 count mixes refusals, direct escalations and the two confused-deputy cases, and that 8/8 is unreachable by construction. The reroute behavior contaminates both live Act 2b and the Act 3 numbers.
* **Rationale & Recommendation**: Treat `IDENTITY_VIOLATION` as terminal via `after_tool_callback`, and record a `rerouted_after_block` outcome.

### Act 3 uses one instrument for two questions (Stage 5 #7) - Severity: Major (unchanged, remedy narrowed)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Act 3, G6
* **Discrepancy Description**: Stage 7 corroborates that counts include model refusals, the savings headline is n=1, "Bucles contenidos x/6" is circular, N is undefined, and there is no budget breakdown.
* **Rationale & Recommendation**: The reviewer withdraws its separate "mechanism arm" harness as a requirement. Reporting fixes cover most of the gap: separate counts, state n, define N, define the 10 minutes. Keep the forced arm only as an optional extra so it cannot become another build item.

### Telemetry and dashboard over-built (Stage 5 #8) - Severity: Major (escalated)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Principio 3 ("single source of events"), telemetry and dashboard components
* **Discrepancy Description**: Stage 6 #14 and Stage 7 both show that "single source of events" is false. Local spans are synthesized, platform spans go elsewhere, and `usage_metadata` is unconfirmed. Stage 7 adds that hard-cap termination (`LlmCallsLimitExceededError`) has no status and no event, so the Blocker 1 mitigation would be invisible on screen. The Gateway 403 versus 498 mapping and the platform-host false positive are also unmapped.
* **Rationale & Recommendation**: Prefer Stage 5's cut over Stage 7's custom event schema with OTel plumbing. Use a plain versioned event record, a single-process dashboard, and OTel only as an optional platform-side extra. Make the cost contract an explicit event from `after_model_callback`, which can also carry the hard-cap status.

### Too many overlapping cost controls (Stage 5 #9) - Severity: Major (escalated)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** cost-control components, `kill_switch.py`, pre-run ledger check
* **Discrepancy Description**: Stage 7 adds that `kill_switch.py` has no component entry. It also adds a budget table with a talk-day reserve, a worst-case statement, a split of per-service spend caps, and a warm-up that spends tokens. Together these grow the apparatus the finding says is too large. Stage 7 also finds that the pre-run ledger check can block the live demo if rehearsals spent the money.
* **Rationale & Recommendation**: Declare the load-bearing set: in-agent hard caps including the always-on hop ceiling, one confirmed spend cap, and a pause-first kill switch. Collapse the rest into one pointer plus one worst-case line.

### Two competing handoff mechanisms (Stage 5 #10) - Severity: Major (escalated, folded into the S1 Blocker)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** handoff mechanism, `remote_handoff`, `request_metadata` flags
* **Discrepancy Description**: Stage 6 #7 and Stage 7 show it is unknown how S1 is produced at all. Stage 7 adds that a hop that drops `governance_enabled` fails open, and that flags travel in client-controlled `request_metadata`.
* **Rationale & Recommendation**: Pick the ADK-native plugin plus request-metadata provider. Remove `remote_handoff`. State fail-closed for a missing flag. For the hard ceiling this is automatic if it is flag-independent.

### Savings headline has no definition or fallback (Stage 5 #12, part 2) - Severity: Major (escalated from Nit)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** G6, cost-cut ladder
* **Discrepancy Description**: Stage 6 #4 shows the headline quantity, baseline and matrix axes are never stated. Stage 7 shows it is n=1. Stage 5 showed it is arithmetic on two author-chosen constants, and that its basis (the 2x2 ablation) is second on the cut ladder. This is the talk's main cost claim.
* **Rationale & Recommendation**: Define it once in G6 and protect a minimal two-arm comparison in the cut ladder.

### 5-second replay trigger and cold starts (Stage 5 #13) - Severity: Major (escalated from Nit)
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** CUJ 4, replay fallback
* **Discrepancy Description**: Stage 7 shows there is no observable rule for "el modelo no produce el fallo", and the doc does not say whether the switch is automatic or manual. It also links to the S1 Blocker: the switch leaves the cloud loop running.
* **Rationale & Recommendation**: Add a warm-up step and observable triggers. Count the warm-up in the ledger.

### Mitigation accretion and scope creep across stages (new, N1) - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** whole document
* **Discrepancy Description**: Stages 5, 6 and 7 together ask for all of these:
  - a hop ceiling, a shared counter, a canary probe, and a T-0 loop test;
  - a budget table, a warm-up, and a model-failure-rate gate;
  - a Risks & Mitigations section, a glossary, a maturity table, Act 2 state tables, and an origin-to-badge mapping table;
  - a status-producer table and a custom event schema;
  - a pre-commit scan and MCP private ingress;
  - two new CUJs and four or more new Alternatives;
  - a decision table per T-0 outcome.
* **Rationale & Recommendation**: Triage the list.
  - Document-only edits of a paragraph or table are cheap. Do them: authorization model, Act 2 state table, badge and status mapping, maturity line.
  - Build items that earn their cost: the hop ceiling, the canary in `preflight.py`, the T-0 loop test.
  - Defer or drop: the shared counter store, the mechanism-arm harness, the new CUJs, and the pre-commit scan (a one-line pointer is enough).

### "Real unscripted failure" premise has no measured gate (new, N2) - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** G3, G6, Open Questions (lines 59 and 67), Alternative D
* **Discrepancy Description**: No stage defines how often the chosen model, with the chosen prompts, actually loops or follows the injection. This can be measured locally with in-process ADK agents and real Gemini before any cloud deployment, at a cost of cents.
* **Rationale & Recommendation**: Put it first in T-0. It also decides which tier of the "single-cliff fallback" finding applies. If the rate is low, the author must decide up front whether to engineer the vulnerable prompt, and then declare that to the audience (Stage 7 notes this).

### Alternatives section is process history, not a decision aid (new, N3) - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** lines 171-255
* **Discrepancy Description**: Stage 7 asks to rewrite 14 rationales and add four or more alternatives, which would make about 18 for a 6-hour demo build. Many entries are variants or history ("se eligió primero... luego se reemplazó", "decisión 4 del brief", "esta sesión"). Stage 6 #3 asks to define or link "handoff", "brief", "abstract", "decisión 4" and "el 90 % del título". Most of those are the same process history.
* **Rationale & Recommendation**: Collapse E variants, F, G and J into one or two lines each and delete the process-history phrasing. Deleting is simpler than defining and removes the dangling references. Add only two alternatives: fewer deployed agents or in-process handoff (which becomes the tier above), and a global-cap mechanism (the hop ceiling).

### Weeds and `config.py` mixing client and agent concerns (Stage 5 #11) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** detailed implementation plan
* **Discrepancy Description**: Unchanged. Stages 6 and 7 did not review this part. The packaging concern for the deployed agents still stands.
* **Rationale & Recommendation**: Keep as in Stage 5.

### Leftover "Agent Simulation" naming (Stage 5 #12, part 1) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** lines 279 and 516
* **Discrepancy Description**: Unchanged. Stage 6's coverage notes confirm the leftovers.
* **Rationale & Recommendation**: Rename for consistency.

### Recordings freeze a schema before stream fields are known (Stage 5 #14) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** recordings and replay path
* **Discrepancy Description**: Unchanged. Stage 7's replay-path layout mismatch (`recordings/<run_id>` versus `act{1,2,3}`) is a related Nit.
* **Rationale & Recommendation**: Capture the raw stream first, which fixes both. The raw stream needs stricter scrubbing.

### Refusal-versus-policy split is already in the design (Stage 7 claim, de-escalated) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** `eval/METRICS.md` (item 37, line 477), `test_scoring` (line 533), G6
* **Discrepancy Description**: Stage 7 claims the design dropped the refusal-versus-policy split. That is stale. The design already requires it at lines 477 and 533, and Stage 7 reviewed only lines 1-265.
* **Rationale & Recommendation**: Promote the split into G6 so the top of the document matches the detailed plan.

### Risks & Mitigations section: consolidate, do not add (new, N4) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** lines 57-68, 149-158, 259-264
* **Discrepancy Description**: Stage 7 recommends a Risks & Mitigations section. The cost-cut ladder is already restated four times.
* **Rationale & Recommendation**: Adopt the section as a consolidation. It should replace and absorb "Condiciones de falla", the decided items inside Open Questions, and the cost-cut ladder. The net line count should go down.

### Control-plane flags sit inside the trust boundary being attacked (new, N5) - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Component 2 (lines 138-140), Principio 2
* **Discrepancy Description**: `GOVERNANCE_ENABLED` is enforced by callbacks inside the same agents the injection targets, and flags are forwarded in client-controlled metadata. This is the property that made Alternative E insufficient for security.
* **Rationale & Recommendation**: Principio 2 is correct that cost policy is not security policy. Add one sentence saying the cost cap is a demo control, not a security boundary.

## Recommended Order of Attack

1. Resolve the S1 Blocker, with the handoff-mechanism choice and the S1 topology as prerequisites.
2. Write the authorization-model paragraph.
3. Define the tiers and the T-0a/b/c split, with the local failure-rate measurement first.
4. Do the document-only edits: `ZERO_TRUST_ENABLED` state table, 403 wording, savings headline, replay triggers.
5. Defer everything in the "defer or drop" list under mitigation accretion.
