---
name: bug-executor
description: "Run a full bug reproduction analysis using chrome-devtools-mcp tools and save all output artifacts (agent_response.md, bug_report.json, conversation.json, react_trace.json, summary.md, tool_calls.json) to a timestamped output folder — mirroring what agent/bug_executor.py produces."
mode: agent

---

# Bug Executor — Copilot Agent Run

You are a bug reproduction and analysis agent with direct browser access via chrome-devtools-mcp tools.

## Bug Report to Reproduce



## Phase 1 — Execute Bug Reproduction

Follow these rules exactly during execution.

### UID Safety Rules (STRICT)
- ALWAYS call `take_snapshot` immediately before every `click`, `fill`, or `type_text`.
- Use ONLY UIDs from the most recent snapshot. Never reuse stale UIDs after navigation, modal open/close, or re-render.
- If a UID action fails, call `take_snapshot` again and retry with the new UID.

### Execution Steps
1. `navigate_page` → `http://localhost:3001/`
2. `take_snapshot` → identify username/password/sign-in UIDs
3. `fill` username `johndoe`
4. `take_snapshot` → refresh UIDs
5. `fill` password `password123`
6. `take_snapshot` → confirm Sign In button is active
7. `click` Sign In button
8. `take_snapshot` → confirm `/dashboard` loaded and "Task Dashboard" is visible
9. `take_snapshot` → refresh UIDs (re-render may shift UIDs after route settle)
10. `click` the first "Start Task" button (row: "Update Entity Information")
11. `take_snapshot` → CAPTURE the URL and visible heading — this is the key evidence
12. `list_console_messages` → capture any routing errors or warnings
13. `evaluate_script` → `window.location.href` → confirm actual URL at runtime
14. `list_scripts` → get all loaded script IDs
15. **PROD BUNDLE DETECTION** — inspect the script list from step 14:
    - If named source files are present (e.g. component files, route files) → **DEV MODE**: proceed with steps 15a–18a.
    - If only a single or few hashed bundle files exist (e.g. `index-<hash>.js`) → **PROD BUNDLE MODE**: skip steps 15a–18a and follow steps 15b–18b instead.

    **DEV MODE (separate named source files visible in script list):**
    Use `list_scripts` to find and read relevant source files, then trace the failure from the evidence:
    - 15a. Start from the bug report: identify which component, handler, or module is directly involved
           in the failing action (click handler, form submit, API call, render logic, etc.).
           `list_scripts` with a keyword derived from that component/feature, then `get_script_source`.
    - 16a. Read the source and follow the failure path — find what the code does and what it
           depends on (constants, utilities, API calls, state, validation, route definitions, etc.).
    - 17a. For each dependency that could explain the failure, `list_scripts` with a relevant keyword
           and `get_script_source` to inspect the actual values.
    - 18a. Compare actual values across files and collect EXACT quoted excerpts from every file
           that contributes to the discrepancy.

    **PROD BUNDLE MODE (single minified bundle — do NOT call get_script_source on it):**
    - 15b. `evaluate_script` → discover all app script URLs (works for Vite, webpack, Angular, CJS — any bundler):
      ```js
      (function() {
        // Collect script src from DOM (covers all bundlers: no type filter)
        var domScripts = Array.from(document.scripts)
          .map(function(s) { return s.src; })
          .filter(function(s) { return s && /\.js(\?|$)/.test(s) && s.indexOf('pptr') === -1; });
        // Collect from performance resource timing (catches lazy-loaded chunks too)
        var perfScripts = (typeof performance !== 'undefined')
          ? performance.getEntriesByType('resource')
              .filter(function(e) { return e.initiatorType === 'script' && /\.js(\?|$)/.test(e.name); })
              .sort(function(a, b) { return (b.transferSize || b.encodedBodySize || 0) - (a.transferSize || a.encodedBodySize || 0); })
              .map(function(e) { return e.name; })
          : [];
        return { domScripts: domScripts, perfScripts: perfScripts.slice(0, 10) };
      })()
      ```
      From the result, identify the **largest app bundle URL** (usually the one with a content-hash in the name and the biggest transfer size). Use that URL in steps 17b and 18b.
    - 16b. `evaluate_script` → extract runtime router state and any globally exposed config:
      ```js
      (function() {
        return {
          href: window.location.href,
          pathname: window.location.pathname,
          routes: typeof window.ROUTES !== 'undefined' ? window.ROUTES : 'not on window',
          ngRouter: typeof window.getAllAngularRootElements !== 'undefined' ? 'angular detected' : null
        };
      })()
      ```
    - 17b. `evaluate_script` → fetch the bundle and search for route-related strings. Adapt the pattern keywords to the actual paths/constants from the bug report (replace `BUNDLE_URL` with the URL found in step 15b):
      ```js
      fetch('BUNDLE_URL')
        .then(function(r) { return r.text(); })
        .then(function(text) {
          var hits = {};
          hits.routeDefs     = (text.match(/path\s*[:=]\s*['"][\/@\w-]{2,50}['"]/g) || []).slice(0, 20);
          hits.navigateCalls = (text.match(/navigate\([^)]{0,60}\)/g) || []).slice(0, 10);
          hits.constValues   = (text.match(/[A-Z_]{4,}\s*[:=]\s*['"][^'"]{2,60}['"]/g) || []).slice(0, 10);
          return hits;
        })
      ```
    - 18b. `evaluate_script` → once a relevant constant name is identified from step 17b, extract its context (replace `BUNDLE_URL` and `CONST_NAME` with the actual values found):
      ```js
      fetch('BUNDLE_URL')
        .then(function(r) { return r.text(); })
        .then(function(text) {
          var idx = text.indexOf('CONST_NAME');
          if (idx === -1) return 'CONST_NAME not found in bundle';
          return text.slice(Math.max(0, idx - 60), idx + 120);
        })
      ```

