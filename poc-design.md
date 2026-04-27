# Agent PoC Design — Proof of Concept Specification (Revised)

> **Purpose:** Define a minimal, testable implementation that validates the core bug-fixing approach before building the full v1 system.
>
> **Key Question:** Can an LLM agent effectively debug production minified JavaScript (6.6MB bundles) by leveraging Chrome's built-in parsing and using two-phase runtime inspection?
>
> **📘 Companion Document:** See [`poc-design-impl.md`](poc-design-impl.md) for complete implementation guide (project architecture, entry point, LangGraph setup, tool integration, etc.). This document defines WHAT to build; that document defines HOW to build it.

---

## Background — Why PoC First?

The full design (documented in `agent-design-prompt.md`) defines S1-S13 with extensive infrastructure: LanceDB cache, fingerprinting, monitoring agents, dashboards, security controls, etc.

**Problem:** We're about to invest significant effort in infrastructure without proving the core approach works.

**Solution:** Build a PoC that tests the fundamental hypothesis with minimal infrastructure.

---

## Production Reality Check

**Initial Assumptions (WRONG):**
- 280KB bundles
- 50K AST nodes
- "Few seconds" to parse

**Actual Production Scale:**
- **6.6MB total bundles** (main.js 1.76M, vendor.js 1.97M, wfui.js 2.90M, runtime.js 2.7K)
- **800K-1.5M AST nodes** per bundle
- **20-45 seconds** to parse with Babel/Acorn
- **400MB-1.2GB** storage for full AST

**Conclusion:** Custom AST parsing is NOT viable for production-scale bundles. Use Chrome's existing parsed state instead.


---

## PoC Core Hypothesis (Revised)

**Can we debug production bugs by:**
1. **Using Chrome as the parser** — Query Chrome for breakpoint locations, scripts, and call stacks (no custom AST parsing)
2. **Two-phase debugging** — Observe first (no breakpoints), then analyze, then debug selectively
3. **Async flow tracing** — Intercept all async operations (fetch, XHR, addEventListener) to track race conditions and saga bugs
4. **Architectural fingerprinting** — Detect framework patterns from Chrome's script sources (React signatures, Redux patterns, etc.)
5. **Enable/disable breakpoints** — Set all breakpoints upfront (disabled), enable only when needed (no repeated add/remove)
6. **Selective timeline recording** — Record only issue_step ± 1 step (not all steps), reduce timeline size by 60-70%
7. **On-demand beautification** — Use jsbeautifier only when displaying code (not all 6.6MB upfront)
8. **Source mapping via symbols** — Grep source repo for minified function names, string literals, and architectural markers

**If this works on 3 different bug types (including async/saga bugs), the approach is sound. Then build infrastructure.**

---

## PoC Scope — What's Included

### Workflow: Two-Phase S1 → S6

```
┌─────────────────────────────────────────────────────┐
│  S1 — Bug Reception (simplified)                    │
│  - Read JSON from CLI argument                      │
│  - Hardcoded field names (no alias mapping)         │
│  - Manual validation, print error on missing fields │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S2 — Reproduction (Observe Phase)                  │
│  - Use chrome-devtools-mcp tools                    │
│  - Execute steps literally                          │
│  - NO BREAKPOINTS SET (observe only)                │
│  - Capture: screenshot, console, HAR, DOM snapshot  │
│  - Selective timeline recording:                    │
│    • ONLY record issue_step ± 1 step                │
│    • Skip timeline for other steps                  │
│  - Intercept async operations (all steps):          │
│    • window.fetch, XMLHttpRequest                   │
│    • addEventListener                               │
│    • Promise, setTimeout, requestAnimationFrame     │
│  - Single attempt (no retries)                      │
│  - LLM decides if reproduced (reasoning)            │
│  - Output: Observations stored in SQLite            │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S3 — Architectural Discovery (Chrome-First)        │
│  - List all scripts using Chrome:                   │
│    • chrome-devtools-mcp: list_scripts              │
│  - For each script, query breakpoint locations:     │
│    • chrome-devtools-mcp: getPossibleBreakpoints    │
│    • Returns: {line, column} array (FREE AST!)      │
│  - Download script sources via Chrome               │
│  - Scan sources for architectural patterns:         │
│    • Framework: React.createElement, Vue.createApp  │
│    • State: Redux.createStore, MobX.observable      │
│    • Saga: takeEvery, takeLatest, yield*           │
│    • Thunk: dispatch(async, getState               │
│  - Store architectural fingerprint in SQLite        │
│  - Output: Framework, state mgmt, side effects ID'd │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S3.5 — Async Flow Analysis (NEW)                  │
│  - Read intercepted async operations from SQLite     │
│  - Correlate by timestamp + call stack:             │
│    • Which fetch triggered which saga?              │
│    • Which addEventListener fired which handler?    │
│    • Which Promise.then led to state update?        │
│  - Build async flow DAG:                            │
│    User Click → Event Handler → Action Dispatch     │
│    → Saga Watcher → API Call → Response Handler    │
│    → Reducer → Component Re-render                  │
│  - Identify suspicious flows:                       │
│    • Race conditions (overlapping requests)         │
│    • Missing handlers (fetch with no response)      │
│    • Out-of-order execution (timestamp violations)  │
│  - Output: Async flow map + anomalies               │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S4 — Strategic Debugging (Setup Phase)             │
│  - LLM analyzes:                                    │
│    • Architecture fingerprint                       │
│    • Async flow anomalies                           │
│    • Bug description + user report                  │
│  - Reason about likely root cause:                  │
│    "Form bug in Redux-Saga app with race condition  │
│     → Check saga watcher, API call, reducer flow"   │
│  - Query Chrome for possible breakpoint locations:  │
│    • Search for function patterns in sources        │
│    • Get line numbers from getPossibleBreakpoints   │
│  - Set ALL breakpoints UPFRONT (DISABLED):          │
│    • chrome-devtools-mcp: set_breakpoint(disabled)  │
│    • Component handlers (onClick, onSubmit)         │
│    • Saga watchers (takeEvery lines)               │
│    • Reducers (action.type switch cases)           │
│    • API call sites (fetch, XHR)                    │
│  - Output: Breakpoints set, ready for debug phase   │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S5 — Targeted Debugging (Debug Phase)              │
│  - Re-run ONLY issue_step:                          │
│    • Enable specific breakpoints                    │
│    • chrome-devtools-mcp: set_breakpoint_condition  │
│  - Selective timeline recording:                    │
│    • Record issue_step ± 1 only                     │
│  - When breakpoint hits:                            │
│    • Capture call stack                             │
│    • Inspect variables (evaluate_expression)        │
│    • Beautify code on-demand (jsbeautifier)         │
│    • Store observations in SQLite                   │
│  - LLM analyzes observations:                       │
│    • Variable values at breakpoint                  │
│    • Call stack context                             │
│    • Async flow correlation                         │
│  - Iterate: Enable next breakpoint if needed        │
│  - Repeat until root cause found                    │
│  - Output: Root cause + evidence                    │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S6 — Source Mapping (symbol search)                │
│  - Read findings from SQLite:                       │
│    • Minified function names from call stack        │
│    • Variable names from observations               │
│    • String literals from sources                   │
│    • Architectural markers (Redux action types)     │
│  - Clone repo (hardcoded branch, no commit pinning) │
│  - Grep for discovered symbols:                     │
│    • Function names                                 │
│    • Action type strings                            │
│    • Component display names                        │
│  - LLM reads candidate files                        │
│  - Identify exact bug location in source            │
│  - Output: source file + line range                 │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S7 — Fix Generation                                │
│  - LLM reads source context around bug location     │
│  - Reads async flow analysis (if applicable)        │
│  - Generates unified diff based on runtime evidence │
│  - Apply diff with `patch` or direct file write     │
│  - Output: patched source files                     │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌─────────────────────────────────────────────────────┐
│  S8 — Verification (basic)                          │
│  - Re-run reproduction steps                        │
│  - Compare: does bug still reproduce?               │
│  - Output: pass/fail + evidence                     │
└──────────────────┬──────────────────────────────────┘
                   ↓
                 OUTPUT
              Simple markdown report
```

