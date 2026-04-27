# Agent Design Session — Full Context & Decision Log

> **Purpose:** This file is a live checkpoint of the interactive agent design session.
> If the conversation is lost or hits context limits, load this file and continue from the
> `## Current Position` section at the bottom.
>
> **Reference system:** `S<step>.<substep>.<branch>.<point>`
> `[✓]` = confirmed decision | `[Q]` = open question | `[→]` = leads to next question

---

## Background — How This Session Started

The session began with a request to analyze `_SYSTEM_PROMPT` in `agent/bug_executor.py` (lines 113–278) and improve it interactively.

### Problems identified in the existing prompt

A full analysis was done before the Q&A session. Every issue found is listed below, grouped by severity.

---

#### 🔴 Still broken / still drifted

**1. Opening identity sentence — broken grammar + React/Vite hardcoded**
```
...with browser access via MCP tools. and understand the React js code and vite
implementation with ability to understand the react application structure and react
router, react redux structure and state.
```
- Sentence break mid-thought (`tools. and understand`)
- Hardcodes React, Vite, React Router, Redux — contradicts the framework-agnostic goal

**2. PROD BUNDLE MODE step b still said "route-related strings"**
Only useful for navigation bugs. A form validation bug or API mismatch has nothing to do with routes.

**3. ROOT-CAUSE REQUIREMENT mentioned Redux explicitly**
```
For state management bugs: Examine Redux/state slices and action dispatchers.
```
Redux-specific. An app could use Zustand, MobX, Pinia, NgRx, or plain context.

**4. COMMON BUG PATTERNS #1 hints were still navigation-scoped**
```
Find the routes file: list_scripts with a keyword like "route" or "router"
```
Only appropriate for navigation bugs. For a form bug the agent would waste steps hunting route files.

---

#### 🟡 Structural redundancy

**5. CRITICAL WORKFLOW and INVESTIGATION SEQUENCE duplicated each other**
- CRITICAL WORKFLOW steps 4–6: "capture diagnostics → confirm behavior → investigate code"
- INVESTIGATION SEQUENCE steps 1–5: same content with more detail
- The agent reads both but they say the same thing twice with different words

**6. ROOT CAUSE INVESTIGATION STRATEGY and ROOT-CAUSE REQUIREMENT overlap**
- Both say "trace handler → find dependencies → compare values"
- STRATEGY has the how; REQUIREMENT has the must-do list — 70% of content duplicated

**7. INVESTIGATION SEQUENCE step 3 is redundant with DEV MODE steps a–f**
```
3. Trace function calls in the handler...
```
Already covered inside the DEV MODE block above it.

---

#### 🟢 Minor / wording

**8. OUTPUT VALIDITY CHECK navigation rule reads as navigation-only**
```
For navigation bugs, evidence MUST show: (1) what path was requested...
```
Should be generalized — each bug type should have its own evidence requirements.

**9. DEBUG-TOOL STRATEGY lists specific tool names that may not exist on every MCP server**
```
set_breakpoint, get_pause_info, list_call_stack, inspect_scopes...
```
OK because there's an "If tool names differ, adapt" escape hatch — but creates false expectations.

---

### Why the Q&A session was started instead of editing the existing prompt

The analysis revealed that patching the existing prompt would keep producing drift because the **fundamental design decisions** were never made explicitly:
- What is the agent's full lifecycle?
- What types of bugs must it handle?
- What tools does it have?
- What does "done" mean?

Without answers to these questions, any prompt edit would re-introduce app-specific assumptions or missing cases. The decision was to **design from the ground up** via interactive Q&A, capture all decisions here, and then rewrite the prompt once the full design is locked.

---

## Confirmed Decisions — Full Log

---

### S1 — Bug Report Reception

#### S1.1 — How the bug report arrives
**[✓ S1.1]** All three input modes supported:
- `S1.1.B1` File path argument at runtime: `python main.py --bug report.json`
- `S1.1.B2` Posted to agent via HTTP API endpoint
- `S1.1.B3` Piped via stdin or read from a watched folder (event-driven)

All three sources converge to raw JSON before any further processing.

---

#### S1.2 — Reception Layer
**[✓ S1.2]** Reception layer is source-agnostic. All branches (B1/B2/B3) produce one raw JSON object before validation begins.

---

#### S1.3 — Schema Validation & Field Normalization

**[✓ S1.3.1]** Alias mapping is **configurable via external file** (not hardcoded). New aliases can be added without touching agent code.

Canonical field mapping table (starting point — extensible via config):

| Canonical | Known aliases |
|---|---|
| `id` | `key`, `bugid`, `bug_id`, `issue_id`, `ticket` |
| `title` | `summary`, `name`, `subject`, `headline` |
| `start_url` | `url`, `app_url`, `base_url` |
| `steps_to_reproduce` | `steps`, `reproduction_steps`, `repro_steps`, `stepsToReproduce` |
| `issue_step` | `failing_step`, `step_index`, `problem_step`, `issueStep` |
| `expected_behavior` | `expected`, `expected_result`, `expectedBehavior` |
| `actual_behavior` | `actual`, `actual_result`, `actualBehavior`, `observed` |
| `repo_url` | `repository`, `git_url`, `repo`, `source_url`, `repoUrl` |

**Required fields** (hard halt if missing):
- `id`, `title`, `start_url`, `steps_to_reproduce`, `issue_step`, `expected_behavior`, `actual_behavior`, `repo_url`

**Optional fields** (agent proceeds without them, notes absence):
- `description`, `instructions_for_agent`, `environment`, `priority`, `reported_by`
- `source_branch` — used to find latest artifact in Artifactory if `deployment_check_url` absent
- `deployment_check_url` — endpoint that returns current deployed build/bundle ID for exact Artifactory lookup

**[✓ S1.3.2.B1]** All required fields present → proceed to S2  
**[✓ S1.3.2.B2]** Missing required fields → hard halt + structured error listing which canonical fields are absent and which aliases were searched  
**[✓ S1.3.2.B3]** Malformed/unparseable JSON → hard halt, no recovery attempt

