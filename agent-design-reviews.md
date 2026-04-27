# Agent Design Reviews (Consolidated)

Purpose: Keep all review feedback separate from the main design file so the architecture source of truth stays stable.

## Review 1: Principal Architecture Critique

### Critical findings
1. HAR mock paradox in verification:
- S6 replays HAR captured from broken behavior.
- If fix changes request shape/payload, HAR may not contain the corrected call.
- Verification can fail repeatedly even when fix is valid.

2. Missing clean rollback boundary between retries:
- If retries stack edits without resetting workspace state, code can drift between attempts.

3. Prod vs local runtime mismatch:
- S3 identifies minified-prod anchors, S6 runs local dev server.
- Runtime structures can differ enough to reduce breakpoint fidelity.

### High findings
1. Auth/session blind spot:
- Fresh profile each run can block reproduction for SSO/MFA/login-gated flows.

2. 5xx classification risk:
- Treating 5xx as environmental-only can miss frontend payload bugs that trigger server errors.

3. Dev command inference fragility:
- package.json inference may fail in monorepos, env-heavy repos, or containerized setups.

### Feasibility risks
1. Full LLM chunk analysis on large minified bundles is costly/slow at scale.
- Suggested direction: deterministic static extraction in Phase 0, LLM for semantic mapping.

2. Dynamic route inference from limited HAR can overfit.
- Suggested direction: include stronger route contract when available (e.g., API spec/known patterns).

### Guardrail concerns
1. Reproduction success judged only by freeform LLM reasoning can be subjective.
2. Grep-only source mapping can be brittle without deterministic helpers.
3. PR template fill should be schema-constrained to avoid malformed outputs.

---

## Review 2: GPT Production-Grade Assessment

### Recommendation
- No-go for immediate prompt rewrite for production-grade rollout.
- Address minimum reliability checklist first.

### Critical findings
1. LLM outputs act as control-plane inputs without strict deterministic validation boundaries.
2. Verification fidelity too dependent on HAR replay.
3. Reliability envelope under-specified (timeouts, circuit breakers, resumability, idempotency).
4. Security/compliance controls under-defined for high-telemetry artifacts.

### High findings
1. Pass criteria too narrow to one reproduced path (regression risk).
2. Concurrency/durability risks for cache/events/metadata under parallel load.
3. Git workflow needs preflight + transactional safeguards.
4. Early hard-halt policy can increase false negatives on transient failures.
5. Event ordering/replay durability contract needs explicit definition.

### Medium findings
1. Cost/carbon numbers are estimates; should include confidence/labeling.
2. Artifact resolution can mismatch deployed build identity in branch-latest fallback.
3. Analysis-only outputs may be misused unless policy-gated.

### Strengths to keep
1. Clear staged architecture (S1-S11) and sub-agent separability.
2. Canonical schema normalization + required-field gating.
3. Hash-based cache + vector retrieval direction.
4. Retry loop with attempt-history feedback.
5. High-quality failure reporting concept.
6. First-class anomaly/cost telemetry direction.

### Must-fix checklist (production baseline)
1. Define SLOs and per-stage timeout/error budgets.
2. Add deterministic validators for all LLM-generated execution artifacts.
3. Add layered verification gates beyond HAR replay.
4. Implement idempotent run state machine with resumable checkpoints.
5. Add redaction/encryption/retention/RBAC + secure secret handling.
6. Harden concurrency and durability for cache/events/run metadata.
7. Add git preflight checks + transactional safeguards + compensating actions.
8. Add transient-failure rerun policy for non-repro/environment failures.
9. Enforce build-identity matching between analyzed artifacts and runtime evidence.
10. Add policy guardrails and human override paths for monitor/guard/correct modes.

---

## Suggested Usage
- Keep `agent-design-prompt.md` as the decision source of truth.
- Treat this file as independent review input for hardening and implementation planning.