---

## Key Design Changes from Original PoC

### ✅ APPROVED CHANGES

1. **Chrome-First Approach (S3)**
   - **Before:** Custom AST parsing with Babel/Acorn (20-45 seconds, 400MB-1.2GB storage)
   - **After:** Use Chrome's `getPossibleBreakpoints` + script sources (instant, ~50MB storage)
   - **Rationale:** Production bundles are 6.6MB, not 280KB. Chrome already parsed them.

2. **Async Flow Tracer (S3.5 - NEW)**
   - **Before:** Not included
   - **After:** Comprehensive async operation tracking + correlation engine
   - **Rationale:** Race conditions and saga bugs require full async flow visibility

3. **Two-Phase Workflow (S2, S4, S5)**
   - **Before:** Single-phase (set breakpoints, run once)
   - **After:** Observe (no breakpoints) → Analyze → Setup (disabled breakpoints) → Debug (enable selectively)
   - **Rationale:** More reliable, less debugger noise, better LLM context

4. **Enable/Disable Breakpoints (S4, S5)**
   - **Before:** Add/remove breakpoints repeatedly
   - **After:** Set all upfront (disabled), enable/disable as needed
   - **Rationale:** Chrome API is faster/more reliable for condition changes than add/remove

5. **Selective Timeline Recording (S2, S5)**
   - **Before:** Record all steps (400-700 events, 1-3MB)
   - **After:** Record only issue_step ± 1 step (150-300 events, 300KB-1MB)
   - **Rationale:** 60-70% size reduction, faster processing, still captures critical context

6. **On-Demand Beautification (S5)**
   - **Before:** Not specified
   - **After:** Use `jsbeautifier` only when displaying code to user
   - **Rationale:** Beautifying 6.6MB is slow; beautify only specific functions on-demand

7. **Browser API Interception (S2)**
   - **Before:** Rely on React DevTools hooks
   - **After:** Intercept `window.fetch`, `XMLHttpRequest.prototype`, `addEventListener`
   - **Rationale:** Always available in production (hooks may not be)

---

## Chrome DevTools Protocol (CDP) — Core APIs

### S3 — Script Discovery & Breakpoint Locations

```javascript
// List all scripts loaded in page
chrome-devtools-mcp: list_scripts()
// Returns: [{scriptId, url, source}]

// Get possible breakpoint locations (FREE AST!)
chrome-devtools-mcp: getPossibleBreakpoints(scriptId, start, end)
// Returns: [{line, column}] - All valid breakpoint locations
// This is Chrome's parsed breakpoint map - no need for custom AST!
```

### S4 — Breakpoint Setup (Disabled)

```javascript
// Set breakpoint (disabled initially)
chrome-devtools-mcp: set_breakpoint(scriptId, line, column, {
  condition: "false",  // Disabled
  enabled: false
})

// Later: Enable breakpoint by updating condition
chrome-devtools-mcp: set_breakpoint_condition(breakpointId, {
  condition: "",  // Empty = always break
  enabled: true
})
```

### S5 — Runtime Inspection

```javascript
// When breakpoint hits:
chrome-devtools-mcp: get_pause_info()
// Returns: {callFrames, asyncStackTrace}

// Inspect variables
chrome-devtools-mcp: evaluate_expression(expression, callFrameId)
// Example: evaluate_expression("payload", callFrameId)
// Returns: {type: "object", value: {...}}

// Get script source (for beautification)
chrome-devtools-mcp: get_script_source(scriptId)
// Returns: minified source (then beautify with jsbeautifier)
```

---

## SQLite Schema (Simplified)

### Why Simplified?