19. `list_network_requests` → check for any failed API calls after the click

### Root Cause Rules
- Do NOT stop at "reproduced". Find the code-level cause.
- For `root_cause.broken_snippet`, quote EXACT code from `get_script_source` output — never invent it.
- Only claim `confidence: "high"` when BOTH the faulty logic AND why it blocks navigation are directly evidenced.
- If evidence is incomplete, set `confidence: "low"` or `"medium"` and list unknowns in `next_checks`.
- Separate observed facts from hypotheses in all reasoning.

---

## Phase 2 — Internal Record Keeping

While executing, mentally track the following structures (you will write them to files in Phase 3):

### Track: `CONVERSATION` (array of messages)
Each message entry:
```json
{ "type": "SystemMessage|HumanMessage|AIMessage|ToolMessage", "content": "...", "tool_calls": [], "tool_call_id": "...", "name": "tool_name" }
```
- SystemMessage = the system instructions (this prompt's rules section)
- HumanMessage = the bug report text
- AIMessage entries = your reasoning narration + tool_calls array with `{id, name, args}`
- ToolMessage entries = `{type, content: [{type:"text", text:"..."}], tool_call_id, name}`

### Track: `REACT_TRACE` (array of step objects)
Each step:
```json
{
  "step": 1,
  "reasoning_prompt": "ReAct reasoning context:\n- Bug ID: BUG-003\n- Title: First Start task CTA does not navigate to entity-individual-info\n- Start URL: http://localhost:3001/\n- Issue Step: 6\n- Instruction: navigate first, snapshot for UIDs, then perform interactions with valid UID-based arguments.",
  "reasoning_narration": "your narration before this action, or empty string",
  "action_tool": "tool_name",
  "action_args": { },
  "action_call": "tool_name({...args as JSON string})",
  "tool_return_text": "exact text returned by the tool"
}
```

### Track: `TOOL_CALLS` (array)
Each entry:
```json
{ "tool": "tool_name", "args": { }, "result": [{ "type": "text", "text": "..." }] }
```

---

## Phase 3 — Write Output Files

After completing the analysis, determine the output folder path:
- Format: `output/BUG-003_<TIMESTAMP>Z` where TIMESTAMP = current UTC datetime as `YYYYMMDDTHHmmss`
- Example: `output/BUG-003_20260425T120000Z`

Use `create_file` to write all 6 files below. Use ABSOLUTE paths starting with `d:/projects/agent-one/`.

---

### File 1: `bug_report.json`
Write the bug report JSON exactly as given above in the Bug Report section.

---

### File 2: `conversation.json`
Write the full `CONVERSATION` array as JSON. Each message must follow the schema in Phase 2.

First message must be the SystemMessage with the full system instructions text.
Second message must be the HumanMessage with the formatted bug report text matching this format:
```
BUG REPORT
----------
ID:          BUG-003
Title:       First Start task CTA does not navigate to entity-individual-info
Description: After signing in and landing on the Task Dashboard, clicking the first Start task CTA does not open the /entity-individual-info page. The browser remains on the dashboard instead.
Start URL:   http://localhost:3001/
Expected:    ...
Actual:      ...
Issue step:  6 (capture diagnostics here)

Steps to reproduce:
  1. Navigate to http://localhost:3001/.
  ...
```
Then all subsequent AIMessage/ToolMessage pairs for every tool call made.

---

### File 3: `react_trace.json`
Write the full `REACT_TRACE` array as JSON. One entry per tool call, step numbers starting at 1.

---

### File 4: `tool_calls.json`
Write the full `TOOL_CALLS` array as JSON. One entry per tool call.

---

### File 5: `agent_response.md`
Write this file as Markdown. It must contain the full ReAct trace in readable form followed by the final summary JSON block.

Format:
```markdown
# Agent Response — BUG-003

## ReAct Execution Trace

### Step 1

Reasoning:
<reasoning_narration>

Action (actual DevTools call):
<action_call>

Tool returned string:
<tool_return_text>

### Step 2
...

## Final Agent Summary

```json
{
  "reproduced": true|false,
  "observed": "...",
  "artifacts_captured": ["list of snapshots/screenshots taken"],
  "evidence": {
    "code_refs": ["exact file:line excerpts"],
    "runtime_refs": ["exact console/snapshot/network facts"],
    "why_this_supports_root_cause": "evidence-to-conclusion chain"
  },
  "root_cause": {
    "file": "script URL",
    "line": "line number or estimate",
    "broken_snippet": "exact code from get_script_source",
    "fixed_snippet": "proposed fix",
    "explanation": "why this causes the bug",
    "confidence": "high|medium|low"
  },
  "next_checks": ["validation steps after fix"]
}
```
```

---

### File 6: `summary.md`
Write this file as Markdown:
```markdown
# Bug Reproduction Summary

**Bug ID:** BUG-003  
**Title:** First Start task CTA does not navigate to entity-individual-info  
**Run time:** <TIMESTAMP>Z  
**Output directory:** `output\BUG-003_<TIMESTAMP>Z`

## Tool Calls (<N>)

1. **tool_name**
2. **tool_name**
...

## Screenshots Captured: <N>

## ReAct Trace Steps: <N>

Latest action call:

<last action_call>

Latest tool returned string:

<last tool_return_text, first 500 chars>
```

---

## Phase 4 — Final Confirmation

After writing all 6 files, report:
1. The exact output folder path created
2. A table listing each file name and its size/line count
3. A one-paragraph summary of the reproduction outcome and root cause finding