---

#### S1.4 — Post-validation canonical object
**[✓ S1.4]** `issue_step` is a **soft hint only** — no bounds validation. Primary failure signals are `expected_behavior`, `actual_behavior`, and the last 1–3 steps of `steps_to_reproduce`. `issue_step` provides context but never gates execution.

Canonical internal object shape:
```json
{
  "id": "...",
  "title": "...",
  "start_url": "...",
  "steps_to_reproduce": ["..."],
  "issue_step": 6,
  "expected_behavior": "...",
  "actual_behavior": "...",
  "repo_url": "...",
  "description": "...",
  "instructions_for_agent": "...",
  "environment": {},
  "priority": "...",
  "reported_by": "..."
}
```

---

### S2 — Reproduction

#### S2.1 — Browser Session Setup
**[✓ S2.1.P1]** Fresh browser profile per run — clean cookies, storage, no prior session  
**[✓ S2.1.P2]** Steps executed **literally and in order** from `steps_to_reproduce`  
**[✓ S2.1.P3]** On step failure: **wait + retry** x times. Agent may optionally check DOM painted state before retrying  
**[✓ S2.1.P3.1]** Retry exhausted → **halt + partial reproduction report** (which step failed + DOM snapshot at that point)  
**[✓ S2.1.P3.2]** Wait interval between retries: **fixed, configurable** (not hardcoded)

---

#### S2.2 — Diagnostics & HAR Capture
**[✓ S2.2.P1]** HAR recording starts from **first navigation** — full session captured  
**[✓ S2.2.P2]** Capture everything available: screenshot, console messages, network requests, full DOM snapshot, local storage, session storage, cookies, runtime URL  
**[✓ S2.2.P3]** Agent determines reproduction by **reasoning against `expected_behavior` and `actual_behavior`** — not a deterministic check  
**[✓ S2.2.P3.1]** Cannot reproduce → write **"could not reproduce"** report with all captured diagnostics, include statement **"App working as expected"**, halt. No retries.

---

#### S2.3 — Environmental Failure Detection
**[✓ S2.3.P1]** Detection logic:
- Step fails **AND** console/network shows 5xx errors or timeouts **unrelated to `actual_behavior`** → **environmental failure**
- Step fails **AND** current state matches `actual_behavior` → **bug confirmed**

**[✓ S2.3.P2]** Environmental failure → capture everything available → write environment failure report → halt  
**[✓ S2.3.P3]** No retry on environmental failure

---

### S3 — Diagnosis (minified bundle analysis)

#### S3.1 — Bundle Discovery
**[✓ S3.1.P1]** Bundles identified from HAR captured in S2 (no additional browser calls needed). Two groups:

- `_vendor_` — vendor/polyfill/runtime bundles, ranked by transfer size descending
- `_app_` — app bundles, ranked by transfer size descending

Both groups are analyzed:
- `_vendor_` → reveals framework identity, version, library APIs, runtime behavior
- `_app_` → contains the actual bug logic

---

#### S3 — Diagnosis — Full Detail & Sub-Agent Design [✓ LOCKED]

##### S3 as a Sub-Agent

S3 is designed with a clean interface and can be extracted as a standalone Bundle Intelligence Sub-Agent at any time:

| | |
|---|---|
| **Input** | `{ har_path, project_id, bug_report, cache_dir }` |
| **Output** | `{ signal_set, fingerprints_used[], cache_hits[], runtime_evidence }` |

The main agent calls it and waits for the output. Internal phases (Phase 0 → S3.3 → Phase 2) are invisible to the main agent.

---

##### Bundle Source Priority Chain [✓ S3.art]

Before Phase 0 runs, agent resolves where to get the bundle content:

```
1. Artifactory  (if ARTIFACTORY_URL + ARTIFACTORY_TOKEN env vars present)
   └── Identification priority:
       a. bug report has deployment_check_url
          → query it → get exact bundle/build ID → fetch from Artifactory
       b. bug report has source_branch (no deployment_check_url)
          → search Artifactory for latest bundle on that branch → fetch
   → source tag: artifactory  →  all signal types fully reliable

2. HAR body / live URL  (fallback if Artifactory not configured or artifact not found)
   → extract bundle from HAR response body, or fetch from URL found in HAR
   → source tag: prod_browser  →  all signal types fully reliable
```

**Artifactory connection config:** environment variables only — `ARTIFACTORY_URL`, `ARTIFACTORY_TOKEN`

**New optional bug report fields added to schema:**

| Canonical field | Purpose |
|---|---|
| `deployment_check_url` | Endpoint that returns current deployed build/bundle ID |
| `source_branch` | Branch name to search for latest artifact in Artifactory |

---

##### S3 End-to-End Flow