**Before:** Full AST storage (ast_nodes, scopes, functions, variables)
**After:** Store only Chrome's outputs + observations

**Rationale:** Chrome already parsed the code. We just store breakpoint locations, observations, and async flows.

```sql
-- Scripts discovered from Chrome
CREATE TABLE scripts (
    id INTEGER PRIMARY KEY,
    script_id TEXT UNIQUE,  -- Chrome's scriptId
    url TEXT,
    hash TEXT,
    size_bytes INTEGER,
    type TEXT,  -- 'app', 'vendor', 'runtime'
    discovered_at TIMESTAMP
);

-- Possible breakpoint locations from Chrome
CREATE TABLE breakpoint_locations (
    id INTEGER PRIMARY KEY,
    script_id TEXT,
    line INTEGER,
    column INTEGER,
    FOREIGN KEY (script_id) REFERENCES scripts(script_id)
);

CREATE INDEX idx_breakpoint_loc ON breakpoint_locations(script_id, line);

-- Architectural fingerprint (discovered patterns)
CREATE TABLE architecture (
    id INTEGER PRIMARY KEY,
    key TEXT UNIQUE,  -- 'framework', 'state_management', 'side_effects'
    value TEXT,  -- 'React', 'Redux', 'Redux-Saga'
    evidence TEXT,  -- JSON array of script_ids + line numbers
    confidence REAL  -- 0.0 to 1.0
);

-- Async operations intercepted during observe phase
CREATE TABLE async_operations (
    id INTEGER PRIMARY KEY,
    timestamp REAL,  -- Microsecond precision
    operation_type TEXT,  -- 'fetch', 'xhr', 'addEventListener', 'promise'
    initiator TEXT,  -- Call stack when initiated
    url TEXT,  -- For fetch/xhr
    event_type TEXT,  -- For addEventListener
    status TEXT,  -- 'initiated', 'completed', 'failed'
    duration_ms REAL,
    request_data TEXT,  -- JSON
    response_data TEXT,  -- JSON
    correlation_id TEXT  -- Link request → response
);

CREATE INDEX idx_async_timestamp ON async_operations(timestamp);
CREATE INDEX idx_async_correlation ON async_operations(correlation_id);

-- Async flow graph (computed from async_operations)
CREATE TABLE async_flows (
    id INTEGER PRIMARY KEY,
    flow_name TEXT,  -- 'Form Submit Flow', 'Dashboard Load Flow'
    start_operation_id INTEGER,
    end_operation_id INTEGER,
    operations TEXT,  -- JSON array of async_operation ids in order
    anomalies TEXT,  -- JSON array of detected issues
    FOREIGN KEY (start_operation_id) REFERENCES async_operations(id),
    FOREIGN KEY (end_operation_id) REFERENCES async_operations(id)
);

-- Breakpoints set during setup phase
CREATE TABLE breakpoints (
    id INTEGER PRIMARY KEY,
    breakpoint_id TEXT UNIQUE,  -- Chrome's breakpointId
    script_id TEXT,
    line INTEGER,
    column INTEGER,
    strategy TEXT,  -- 'component_handler', 'saga_watcher', 'reducer'
    enabled BOOLEAN,
    condition TEXT,
    FOREIGN KEY (script_id) REFERENCES scripts(script_id)
);

-- Runtime observations (captured during debug phase)
CREATE TABLE runtime_observations (
    id INTEGER PRIMARY KEY,
    timestamp TIMESTAMP,
    breakpoint_id TEXT,
    call_stack TEXT,  -- JSON array
    async_stack_trace TEXT,  -- JSON array (from CDP)
    variables_inspected TEXT,  -- JSON object
    source_snippet TEXT,  -- Beautified code around breakpoint
    finding TEXT,  -- What we learned
    FOREIGN KEY (breakpoint_id) REFERENCES breakpoints(breakpoint_id)
);

-- Source mapping results (grep hits)
CREATE TABLE source_mappings (
    id INTEGER PRIMARY KEY,
    minified_symbol TEXT,
    source_file TEXT,
    source_line INTEGER,
    confidence REAL
);

-- Timeline recording (selective - only issue_step ± 1)
CREATE TABLE timeline_events (
    id INTEGER PRIMARY KEY,
    step_number INTEGER,  -- Which reproduction step
    timestamp REAL,
    event_type TEXT,
    event_data TEXT  -- JSON
);

CREATE INDEX idx_timeline_step ON timeline_events(step_number);
```

---

## Browser API Interception (S2)

### Why Intercept?

**Problem:** Production apps don't expose internal APIs (no `store.dispatch`, no React DevTools hooks)
**Solution:** Intercept browser APIs that ALL apps must use (fetch, XHR, addEventListener)

### Interception Code (Injected at Page Load)

```javascript
// Inject this script into page before reproduction starts
(function() {
  const intercepted = [];
  
  // Intercept fetch
  const originalFetch = window.fetch;
  window.fetch = function(...args) {
    const correlationId = Date.now() + Math.random();
    intercepted.push({
      type: 'fetch',
      timestamp: performance.now(),
      url: args[0],
      initiator: new Error().stack,
      correlationId,
      status: 'initiated'
    });
    
    return originalFetch.apply(this, args).then(response => {
      intercepted.push({
        type: 'fetch',
        timestamp: performance.now(),
        correlationId,
        status: 'completed',
        responseStatus: response.status
      });
      return response;
    }).catch(error => {
      intercepted.push({
        type: 'fetch',
        timestamp: performance.now(),
        correlationId,
        status: 'failed',
        error: error.message
      });
      throw error;
    });
  };
  
  // Intercept XHR
  const originalXHROpen = XMLHttpRequest.prototype.open;
  const originalXHRSend = XMLHttpRequest.prototype.send;
  
  XMLHttpRequest.prototype.open = function(method, url) {
    this._intercepted = {
      type: 'xhr',
      timestamp: performance.now(),
      method,
      url,
      initiator: new Error().stack,
      correlationId: Date.now() + Math.random()
    };
    return originalXHROpen.apply(this, arguments);
  };
  
  XMLHttpRequest.prototype.send = function() {
    if (this._intercepted) {
      intercepted.push({...this._intercepted, status: 'initiated'});
      
      this.addEventListener('load', () => {
        intercepted.push({
          type: 'xhr',
          timestamp: performance.now(),
          correlationId: this._intercepted.correlationId,
          status: 'completed',
          responseStatus: this.status
        });
      });
      
      this.addEventListener('error', () => {
        intercepted.push({
          type: 'xhr',
          timestamp: performance.now(),
          correlationId: this._intercepted.correlationId,
          status: 'failed'
        });
      });
    }
    return originalXHRSend.apply(this, arguments);
  };
  
  // Intercept addEventListener
  const originalAddEventListener = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function(type, handler, options) {
    intercepted.push({
      type: 'addEventListener',
      timestamp: performance.now(),
      eventType: type,
      target: this.toString(),
      initiator: new Error().stack
    });
    
    const wrappedHandler = function(event) {
      intercepted.push({
        type: 'eventFired',
        timestamp: performance.now(),
        eventType: type,
        target: this.toString()
      });
      return handler.call(this, event);
    };
    
    return originalAddEventListener.call(this, type, wrappedHandler, options);
  };
  
  // Expose to agent
  window.__AGENT_INTERCEPTED__ = intercepted;
})();
```

### Retrieving Intercepted Data

```python
# After each step, read intercepted async operations
intercepted = page.evaluate("() => window.__AGENT_INTERCEPTED__")

# Store in SQLite
for op in intercepted:
    db.execute('''
        INSERT INTO async_operations 
        (timestamp, operation_type, url, event_type, status, 
         initiator, correlation_id, request_data, response_data)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (op['timestamp'], op['type'], op.get('url'), op.get('eventType'),
          op['status'], op['initiator'], op.get('correlationId'),
          json.dumps(op.get('requestData')), json.dumps(op.get('responseData'))))
```


---

## S3.5 — Async Flow Tracer Implementation

### Correlation Engine

```python
def analyze_async_flows(db):
    """
    Build async flow DAG from intercepted operations.
    Correlate operations by timestamp, call stack, and correlation IDs.
    """
    
    # 1. Get all async operations, ordered by timestamp
    operations = db.execute('''
        SELECT * FROM async_operations
        ORDER BY timestamp ASC
    ''').fetchall()
    
    # 2. Build flows by correlation_id
    flows = {}
    for op in operations:
        if op['correlation_id']:
            if op['correlation_id'] not in flows:
                flows[op['correlation_id']] = []
            flows[op['correlation_id']].append(op)
    
    # 3. Detect anomalies
    anomalies = []
    
    for correlation_id, ops in flows.items():
        # Check for race conditions: overlapping requests
        initiated_ops = [o for o in ops if o['status'] == 'initiated']
        completed_ops = [o for o in ops if o['status'] == 'completed']
        
        if len(initiated_ops) > 1:
            # Multiple requests with same correlation_id = potential race
            time_diff = initiated_ops[1]['timestamp'] - initiated_ops[0]['timestamp']
            if time_diff < 100:  # Within 100ms
                anomalies.append({
                    'type': 'race_condition',
                    'correlation_id': correlation_id,
                    'time_diff_ms': time_diff,
                    'operations': initiated_ops
                })
        
        # Check for missing responses
        if initiated_ops and not completed_ops:
            anomalies.append({
                'type': 'missing_response',
                'correlation_id': correlation_id,
                'initiated_at': initiated_ops[0]['timestamp']
            })
        
        # Check for out-of-order execution
        if len(ops) > 1:
            for i in range(len(ops) - 1):
                if ops[i]['timestamp'] > ops[i+1]['timestamp']:
                    anomalies.append({
                        'type': 'out_of_order',
                        'correlation_id': correlation_id,
                        'operations': [ops[i], ops[i+1]]
                    })
    
    # 4. Store flow analysis
    for correlation_id, ops in flows.items():
        db.execute('''
            INSERT INTO async_flows 
            (flow_name, start_operation_id, end_operation_id, operations, anomalies)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            f"Flow_{correlation_id}",
            ops[0]['id'],
            ops[-1]['id'],
            json.dumps([o['id'] for o in ops]),
            json.dumps([a for a in anomalies if a['correlation_id'] == correlation_id])
        ))
    
    return flows, anomalies
```

### Example: Saga Bug Detection

```python
def detect_saga_bug(db):
    """
    Identify saga-related bugs from async flow analysis.
    Common patterns:
    - Saga watcher not triggered (missing addEventListener)
    - Race condition in saga fork
    - API call in saga without error handling
    """
    
    # Check for Redux action dispatches without corresponding saga watchers
    actions_dispatched = db.execute('''
        SELECT * FROM async_operations
        WHERE operation_type = 'addEventListener'
        AND event_type LIKE '%REDUX%'
    ''').fetchall()
    
    saga_watchers = db.execute('''
        SELECT * FROM async_operations
        WHERE initiator LIKE '%takeEvery%'
        OR initiator LIKE '%takeLatest%'
    ''').fetchall()
    
    # Correlate action dispatch times with saga watcher times
    unhandled_actions = []
    for action in actions_dispatched:
        action_time = action['timestamp']
        
        # Look for saga watcher within 50ms after action
        handled = any(
            watcher['timestamp'] > action_time 
            and watcher['timestamp'] < action_time + 50
            for watcher in saga_watchers
        )
        
        if not handled:
            unhandled_actions.append(action)
    
    return unhandled_actions
```

---

## On-Demand Code Beautification

### Why On-Demand?

**Problem:** Beautifying all 6.6MB is slow (5-10 seconds)
**Solution:** Beautify only specific functions when needed