```
S2 produces HAR
       │
       ▼
┌─────────────────────────────────────────────────────┐
│  S3.1 — Bundle Discovery (from HAR)                 │
│  Parse HAR → find all .js responses                 │
│  Split into _vendor_ group + _app_ group            │
│  Rank each group by transfer size descending        │
│  Output: { vendor_bundles[], app_bundles[] }        │
└─────────────────┬───────────────────────────────────┘
                  │ for each bundle: resolve source (Artifactory or HAR)
                  ▼
┌─────────────────────────────────────────────────────┐
│  Phase 0 — Bundle Analyzer (per hash, per project)  │
│                                                     │
│  CHECK: <project_cache>/<hash>.fingerprint.json ?   │
│    YES → skip, load cached fingerprint              │
│    NO  → run full analysis:                         │
│      1. Fetch bundle (Artifactory → HAR fallback)   │
│      2. Walk every chunk via LLM                    │
│      3. Extract:                                    │
│         - CSS class naming patterns                 │
│         - i18n / message key strings                │
│         - Route path strings                        │
│         - Exported / window-global names            │
│         - Framework runtime signatures              │
│         - Module boundary patterns                  │
│         - State shape keys                          │
│         - Error / assertion messages                │
│      4. Tag fingerprint with source type            │
│      5. Write <project_cache>/<hash>.fingerprint    │
│         .json                                       │
│  Re-fingerprint trigger: bundle hash changed only   │
└─────────────────┬───────────────────────────────────┘
                  │ fingerprint loaded (flat JSON, loaded whole)
                  ▼
┌─────────────────────────────────────────────────────┐
│  S3.3 — Signal Derivation (LLM-driven)              │
│  Input: bug_report + fingerprint                    │
│  LLM produces typed signal_set:                     │
│  {                                                  │
│    search_strings: [...],                           │
│    identifier_anchors: [...],                       │
│    breakpoint_targets: [...],                       │
│    reasoning: "..."                                 │
│  }                                                  │
└─────────────────┬───────────────────────────────────┘
                  │ signal_set
                  ▼
┌─────────────────────────────────────────────────────┐
│  Phase 2 — Runtime Instrumentation (OPT-B)          │
│  Set breakpoints on confirmed breakpoint_targets    │
│  Re-trigger reproduction steps in live browser      │
│  Capture: call stack, variable values, exact line   │
│  Output: runtime_evidence                           │
│  NOTE: skipped if fingerprint source = local_build  │
└─────────────────┬───────────────────────────────────┘
                  │ runtime_evidence + signal_set
                  ▼
                  S4 (Source Mapping)
```

---

**Core constraint:** Minified JS bundles are 200KB–2MB. At ~4 chars/token that is 50K–500K tokens — beyond any LLM context window. The agent **cannot read the whole file**.

---

**[✓ S3.2.arch]** — Two-phase architecture confirmed:

OPT-B (breakpoints/runtime tracing) is **never a standalone strategy**. It is always Phase 2 and requires a Phase 1 extraction first to ground the LLM on real minified identifiers. Without seeing actual names, the LLM will hallucinate breakpoint targets.

```
Phase 1 — Extract relevant fragments into LLM context  (strategy depends on file size)
Phase 2 — Set grounded breakpoints on names confirmed in Phase 1 output → re-trigger bug → capture call stack + variables
```

---

**[✓ S3.2.H]** — OPT-H: Bundle Intelligence Cache — CONFIRMED

**Core insight:** In any one organisation, all applications share the same vendor bundle or a 90% matching one. Version changes and minor additions aside, the fingerprint is stable. Computing it once and reusing it is far cheaper than re-analysing on every bug run.

**What a fingerprint captures (patterns that survive minification):**

| Category | Examples | Why it survives minification |
|---|---|---|
| CSS class naming pattern | `GrandParent__Parent__Component__*`, `tw-*`, `sc-*` | Class strings are hardcoded in JSX — can't be renamed |
| i18n / message keys | `"error.required_field"`, `"dashboard.title"` | String literals are never renamed |
| Route path strings | `"/entity-info"`, `"/dashboard"` | Hardcoded string values |
| Exported / public names | `window.__APP_CONFIG__`, `__REDUX_DEVTOOLS_EXTENSION__` | External references can't be mangled |
| Framework runtime signatures | `React.createElement`, `__webpack_require__` | Framework internals are stable |
| Module boundary patterns | IIFE wrappers, chunk structure | Bundler output structure is consistent |
| State shape keys | Redux slice names, context `displayName` strings | String literals |
| Error/assertion messages | `"Warning: Each child..."` | Dev-mode strings sometimes survive prod build |

**Cache design:**
- **Storage:** Local filesystem — one JSON file per bundle hash
- **Scope:** Per-project cache directory — shared across all bug runs for the same project
- **Re-analysis trigger:** Bundle hash changed → always re-fingerprint. No other trigger.
- **Who produces it:** A dedicated sub-agent (or scheduled job) does the deep chunked analysis once. Bug-run agents only consume the cached fingerprint.

**How it fits into the full flow:**
```
[Phase 0 — Run once per bundle hash, per project]
  Bundle Analyzer sub-agent
    └── Fetch full bundle
    └── Deep-analyze in chunks (or via OPT-E/F/G)
    └── Extract fingerprint: patterns + stable anchors
    └── Write: <project_cache_dir>/<bundle_hash>.fingerprint.json

[Phase 1 — Every bug run]
  Load fingerprint from <project_cache_dir>/<bundle_hash>.fingerprint.json
  Use anchors to guide targeted extraction (OPT-A / OPT-C / OPT-D / OPT-G)
  Pull only relevant fragments → fits in LLM context

[Phase 2 — Every bug run]
  OPT-B: Set grounded breakpoints using identifiers confirmed in Phase 1 output
  Re-trigger reproduction steps
  Capture call stack + variable state at failure point
```

---

**[✓ S3.2.tier]** — Tier strategy eliminated. File size is irrelevant at run time.

Phase 0 already walked every chunk of the bundle regardless of size. The fingerprint is the distilled result. Phase 1 is just a cache query — there is no per-tier branching needed.

**[✓ S3.2.P1]** — Fingerprint format: **flat structured JSON, loaded whole.**

Phase 0 absorbed all cost and pain. The fingerprint is small by design (distilled essence, not raw bundle). The bug-run agent loads it in full and queries it directly. No sectioning, no lazy loading, no category splits. Fast and simple — the heavy lifting is already done.

```
Phase 0  →  painful, thorough, one-time cost per bundle hash
Phase 1  →  load fingerprint whole, query, get answers immediately
Phase 2  →  set grounded breakpoints, re-trigger, capture failure state
```

**Final option table (for reference):**