```python
import jsbeautifier

def beautify_code_at_breakpoint(script_source, line, context_lines=10):
    """
    Beautify only the code around a specific line.
    
    Args:
        script_source: Minified source from Chrome
        line: Line number where breakpoint hit
        context_lines: How many lines before/after to beautify
    
    Returns:
        Beautified code snippet (not entire file)
    """
    
    # 1. Extract rough range (minified lines are very long)
    lines = script_source.split('\n')
    start = max(0, line - 1)  # Minified often has 1 line
    end = min(len(lines), line + 1)
    snippet = '\n'.join(lines[start:end])
    
    # 2. Beautify just this snippet
    opts = jsbeautifier.default_options()
    opts.indent_size = 2
    beautified = jsbeautifier.beautify(snippet, opts)
    
    # 3. Return context around target line
    beautified_lines = beautified.split('\n')
    target_index = len(beautified_lines) // 2  # Rough middle
    context_start = max(0, target_index - context_lines)
    context_end = min(len(beautified_lines), target_index + context_lines)
    
    return '\n'.join(beautified_lines[context_start:context_end])

# Usage in S5 - when breakpoint hits
source = chrome_mcp.get_script_source(script_id)
readable_code = beautify_code_at_breakpoint(source, breakpoint_line, context_lines=15)
print(f"Breakpoint hit at:\n{readable_code}")
```

### Dependency Installation

```bash
pip install jsbeautifier
```

- **Size:** ~500KB
- **Startup time:** ~0.1s
- **No external service:** Runs locally
- **Well-maintained:** 10K+ GitHub stars

---

## What's Excluded from PoC

To keep the PoC minimal and focused on validating the core approach:

❌ **No cross-run persistence** — Each bug run creates its own SQLite DB, deleted after  
❌ **No LanceDB** — SQLite is sufficient for single-run analysis  
❌ **No vector embeddings** — Chrome's getPossibleBreakpoints + text search is precise enough  
❌ **No fingerprint cache** — No pre-computation across multiple bugs  
❌ **No Artifactory integration** — Fetch bundles from Chrome's loaded scripts only  
❌ **No retry loops** — Single reproduction attempt, single verification attempt  
❌ **No HAR mock server** — Verification against live app or manual check  
❌ **No PR creation** — Output is just a markdown report with fix diff  
❌ **No git fork workflow** — Clone main branch, apply fix locally  
❌ **No monitoring agent (S9)** — No drift/hallucination detection  
❌ **No cost tracking (S10)** — No token/compute tracking  
❌ **No dashboard (S11)** — CLI output only  
❌ **No timeouts (S12)** — No SLO enforcement  
❌ **No validators (S13)** — No schema validation on LLM outputs  
❌ **No failure reports (S8)** — Just print error and exit  
❌ **No alias mapping (S1)** — Hardcoded field names only  
❌ **No Babel/Acorn AST parsing** — Use Chrome's parsed state only

---

## PoC Success Criteria

### Test on 3 Bug Types

1. **Form Bug** (e.g., "Submit button doesn't trigger validation")
   - ✅ Can reproduce
   - ✅ Can identify form handler using Chrome's getPossibleBreakpoints
   - ✅ Can trace to Redux saga or validation logic via breakpoints
   - ✅ Can find root cause via two-phase debugging
   - ✅ Can map to source file via symbol grep
   - ✅ Can generate fix
   - ✅ Can verify fix works

2. **Async/Race Condition Bug** (e.g., "Double-click causes duplicate submission")
   - ✅ Can reproduce
   - ✅ Can detect race condition via async flow tracer
   - ✅ Can identify overlapping fetch/XHR calls
   - ✅ Can trace saga fork or Promise.all issue
   - ✅ Can find root cause
   - ✅ Can map to source
   - ✅ Can generate fix
   - ✅ Can verify fix

3. **Display Bug** (e.g., "Dashboard shows 'undefined' instead of user name")
   - ✅ Can reproduce
   - ✅ Can identify render function via architectural fingerprint
   - ✅ Can trace data flow (Redux selector, API response, etc.)
   - ✅ Can find root cause
   - ✅ Can map to source
   - ✅ Can generate fix
   - ✅ Can verify fix

### Minimum Success: 2 out of 3 bug types fully resolved

If PoC achieves this:
- ✅ **Core approach validated** — Chrome-first + two-phase + async flow works
- ✅ **Proceed to full v1** — Build infrastructure around proven approach

If PoC fails:
- ❌ **Approach needs rethinking** — Don't invest in infrastructure yet
- 🔍 **Analyze failure mode** — Which step failed? Why?
- 🔄 **Iterate on approach** — Fix methodology before scaling

---

## PoC Output Format

Simple markdown file per bug:

```markdown
# Bug Report: BUG-003
**Title:** Submit button doesn't trigger validation

## Reproduction (Observe Phase)
✅ Successfully reproduced
- Steps executed: [1, 2, 3, 4]
- Bug observed at step 4
- Evidence: Screenshot, console logs, HAR captured
- Timeline recorded: Step 3-5 only (selective)
- Async operations intercepted: 47 total

## Architectural Discovery
✅ Framework: React (confidence: 0.95)
✅ State Management: Redux (confidence: 0.88)
✅ Side Effects: Redux-Saga (confidence: 0.92)
Evidence: 23 scripts analyzed via Chrome

## Async Flow Analysis
✅ Detected 3 flows:
1. **Form Submit Flow** (12 operations)
   - User click → event handler → action dispatch → saga watcher → API call
   - Anomaly: Race condition detected (2 API calls within 45ms)
2. **Validation Flow** (5 operations)
   - Anomaly: Missing response handler
3. **Redux State Update Flow** (8 operations)

## Strategic Debugging (Setup Phase)
✅ Breakpoints set: 8 total (all disabled)
- Component: SubmitButton onClick (line 2847)
- Action: submitForm creator (line 15632)
- Saga: watchSubmitForm (line 42891)
- Saga: handleSubmit worker (line 42905)
- API: fetch call site (line 42912)
- Reducer: FORM_SUBMIT_SUCCESS case (line 8234)
- Reducer: FORM_SUBMIT_FAILURE case (line 8241)
- Selector: getFormState (line 19847)

## Targeted Debugging (Debug Phase)
✅ Step 4 re-run with breakpoints enabled
- Breakpoint 1 (onClick): Hit ✓
  - Variables: {event, formData: {name: "", email: "user@example.com"}}
  - Finding: `name` field is empty string (expected validation failure)
- Breakpoint 2 (action creator): Hit ✓
  - Variables: {payload: {name: "", email: "user@example.com"}}
  - Finding: Empty name passed to saga
- Breakpoint 3 (saga watcher): Hit ✓
  - Finding: Watcher triggered correctly
- Breakpoint 4 (saga worker): NOT HIT ✗
  - Finding: **ROOT CAUSE** — Saga worker has condition check:
    ```javascript
    if (payload.name && payload.email) { ... }
    ```
    Empty name causes early return, no validation error dispatched

## Source Mapping
✅ Mapped minified → source
- Minified function: `handleSubmit_a3f2` (line 42905)
- Source file: `src/sagas/formSaga.js` (line 42)
- Grep hits: 3 candidates, LLM selected correct file

## Fix Generated
```diff
--- a/src/sagas/formSaga.js
+++ b/src/sagas/formSaga.js
@@ -40,7 +40,7 @@
 function* handleSubmit(action) {
   const { payload } = action;
   
-  if (payload.name && payload.email) {
+  if (payload.email) {
+    if (!payload.name) {
+      yield put({ type: 'FORM_VALIDATION_ERROR', error: 'Name is required' });
+      return;
+    }
+    
     try {
       const response = yield call(api.submitForm, payload);
       yield put({ type: 'FORM_SUBMIT_SUCCESS', data: response });
```

## Verification
✅ Fix applied and tested
- Re-ran reproduction steps
- Bug no longer reproduces
- Validation error now displays correctly
```

---

## Implementation Timeline

### Revised Estimate: 10-12 days

| Phase | Tasks | Duration |
|---|---|---|
| **Day 1-2** | S1 (Bug Reception) + S2 (Reproduction - Observe Phase) | 2 days |
| | - CLI argument parsing | |
| | - chrome-devtools-mcp integration | |
| | - Browser API interception injection | |
| | - Selective timeline recording | |
| **Day 3-4** | S3 (Architectural Discovery - Chrome-First) | 2 days |
| | - list_scripts implementation | |
| | - getPossibleBreakpoints querying | |
| | - Architectural pattern detection | |
| | - SQLite schema setup | |
| **Day 5-7** | S3.5 (Async Flow Tracer) | 3 days |
| | - Async operation correlation engine | |
| | - Anomaly detection (race, missing response) | |
| | - Flow DAG construction | |
| | - Saga bug pattern detection | |
| **Day 8** | S4-S5 (Debugging - Setup + Debug Phases) | 1 day |
| | - Breakpoint setup (disabled) | |
| | - Enable/disable breakpoint logic | |
| | - Variable inspection | |
| | - jsbeautifier integration | |
| **Day 9** | S6-S7 (Source Mapping + Fix Generation) | 1 day |
| | - Symbol grep implementation | |
| | - LLM candidate file selection | |
| | - Diff generation | |
| **Day 10** | S8 (Verification) + Integration Testing | 1 day |
| | - Re-run reproduction | |
| | - Pass/fail logic | |
| | - End-to-end test on 1 bug | |
| **Day 11-12** | Testing on 3 Bug Types + Refinement | 2 days |
| | - Test form bug | |
| | - Test async/race bug | |
| | - Test display bug | |
| | - Bug fixes and refinements | |

**Buffer:** 1-2 days for unexpected issues

---

## Performance Metrics (Expected)

| Metric | Original Assumption | Production Reality | PoC Target |
|---|---|---|---|
| **Bundle Size** | 280KB | 6.6MB (3 files) | 6.6MB ✓ |
| **Parse Time** | "Few seconds" | 20-45 seconds (Babel) | <1 second (Chrome) |
| **AST Nodes** | 50K | 800K-1.5M | 0 (use Chrome) |
| **Storage** | ~50MB | 400MB-1.2GB | ~50MB |
| **Timeline Size** | 1-3MB (all steps) | 1-3MB | 300KB-1MB (selective) |
| **Breakpoints Set** | Dynamic (add/remove) | Dynamic (add/remove) | Static (enable/disable) |
| **Async Ops Tracked** | Not specified | Not specified | All (fetch, XHR, events) |
| **Total Time per Bug** | Unknown | Unknown | 2-5 minutes |

---

## Risk Mitigation

### Risk 1: Chrome API Limitations

**Risk:** Chrome's getPossibleBreakpoints might not give enough semantic info
**Mitigation:** 
- Supplement with architectural pattern detection (text search for React/Redux signatures)
- Use jsbeautifier to make sources human-readable for LLM analysis
- Fallback: Add lightweight AST parsing only for specific files (not all 6.6MB)

### Risk 2: Async Flow Tracer Overhead

**Risk:** Intercepting every async operation might slow down reproduction
**Mitigation:**
- Interception code is minimal (just logging, no heavy processing)
- Analysis happens after reproduction completes (not during)
- Selective recording: Only store operations during issue_step ± 1

### Risk 3: Source Mapping Failures

**Risk:** Grep might not find minified symbols in source
**Mitigation:**
- Use multiple symbol types: function names, string literals, action types, component names
- LLM reads multiple candidate files (not just top hit)
- Manual fallback: Ask user for source file hint if automated mapping fails

### Risk 4: PoC Timeline Overrun

**Risk:** 10-12 days might be optimistic
**Mitigation:**
- Prioritize S1-S5 (core debugging), defer S6-S8 (source mapping, fix, verify) if needed
- Test on simplest bug type first (display bug), then form, then async
- Document learnings even if partial success

---

## Failure Analysis Plan

If PoC fails, systematically analyze which step broke:

1. **Reproduction fails (S2)?**
   - Can't execute steps? → chrome-devtools-mcp integration issue
   - Can't detect bug? → LLM reasoning needs improvement
   - Timeline too large? → Selective recording not working

2. **Architectural discovery fails (S3)?**
   - Can't detect framework? → Pattern detection needs more signatures
   - Chrome API errors? → Handle edge cases (CSP, CORS, etc.)

3. **Async flow tracer fails (S3.5)?**
   - Can't correlate operations? → Improve correlation logic (timestamp tolerance, stack matching)
   - No anomalies detected? → Bug type doesn't involve async issues (OK, skip this step)

4. **Debugging fails (S4-S5)?**
   - Breakpoints don't hit? → Need better line number detection from Chrome
   - Variables not useful? → Need deeper call stack inspection
   - Breakpoint management fails? → Revert to add/remove strategy

5. **Source mapping fails (S6)?**
   - Can't find symbols? → Minified names too obfuscated, may need sourcemaps after all
   - Wrong file selected? → Improve LLM candidate selection logic

6. **Fix generation fails (S7)?**
   - Wrong fix? → Need more source context or better runtime evidence
   - Syntax errors? → Improve diff generation

7. **Verification fails (S8)?**
   - Can't reproduce again? → Env state issue (cookies, local storage)
   - Fix doesn't work? → Root cause analysis was wrong

---

## Key Learnings Expected from PoC

1. **Chrome-First Feasibility:**
   - Is getPossibleBreakpoints precise enough?
   - Can we avoid custom AST parsing entirely?
   - What semantic info is missing?

2. **Two-Phase Effectiveness:**
   - Does observe → analyze → debug work better than single-phase?
   - How much does selective recording help?
   - Is enable/disable breakpoints faster than add/remove?

3. **Async Flow Tracer Value:**
   - What % of bugs involve async issues?
   - Does correlation catch race conditions reliably?
   - Is saga bug detection accurate?

4. **LLM Reasoning Quality:**
   - Can LLM select right breakpoints from architectural context?
   - Can LLM analyze variable values effectively?
   - Can LLM generate correct fixes from runtime evidence?

5. **Production Scalability:**
   - Does 6.6MB bundle size break any assumptions?
   - Are there performance bottlenecks?
   - What optimizations are critical for v1?

---

## Architectural Analysis
**Framework:** React 18.2.0 (confidence: 0.95)
**State Management:** Redux + Redux-Saga (confidence: 0.92)
**Bundle Structure:**
- Components: lines 1000-44999
- Sagas: lines 45000-67000
- Reducers: lines 67001-78000

## Runtime Investigation

**Breakpoint 1:** Submit button onClick handler (line 12345)
- ✅ Hit successfully
- Call stack: [onClick_x7k9 → validateForm_w2q1 → submitHandler_a3f2]
- Variables observed:
  - `formData.email`: "" (EMPTY — suspicious!)
  - `formData.password`: "***" (populated correctly)

**Breakpoint 2:** Email input onChange handler (line 8901)
- ❌ Never hit
- Finding: Handler not being called when email input changes

**Breakpoint 3:** Component render where email input defined (line 7654)
- ✅ Hit successfully
- Finding: Email input's `onChange` prop is `undefined`
- **ROOT CAUSE IDENTIFIED:** onChange binding missing

## Source Mapping
**Minified location:** app.js:7654
**Source location:** src/components/LoginForm.jsx:45-52
**Culprit code:**
```jsx
<input
  type="email"
  value={email}
  // onChange={handleEmailChange}  ← COMMENTED OUT!
/>
```

## Fix Applied
```diff
--- a/src/components/LoginForm.jsx
+++ b/src/components/LoginForm.jsx
@@ -48,6 +48,7 @@
   <input
     type="email"
     value={email}
+    onChange={handleEmailChange}
   />
```

## Verification
✅ Fix verified
- Re-ran reproduction steps
- Bug no longer reproduces
- Email input now updates formData correctly
- Submit button triggers validation as expected

## Summary
**Status:** RESOLVED
**Root Cause:** Missing onChange prop binding on email input
**Fix:** Added `onChange={handleEmailChange}` to input element
**Time:** 4 minutes total (reproduction: 1m, debugging: 2m, fix: 1m)
```

---

## PoC Implementation Order

1. **Phase 1:** S1 + S2 (bug reception + reproduction) — 1 day
2. **Phase 2:** S3 (AST parsing + SQLite schema + architecture detection) — 2 days
3. **Phase 3:** S3.5 (AST queries + intelligent breakpoint placement) — 2 days
4. **Phase 4:** S4 (source mapping via grep) — 1 day
5. **Phase 5:** S5 + S6 (fix generation + verification) — 1 day
6. **Phase 6:** Test on 3 bug types, iterate — 2 days

**Total: ~9 days for working PoC**

---

## Next Steps After PoC

### If PoC succeeds (2/3 bugs resolved):

1. **Document learnings** — What worked? What didn't? What surprised us?
2. **Refine S3 approach** — Is AST parsing sufficient or do we need more?
3. **Plan v1 infrastructure:**
   - Migrate from per-run SQLite to persistent LanceDB cache
   - Add fingerprinting layer (Phase 0)
   - Add retry loops, failure handling
   - Add monitoring, cost tracking, dashboard
   - Address production gaps from reviews (S12, S13, etc.)

### If PoC fails or struggles:

1. **Analyze failure points:**
   - Can't reproduce? → S2 reproduction strategy needs work
   - Can't find relevant code? → S3 architectural discovery insufficient
   - Breakpoints never hit? → S3.5 debugging strategy wrong

## Files Created During PoC

```
poc-working/
  BUG-003_20260425/
    bug_report.json              # Input
    working_memory.db            # SQLite with observations + async flows
    screenshots/
      step_1.png
      step_2.png
      step_3.png
      step_4_bug_reproduced.png
    timeline/                    # Selective - only issue_step ± 1
      step_3_timeline.json
      step_4_timeline.json
      step_5_timeline.json
    async_operations.json        # Intercepted fetch/XHR/events
    breakpoints.json             # All breakpoints set (disabled)
    report.md                    # Final output
```

Note: No bundle files stored (use Chrome's loaded scripts directly)

---

## Dependencies

### Python Packages

```bash
pip install jsbeautifier  # Code beautification (on-demand)
```

### MCP Servers

- **chrome-devtools-mcp**: Already integrated
  - Required tools: `list_scripts`, `getPossibleBreakpoints`, `set_breakpoint`, `set_breakpoint_condition`, `evaluate_expression`, `get_script_source`

### No Additional Dependencies

❌ No Babel (custom AST parsing removed)
❌ No Acorn (custom AST parsing removed)
❌ No LanceDB (using SQLite only)
❌ No embeddings model (no vector search)

---

## Relationship to Full Design

This PoC is a **subset** of the full S1-S13 design:

| PoC | Full Design (v1) |
|---|---|
| Per-run SQLite | Persistent LanceDB cache |
| Chrome's getPossibleBreakpoints | Phase 0 pre-computed fingerprints |
| Text search for patterns | Semantic vector search |
| Single attempt | Retry loops with history |
| Basic verification | HAR mock server + test suite |
| Markdown report | PR creation + dashboard |
| CLI only | WebSocket + React dashboard |
| No monitoring | S9 drift detection |
| No cost tracking | S10 full org cost model |
| No timeouts | S12 SLO enforcement |
| No validators | S13 schema validation |
| Two-phase workflow | Optimized multi-phase with learning |
| Manual breakpoint strategy | ML-driven breakpoint selection |
| Selective timeline (issue_step ± 1) | Full timeline with compression |
| On-demand beautification | Cached beautified sources |

**PoC validates the core methodology. Full design adds production-grade infrastructure.**

---

## Comparison: Original vs Revised PoC

| Aspect | Original PoC | Revised PoC | Change Rationale |
|---|---|---|---|
| **Parsing** | Babel/Acorn (20-45s) | Chrome getPossibleBreakpoints (<1s) | Production bundles are 6.6MB, not 280KB |
| **Storage** | Full AST (400MB-1.2GB) | Breakpoint locations + observations (~50MB) | 90% size reduction, same utility |
| **Workflow** | Single-phase | Two-phase (observe → debug) | More reliable, better LLM context |
| **Breakpoints** | Add/remove dynamically | Set all upfront (disabled), enable selectively | Faster, more reliable Chrome API usage |
| **Timeline** | All steps (1-3MB) | Issue_step ± 1 only (300KB-1MB) | 60-70% size reduction, still captures context |
| **Async Tracking** | Not included | Comprehensive async flow tracer | Race conditions and saga bugs need full visibility |
| **Beautification** | Not specified | jsbeautifier (on-demand only) | Beautifying 6.6MB is slow; on-demand is fast |
| **Instrumentation** | React DevTools hooks | Browser API interception (fetch, XHR, events) | Always available in production |
| **Timeline** | 8-10 days | 10-12 days | +1-3 days for async flow tracer |

---

## How to Resume PoC Work

If this conversation is lost or interrupted:

1. Load this file: `poc-design.md`
2. Review PoC scope and success criteria
3. Current status: **Revised design documented and approved, implementation not started**
4. Next action: **Implement S1 (bug reception) + S2 (reproduction with browser API interception)**
5. Key design principles:
   - Use Chrome as parser (no custom AST)
   - Two-phase workflow (observe → debug)
   - Async flow tracer for race conditions
   - Enable/disable breakpoints (not add/remove)
   - Selective timeline recording (issue_step ± 1 only)
   - On-demand beautification (jsbeautifier)

---

## Decision Log

### 2026-04-26: Major PoC Revision Approved (GO Decision)

**Context:** Discovered production bundles are 6.6MB (not 280KB), making original AST parsing approach unviable.

**Changes Approved:**
1. ✅ Chrome-first approach (S3): Use getPossibleBreakpoints instead of Babel/Acorn
2. ✅ Async flow tracer (S3.5 - NEW): Track fetch/XHR/addEventListener for race conditions
3. ✅ Two-phase workflow: Observe (no breakpoints) → Analyze → Setup → Debug
4. ✅ Enable/disable breakpoints: Set all upfront (disabled), enable selectively
5. ✅ Selective timeline: Record only issue_step ± 1 (not all steps)
6. ✅ On-demand beautification: jsbeautifier for specific functions only
7. ✅ Browser API interception: Always-available instrumentation

**Impact:**
- Parse time: 20-45s → <1s (98% improvement)
- Storage: 400MB-1.2GB → ~50MB (90-95% reduction)
- Timeline size: 1-3MB → 300KB-1MB (60-70% reduction)
- Implementation timeline: 8-10 days → 10-12 days (+1-3 days for async tracer)

**Rationale:** Original assumptions were based on 280KB bundles. Production reality (6.6MB) requires different approach. Chrome already parsed the code—use that instead of re-parsing.

---

**PoC design complete (revised). Ready to begin implementation.**

---

## Next: Implementation Guide

**This document defines WHAT to build. For HOW to build it, see:**

→ **[`poc-design-impl.md`](poc-design-impl.md)** — Complete implementation blueprint

Covers:
- Project architecture (component diagram)
- Entry point (`poc_runner.py` with CLI)
- LangGraph setup (state machine, nodes, edges)
- Tool integration (Chrome MCP wrappers)
- State management (TypedDict + SQLite)
- Complete code examples (S2, S3 nodes fully implemented)
- Dependencies and setup instructions

**Any AI tool (Claude, Devin, Copilot) can build the PoC from scratch using that guide.**