| Option | Role | Used in |
|---|---|---|
| OPT-A | Regex signal extraction | Phase 0 (chunk analysis tool) |
| OPT-B | Runtime breakpoint tracing | Phase 2 only |
| OPT-C | Browser code coverage | Phase 0 (scope reduction before chunking) |
| OPT-D | AST parsing server-side | Phase 0 (structured traversal) |
| OPT-E | Beautify + sliding window | Phase 0 (chunk delivery mechanism) |
| OPT-F | Semantic embedding search | Phase 0 (optional, for huge bundles) |
| OPT-G | LLM-guided iterative search | Phase 0 (drives chunk selection) |
| OPT-H | Bundle Intelligence Cache | Phase 0 output / Phase 1 input |

---

#### S3.3 — Signal Derivation [✓ LOCKED — UPDATED]

**[✓ S3.3 — updated]** — Signal derivation is LLM-driven via **vector DB query**, not full fingerprint load.

**How it works now (with LanceDB):**
```
1. Embed the bug report description → one small embedding
2. Query LanceDB: top-K fingerprint chunks most semantically similar to this bug
3. LLM receives only those focused, relevant chunks (not the whole fingerprint)
4. LLM produces typed signal_set
```

Signal set shape:
```json
{
  "search_strings": ["string literals from fingerprint relevant to the bug"],
  "identifier_anchors": ["minified names from fingerprint to search near"],
  "breakpoint_targets": ["specific identifiers to set Phase 2 breakpoints on"],
  "reasoning": "why these signals map to this bug"
}
```

**Why this is better than loading the full fingerprint:**
- Faster and cheaper — one small embedding query instead of loading entire JSON
- More focused — LLM receives only the most relevant chunks, not everything
- Scales to any fingerprint size without context window pressure

The agent executes Phase 2 using exactly this signal set.

---

#### S3.cache — Fingerprint Cache Design [✓ LOCKED]

**[✓ S3.cache.Q1]** — Cache location: `<agent_root>/cache/<project_id>/`, overridable via `AGENT_CACHE_DIR` env var. Org can point to a shared network drive to share cache across multiple agent instances.

**[✓ S3.cache.Q2]** — Cache key: **SHA256 of bundle content** — hash the file bytes, not the filename or URL. Same content = same cache always.

**[✓ S3.cache.Q3]** — Every record carries a metadata header:
```json
{
  "bundle_hash": "sha256:abc123...",
  "bundle_url": "https://cdn.example.com/assets/index-Dq3kLp9.js",
  "bundle_type": "app | vendor",
  "source": "artifactory | prod_browser",
  "project_id": "my-app",
  "created_at": "2026-04-26T10:30:00Z",
  "bundle_size_bytes": 284672,
  "chunk_count": 42,
  "llm_model_used": "gpt-4o"
}
```

**[✓ S3.cache.Q4]** — Eviction: configurable **max-N builds per project**, managed via LanceDB query. Old builds pruned automatically after each new fingerprint is written.

**[✓ S3.cache.DB]** — Storage: **LanceDB**
- `pip install lancedb` — one command, no server, no licence
- Single file on disk (same simplicity as SQLite)
- Built-in metadata columns → eviction queries via SQL-like filter
- Native vector search → Phase 1 semantic retrieval in milliseconds

**LanceDB table schema:**
```
Table: bundle_fingerprints
  id           TEXT       bundle_hash + chunk_index (primary key)
  project_id   TEXT       scopes all queries
  bundle_hash  TEXT       SHA256 of bundle content
  bundle_type  TEXT       vendor | app
  source       TEXT       artifactory | prod_browser
  created_at   TIMESTAMP  for TTL / eviction
  chunk_index  INT        which chunk of the fingerprint
  chunk_text   TEXT       raw extracted pattern text
  embedding    VECTOR     embedding of chunk_text  ← semantic search
  metadata     JSON       url, size, model, etc.
```

**[✓ S3.cache.OPT-F — evolution]** — OPT-F (semantic embedding search) split into two halves:

| Before | After |
|---|---|
| Embedded raw bundle chunks at query time, per run | Phase 0 embeds fingerprint chunks once, stores in LanceDB |
| "High cost, needs infra, huge files only" | Phase 0: one-time cost per hash. Phase 1: one embedding query, milliseconds |
| Optional fallback | **Standard Phase 1 retrieval path for all file sizes** |

---

### S4 — Source Code Mapping [✓ LOCKED — finetune later if needed]

**[✓ S4.1]** — Source file discovery: grep the cloned repo for string literals and patterns from the fingerprint signal set (route paths, message keys, class name patterns, etc). These were never minified — they exist verbatim in source. Grep results land the agent on the correct source files.

**[✓ S4.2]** — Once candidate files are found, the LLM reads them and maps the call stack / variable state from Phase 2 back to readable source logic. No sourcemaps needed — string literal anchors bridge the gap.

---

### S5 — Fix Application [✓ LOCKED]

**[✓ S5.1]** — Scope:
- Agent may touch **any source file in the repo** (any file tracked by git, outside `node_modules` / vendored dirs)
- Agent **must not touch library/dependency files** — ever
- If root cause is inside a lib: agent writes a suggestion note — `"root cause is in <lib>@<version>, fix not applicable — suggested workaround: ..."` — then halts without a PR

**[✓ S5.2]** — Fix format: **unified diff**. LLM produces it, agent applies it to the cloned repo.

**[✓ S5.3]** — Diff failure recovery:
- If the unified diff fails to apply (patch rejected, merge conflict, wrong context lines): LLM reads the rejection error + current file state, then **edits the file directly**
- This does not count as a retry — it is the apply step completing via fallback path

**[✓ S5.arch]** — Architecture principle (applies to all steps):

> Every step must have a clean interface — defined input, defined output, no hidden state. This allows any step to be extracted into a dedicated sub-agent in the future with zero refactoring of the surrounding steps.

The Patch Agent is the canonical example: today it runs inline, tomorrow it is a separate agent — the interface does not change.

Clean interface map for the full pipeline:

| Step | Input | Output |
|---|---|---|
| Bundle Analyzer | `{ bundle_url }` | `{ fingerprint.json }` |
| Signal Deriver | `{ bug_report, fingerprint }` | `{ signal_set }` |
| Source Mapper | `{ signal_set, repo }` | `{ candidate_files }` |
| Fix Writer | `{ candidate_files, root_cause }` | `{ unified_diff }` |
| Patch Agent | `{ diff, file_content, apply_error? }` | `{ patched_file }` |
| Verifier | `{ patched_repo, HAR, steps }` | `{ pass \| fail }` |
| PR Writer | `{ bug_report, diff, evidence }` | `{ PR }` |

---

### S6 — Local Build & Verification [PARTIALLY LOCKED — S6.2 verification run TBD]

**[✓ S6.1]** — Build command: agent inspects `package.json` scripts and infers the correct build/dev command. No `build_command` field in bug report.

**[✓ S6.arch]** — Three layers the agent wires together for verification:

```
Layer 1 — Repo's dev server (already in the repo)
  └── Serves static assets (HTML shell, compiled chunks)
  └── Has URL-to-component deep link mappings (agent uses these to load screens directly)
  └── May have existing API mock stubs (HAR wins over these for matching routes)

Layer 2 — HAR mock server (reusable agent toolset component)
  └── Parses HAR captured in S2
  └── LLM annotates all routes: dynamic segments, structural params, wildcard params
  └── Mock server uses annotation table for pattern-aware matching (not exact URL strings)
  └── Unmatched request = hard verification failure

Layer 3 — Verification run
  └── Start Layer 1 (repo dev server)
  └── Start Layer 2 (HAR mock server) as API interceptor
  └── Load relevant screen via deep link URL mapping
  └── Re-run reproduction steps
  └── Confirm bug no longer reproduces
```

**[✓ S6.Q1]** — HAR mock server: **reusable component shipped as part of the agent toolset**. Not a throwaway script.

**[✓ S6.Q2]** — Conflict resolution: **HAR always wins** over existing repo mocks for the same route.

**[✓ S6.Q3]** — Dynamic URL handling: **LLM analyzes the full HAR URL set** and produces a route annotation table before the mock server starts:

```json
{
  "routes": [
    {
      "method": "GET",
      "pattern": "/api/entity/:id/details",
      "dynamic_segments": ["id"],
      "structural_params": [],
      "wildcard_params": ["all"]
    },
    {
      "method": "GET",
      "pattern": "/api/entity/:id/tasks",
      "dynamic_segments": ["id"],
      "structural_params": ["type"],
      "wildcard_params": ["page", "sort"]
    }
  ]
}
```

Mock server matches incoming requests against patterns from this table — not raw URL strings.

**[✓ S6.2]** — Verification outcome:
- **Pass** → proceed to S7 (PR)
- **Fail** → increment retry counter → back to S5 (Fix Writer) with **full history of all previous attempts** appended as context — every diff tried, every verification failure, every error message. LLM cannot repeat a known-bad fix.
- **Max retries exhausted** → proceed to S8 (Failure Handling)

---

### S7 — PR Creation [✓ LOCKED]

**[✓ S7.1]** — Branch naming: `ai_agent/<bug-id>`

**[✓ S7.2 — final]** — Exact git workflow:
```
1. git clone <origin-repo>
2. git checkout <origin-branch>
3. git checkout -b ai_agent/<bug-id>
4. Apply fix
5. git remote add fork <fork-repo>
6. git push fork ai_agent/<bug-id> -u
7. Open PR: fork-repo:ai_agent/<bug-id>  →  target-repo:target-branch
```

**[✓ S7.2 — input resolution]** — Parameter priority chain:

| Parameter | Source 1 | Source 2 | If neither |
|---|---|---|---|
| `origin-repo` | Bug report `repo_url` | CLI `--origin-repo` | Warn + analysis-only mode |
| `origin-branch` | Bug report `branch` (optional field) | CLI `--origin-branch` | Warn + analysis-only mode |
| `fork-repo` | — | CLI `--fork-repo` | Warn + analysis-only mode |
| `target-repo` | — | CLI `--target-repo` | Warn + analysis-only mode |
| `target-branch` | — | CLI `--target-branch` | Warn + analysis-only mode |

**Analysis-only mode** (any required git param missing):
- Complete full diagnosis (S2 → S3 → S4)
- Produce fix diff, write to output folder
- Write warning: `"Cannot apply fix or raise PR — missing: <list>. Diagnosis and proposed fix are in output. Results are not guaranteed without verification."`
- Do **not** halt. Do **not** prompt for user input. Continue to full output report.

**[✓ S7.3]** — PR description:
- Agent checks for PR template in standard repo locations:
  - `.github/pull_request_template.md`
  - `.github/PULL_REQUEST_TEMPLATE/`
  - `docs/pull_request_template.md`
- **Template found**: LLM fills every section of the template using bug report data + fix evidence
- **No template**: LLM generates PR using its own best-practice structure
- Either way, PR always contains:
  1. `actual_behavior` + `expected_behavior` from bug report
  2. Reference to original bug report (bug ID + file path)
  3. Root cause + what changed + why + verification evidence
  4. Reviewers / labels: included only if template has them — agent never invents reviewers

---

### S8 — Failure Handling [✓ LOCKED]

**Triggers:**
- All 3 fix retries exhausted (verification kept failing)
- Hard halt at any earlier stage: environmental failure, cannot reproduce, lib-level root cause, missing git params in analysis-only mode

**[✓ S8.1]** — On any failure: write failure report to output folder, no PR opened.

**[✓ S8.2]** — Failure report structure:

```
## Summary                          ← item 6: clean short summary, anchor links to every section below
  [Stage Failed] | [Bug ID] | [Failure Reason — one line]
  → [Diagnostics](#diagnostics) | [Fix Attempts](#fix-attempts) | [Root Cause Hypothesis](#hypothesis) | [Next Steps](#next-steps)

## Diagnostics                      ← item 2
  Screenshots, console messages, network requests, DOM snapshot, local/session storage

## Fix Attempts                     ← item 3
  Attempt 1: <diff> → <verification failure reason>
  Attempt 2: <diff> → <verification failure reason>
  Attempt 3: <diff> → <verification failure reason>

## Root Cause Hypothesis            ← item 4
  Agent's best diagnosis even if unverified — what it believes is wrong and why

## Next Steps                       ← item 5
  Specific actionable suggestions for a human developer to continue from here
```

The Summary section is always written first and is readable standalone — a developer can triage from the summary alone without reading the full report.

---

### S9 — Performance, Drift & Anomaly Monitor Agent [✓ LOCKED]

**Purpose:** Observes every run, detects hallucination/drift/anomaly, feeds findings into final report and S11 dashboard.

**[✓ S9.1]** — Runs in both modes:
- **Inline**: real-time cost warnings + hallucination alerts as the run happens
- **Post-hoc**: drift analysis + anomaly trending across all historical runs

**[✓ S9.2]** — Full anomaly taxonomy:

| Type | Definition | Detection method |
|---|---|---|
| **Hallucination** | Agent asserts something not grounded in available evidence | Cross-check every factual claim against actual inputs (fingerprint, HAR, bug report). Ungrounded claim = flagged. |
| **Drift** | Agent makes different decisions on similar inputs without prompt change | Baseline past decisions on similar bug types. Deviation beyond threshold = drift. |
| **Performance anomaly** | Outlier in time, token count, retry count, tool call patterns | Statistical deviation from rolling baseline per stage. |

**[✓ S9.Q2]** — Response mode: configurable per agent instance:

| Mode | Behavior |
|---|---|
| `monitor` (A) | Log + alert only, run continues uninterrupted |
| `guard` (B) | Log + alert + abort if confidence below configured threshold |
| `correct` (C) | Log + alert + inject corrective signal back into running agent |

Default: `monitor`. All modes always write every detection event to the final run report.

**Anomaly Report section added to every run output (success and failure):**
```
## Anomaly Report
  ├── Hallucinations: [ { claim, evidence_checked, verdict, stage } ]
  ├── Drift events:   [ { decision, baseline, deviation_score, stage } ]
  └── Perf anomalies: [ { metric, observed, baseline, stage } ]
```

---

### S10 — Cost & Time Tracker Agent [✓ LOCKED]

**Purpose:** Tracks every cost dimension per run, per bug, and org-wide. Groups multi-run bugs correctly.

**[✓ S10.Q1]** — Full organizational cost model — every measurable line tracked separately:

| Category | Line items | How measured |
|---|---|---|
| **LLM** | Input tokens, output tokens, per model/provider | API usage response |
| **Infra** | Compute time (agent, mock server, build process) | Wall time × configured cost rate |
| **Storage** | Output files, fingerprint cache, HAR files, logs | Bytes written × configured cost rate |
| **Electricity** | CPU/GPU energy draw | Compute time × configured wattage × energy price |
| **Carbon** | CO₂e from electricity | kWh × configured grid carbon intensity (gCO₂e/kWh) |
| **Network** | Bundle downloads, Artifactory fetches, API calls | Bytes transferred × configured cost rate |

**Per-run cost report shape:**
```
Bug: BUG-003  |  Run: 3 of 3  |  Outcome: PR raised

  Tokens (GPT-4o):     $2.14
  Infra (compute):     $0.80
  Storage:             $0.05
  Electricity:         $0.12
  Carbon (CO₂e):       $0.03
  Network:             $0.08
  ─────────────────────────
  This run total:      $3.22
  Bug cumulative:      $8.67   ← all runs for this bug
  All-time total:    $142.30   ← org-wide
```

**[✓ S10.Q2]** — All rates (energy price, carbon intensity, infra cost/hour, etc.) are configurable per deployment via config file. Agent ships with sensible defaults.

---

### S11 — UI Dashboard [✓ LOCKED]

**[✓ S11.Q1]** — Real-time feed: **WebSocket**
- Agent fires events onto an event bus — does not know or care if dashboard is running
- If dashboard is offline, events are queued in log and replayed on reconnect
- No polling overhead, no coupling, plug-and-play

**[✓ S11.Q2]** — Tech stack: **FastAPI (Python, already in stack) + React frontend, served locally**

**[✓ S11.Q3]** — Storage: **SQLite**
- Built into Python stdlib — `import sqlite3`, zero installation, zero licence
- Single `.db` file, full SQL, fast B-tree indexed queries
- One file to back up, one file to delete to reset

**Dashboard structure:**
```
┌─────────────────────────────────────────────────────────┐
│  Live Run Panel                                         │
│  ├── Active stage indicator (S1 → S2 → S3 → ...)       │
│  ├── Tool calls stream (tool name, input, output)       │
│  ├── LLM decisions log (what agent decided + why)       │
│  ├── Browser behaviour feed (navigate, click, snapshot) │
│  └── Cost meter (tokens, time, this run)                │
├─────────────────────────────────────────────────────────┤
│  Bug History Panel                                      │
│  ├── Each bug: all runs, outcome, PR link or failure    │
│  ├── Per-run: stage reached, diffs tried, evidence      │
│  └── Drill-down: full agent_response, react_trace, etc  │
├─────────────────────────────────────────────────────────┤
│  Analytics Panel (S9 + S10 feeds)                       │
│  ├── Stage performance (avg time, failure rate)         │
│  ├── Anomaly / hallucination / drift alerts             │
│  └── Cost per bug / cumulative org cost                 │
└─────────────────────────────────────────────────────────┘
```

---

### S12 — Reliability & SLO Configuration [✓ LOCKED — Gap #1 addressed]

**Purpose:** Define production-grade reliability boundaries with configurable timeout and error budgets to prevent cost runaway and enable predictable SLAs.

**[✓ S12.1]** — All timeout and error budget values are **configurable via config file or environment variables**. Values below are defaults.

**[✓ S12.2]** — Global run timeout:
- **Default:** 15 minutes wall-clock maximum per bug run
- **Behavior on timeout:** Agent writes timeout report with current stage + state snapshot, gracefully halts without partial PR

**[✓ S12.3]** — Per-stage timeouts (configurable):

| Stage | Default Timeout | Notes |
|---|---|---|
| S1 (Bug report reception) | 5 seconds | Schema validation + normalization |
| S2 (Reproduction) | 3 minutes | Includes retry wait times |
| S3 (Diagnosis) | 5 minutes | Bundle analysis + signal derivation |
| S4 (Source mapping) | 2 minutes | Grep + LLM file reading |
| S5 (Fix application) | 1 minute | Diff generation + apply |
| S6 (Verification) | 3 minutes | Build + mock server + re-run |
| S7 (PR creation) | 30 seconds | Git operations + PR API call |
| S8 (Failure handling) | 1 minute | Report writing |

**[✓ S12.4]** — Error budget per stage:
- **Default:** Max 3 tool call failures per stage before escalating to failure report
- **Configurable:** Can be tuned per deployment

**[✓ S12.5]** — Timeout report structure (written to output folder):
```
## Timeout Report
  Stage: <stage_name>
  Elapsed: <time>
  Timeout limit: <configured_limit>
  
  Last successful action: <action>
  Pending operation: <operation>
  State snapshot: <relevant state>
  
  Partial outputs: [links to any completed artifacts]
  Next steps: [suggestions for manual continuation]
```

**[✓ S12.6]** — Integration with S9 monitoring:
- Every timeout event is logged as a performance anomaly
- Contributes to stage performance baseline tracking
- Dashboard shows timeout rate per stage

---

| # | Decision |
|---|---|
| Q1 | Agent lifecycle: reproduce → diagnose → map to source → fix → verify |
| Q2 | No sourcemaps — bundle-to-source mapping via string/pattern search against repo |
| Q3 | Full PR workflow: push branch + open PR + request review |
| Q4 | Git repo URL: mandatory field inside bug report |
| Q5 | Git credentials: environment variables |
| Q6 | Fix verification: clone locally → apply fix → build → start with HAR mock → re-run steps |
| Q7 | HAR mock backend: unmatched request = verification failure (hard blocker) |
| Q8 | Bug report format: structured JSON with flexible field names, normalized to canonical schema |
| Q9 | Missing required fields: hard halt, report to caller |
| Q10 | PR content: structured description (bug ID, root cause, what changed + why, verification evidence) |
| Q11 | PR notification: none |
| Q12 | Fix retries: max 3 attempts |
| Q13 | All retries exhausted: write failure report, no PR, halt |
| Q14 | Non-browser toolset: to be designed as part of this session |
| Q15 | Uncertain diagnosis: "how" layer — brainstorming in progress |

---

### S13 — Deterministic LLM Output Validators [✓ LOCKED — Gap #2 addressed]

**Purpose:** Add schema validation and deterministic checks after every LLM-generated artifact to prevent malformed outputs from causing downstream failures.

**[✓ S13.1]** — Validation gates added to these stages:

#### S3.3 Signal Set Validator
```python
schema = {
  "search_strings": [str],      # must be non-empty strings
  "identifier_anchors": [str],  # must be valid JS identifier patterns
  "breakpoint_targets": [str],  # must be valid identifiers
  "reasoning": str              # required, max 500 chars
}
```
**Reject if:** wrong type, empty arrays where required, invalid identifier syntax (must match `^[a-zA-Z_$][a-zA-Z0-9_$]*$`)

---

#### S5.2 Diff Validator
- Parse unified diff format before apply attempt
- Verify file paths exist in cloned repo
- Check line numbers are positive integers
- Verify context lines match actual file content

**Reject if:** malformed diff headers, missing context lines, invalid file paths, line number out of bounds

---

#### S6.Q3 HAR Route Annotation Validator
```python
schema = {
  "method": enum["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
  "pattern": str,               # must start with /
  "dynamic_segments": [str],
  "structural_params": [str],
  "wildcard_params": [str]
}
```
**Reject if:** invalid HTTP method, pattern doesn't start with `/`, pattern contains invalid URL characters

---

#### S7.3 PR Text Validator
- Check required sections present (if template was used)
- Verify bug ID reference format matches expected pattern
- Scan for credential patterns (API keys, tokens, passwords) and **redact** if found
- Max length enforcement: 10,000 characters

**Reject if:** missing required template sections, credentials detected and redaction failed, exceeds max length

---

**[✓ S13.2]** — Retry behavior on validation failure:
1. Log the malformed output with validation error details
2. Retry LLM call with validation error appended to prompt: `"Your previous output failed validation: <error>. Required schema: <schema>. Try again."`
3. **Max 2 validation retries** per artifact
4. If still invalid after retries: escalate to failure report with raw LLM output attached for debugging

**[✓ S13.3]** — Validation failures count toward stage error budget (S12.4)

**[✓ S13.4]** — All validators are **deterministic code checks** (regex, type checks, schema validation) — no LLM-based validation

---

---

## Production Gap Remediation — Decision Log

External architecture reviews (documented in `agent-design-reviews.md`) identified 10 production gaps. Each was reviewed for v1 inclusion:

| # | Gap | Decision | Status |
|---|---|---|---|
| 1 | Production SLOs and timeout/error budgets | ✅ **GO** | Added as S12 |
| 2 | Deterministic validators for LLM outputs | ✅ **GO** | Added as S13 |
| 3 | Multi-layer verification (live smoke + tests) | ❌ **NO-GO** | Deferred to v2 |
| 4 | Idempotent state machine with checkpoints | ❌ **NO-GO** | Deferred to v2 |
| 5 | Security controls (redaction, encryption, RBAC) | ❌ **NO-GO** | Deferred to v2 |
| 6 | Concurrency/durability hardening | ❌ **NO-GO** | Deferred to v2 |
| 7 | Git workflow preflight checks | ❌ **NO-GO** | Deferred to v2 |
| 8 | Transient-failure rerun policy | ❌ **NO-GO** | Deferred to v2 |
| 9 | Build identity matching enforcement | ❌ **NO-GO** | Deferred to v2 |
| 10 | Policy guardrails for monitor modes | ❌ **NO-GO** | Deferred to v2 |

**Accepted for v1:** 2/10 gaps (S12 + S13)

**V1 Scope:**
- Core agent lifecycle (S1-S11) with baseline reliability (S12) and output validation (S13)
- HAR-only verification (no live smoke tests)
- Single-threaded execution (no concurrency controls)
- File system security only (no encryption/RBAC)
- Best-effort git operations (no preflight checks)
- Single reproduction attempt (no transient retry)
- Branch-based git clone (no commit pinning)
- Monitor mode only (guard/correct disabled by default)

**Deferred to v2:** Production hardening features (Gaps 3-10)

---

## Current Position

**Last completed:** PoC design revision approved — Production-realistic approach finalized.

**Critical milestone:** Following proper software development lifecycle, created and **revised** PoC design based on production realities (6.6MB bundles, not 280KB).

**PoC Design Finalized:** See `poc-design.md` (REVISED) for complete PoC specification.
- **Core hypothesis:** Can LLM debug production minified JS (6.6MB) using Chrome's parsed state + two-phase runtime inspection?
- **Major revision (2026-04-26):** Chrome-first approach (no custom AST), async flow tracer, two-phase workflow, enable/disable breakpoints, selective timeline recording
- **Workflow:** S1 → S2 (observe + browser API interception) → S3 (Chrome getPossibleBreakpoints) → S3.5 (async flow tracer) → S4 (setup disabled breakpoints) → S5 (debug selectively) → S6 (source mapping) → S7 (fix) → S8 (verify)
- **Success criteria:** Resolve 2 out of 3 different bug types (form, async/race, display)
- **Timeline:** 10-12 days (+1-3 days for async flow tracer vs original 8-10 days)
- **Key improvements:**
  - Parse time: 20-45s → <1s (use Chrome, not Babel/Acorn)
  - Storage: 400MB-1.2GB → ~50MB (no full AST storage)
  - Timeline size: 1-3MB → 300KB-1MB (selective recording: issue_step ± 1 only)

**Next action:** Begin PoC implementation following revised design:
1. **Day 1-2:** S1 (bug reception) + S2 (reproduction with browser API interception + selective timeline)
2. **Day 3-4:** S3 (architectural discovery using Chrome)
3. **Day 5-7:** S3.5 (async flow tracer)
4. **Day 8:** S4-S5 (breakpoint setup + debugging)
5. **Day 9:** S6-S7 (source mapping + fix generation)
6. **Day 10:** S8 (verification) + integration testing
7. **Day 11-12:** Test on 3 bug types + refinement

**Rationale:** Original PoC assumed 280KB bundles. Production reality is 6.6MB (main 1.76M, vendor 1.97M, wfui 2.90M). Custom AST parsing takes 20-45 seconds and stores 400MB-1.2GB. Revised approach uses Chrome's existing parsed state (getPossibleBreakpoints), completing in <1 second with ~50MB storage.

**Full step status:**
- ✅ S1 — Bug Report Reception (full v1 spec)
- ✅ S2 — Reproduction (full v1 spec)
- ✅ S3 — Bundle Analysis (full v1 spec: Phase 0/1/2 + LanceDB cache + Artifactory + sub-agent interface + OPT-F as standard retrieval)
- ✅ S4 — Source Code Mapping (full v1 spec)
- ✅ S5 — Fix Application (full v1 spec: unified diff + Patch Agent interface)
- ✅ S6 — Local Build & Verification (full v1 spec: HAR mock server + fork workflow)
- ✅ S7 — PR Creation (full v1 spec: fork git workflow + template + analysis-only mode)
- ✅ S8 — Failure Handling (full v1 spec: indexed report)
- ✅ S9 — Performance, Drift & Anomaly Monitor Agent (full v1 spec)
- ✅ S10 — Cost & Time Tracker (full v1 spec: full org cost model)
- ✅ S11 — UI Dashboard (full v1 spec: WebSocket + FastAPI + React + SQLite)
- ✅ S12 — Reliability & SLO Configuration (Gap #1: timeouts + error budgets)
- ✅ S13 — Deterministic LLM Output Validators (Gap #2: schema validation gates)
- ✅ Production Gap Review — 2/10 addressed, 8/10 deferred to v2
- ✅ **PoC Design** — Documented in `poc-design.md` (initial: SQLite + AST)
- ✅ **PoC Design Revision** — APPROVED (2026-04-26): Chrome-first, async flow tracer, two-phase, production-realistic
- ❌ PoC Implementation — not yet started (NEXT: S1 + S2 with browser API interception)
- ❌ V1 Prompt rewrite — blocked until PoC validates approach

---

## How to resume this session

If this conversation is lost, paste this file as context and say:
> "Resume agent design session from Current Position in agent-design-prompt.md"

**Two possible paths forward:**

**Path A — PoC Implementation (RECOMMENDED — CURRENT PATH):**
> "Begin PoC implementation following revised poc-design.md. Start with S1 + S2."

Implements the production-realistic PoC:
- Chrome-first (getPossibleBreakpoints, not Babel/Acorn)
- Two-phase workflow (observe → analyze → setup → debug)
- Async flow tracer (track fetch/XHR/addEventListener for race conditions)
- Enable/disable breakpoints (set all upfront, enable selectively)
- Selective timeline recording (issue_step ± 1 only)
- On-demand beautification (jsbeautifier for specific functions)

Validates the core approach before building infrastructure. If PoC succeeds (2/3 bugs resolved), then proceed to Path B.

**Path B — Skip to V1 (RISKY):**
> "Rewrite `_SYSTEM_PROMPT` in `agent/bug_executor.py` using all decisions in this file."

Only recommended if PoC already validated the approach, or if you're confident the methodology works without testing.
