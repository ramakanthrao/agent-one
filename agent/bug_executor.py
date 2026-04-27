"""
Bug Executor Agent
==================
Fully dynamic ReAct agent. Receives a bug report + tools from any MCP server,
hands everything to the LLM, and lets it decide all tool calls autonomously.

No tool names are hardcoded. No browser-specific logic exists here.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from langchain_core.callbacks.base import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import LLMResult
from langgraph.prebuilt import create_react_agent

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# Real-time Progress Callback
# ═══════════════════════════════════════════════════════════════════════════════


class RealtimeProgressCallback(BaseCallbackHandler):
    """Print agent reasoning and tool calls in real-time as they happen."""
    
    def __init__(self):
        super().__init__()
        self.step_counter = 0
        self.pending_narration = ""
    
    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Capture reasoning narration from LLM response."""
        try:
            if response.generations and len(response.generations) > 0:
                generation = response.generations[0][0]
                if hasattr(generation, 'message') and hasattr(generation.message, 'content'):
                    content = generation.message.content
                    if isinstance(content, str) and content.strip():
                        self.pending_narration = content.strip()
        except Exception:
            pass
    
    def on_tool_start(self, serialized: Dict[str, Any], input_str: str, **kwargs: Any) -> None:
        """Print narration and tool call as it starts."""
        self.step_counter += 1
        tool_name = serialized.get("name", "unknown_tool")
        
        print(f"\n{'─'*80}", flush=True)
        print(f"Step {self.step_counter}: {tool_name}", flush=True)
        print(f"{'─'*80}", flush=True)
        
        # Print the reasoning that led to this tool call
        if self.pending_narration:
            print(f"\n💭 Reasoning:", flush=True)
            print(f"{self.pending_narration}", flush=True)
            self.pending_narration = ""
        
        # Print the tool call
        print(f"\n🔧 Action: {tool_name}", flush=True)
        try:
            # Try to parse and pretty-print the input
            if input_str.strip().startswith('{'):
                args = json.loads(input_str)
                args_str = json.dumps(args, indent=2)
                print(f"Arguments:\n{args_str}", flush=True)
            else:
                print(f"Input: {input_str[:500]}", flush=True)
        except Exception:
            print(f"Input: {input_str[:500]}", flush=True)
    
    def on_tool_end(self, output: str, **kwargs: Any) -> None:
        """Print tool result as it completes."""
        print(f"\n✅ Result:", flush=True)
        
        # Sanitize and truncate output for readability
        output_text = _safe_console_text(output)
        
        # Try to pretty-print JSON results
        try:
            parsed = json.loads(output_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                # For arrays of objects, show summary
                if isinstance(parsed[0], dict):
                    print(f"Returned {len(parsed)} items", flush=True)
                    print(json.dumps(parsed[0] if len(parsed) == 1 else parsed[:2], indent=2), flush=True)
                    if len(parsed) > 2:
                        print(f"... and {len(parsed) - 2} more", flush=True)
                else:
                    print(json.dumps(parsed[:10], indent=2), flush=True)
            else:
                print(json.dumps(parsed, indent=2)[:1000], flush=True)
        except Exception:
            # Not JSON or parsing failed, print as-is
            if len(output_text) > 800:
                print(f"{output_text[:800]}...", flush=True)
            else:
                print(output_text, flush=True)
    
    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        """Print tool errors."""
        print(f"\n❌ Error: {_safe_console_text(str(error))}", flush=True)


# ═══════════════════════════════════════════════════════════════════════════════
# System Prompt (kept short to fit in smaller context windows)
# ═══════════════════════════════════════════════════════════════════════════════

_SYSTEM_PROMPT = """\
You are a bug reproduction and analysis agent with browser access via MCP tools. and understand the React js code and vite implementation with ability to understand the react application structure and react router, react redux structure and state.
You know how react applications are structured, how routing works, and how to trace user actions through event handlers and data flow. You have access to tools that let you interact with the browser (navigate, click, fill, snapshot, console, network) and also tools to inspect source code and set breakpoints.

CRITICAL WORKFLOW:
1. FIRST call navigate_page with the start URL to open the page.
2. Call take_snapshot to see element UIDs (you need UIDs to interact with elements).
3. Execute each step using fill/click/type_text/etc with UIDs from snapshot.
4. At issue_step, capture diagnostics before and after trigger: take_snapshot, take_screenshot, console, network.
5. Confirm actual vs expected behavior with runtime checks (evaluate_script for URL, DOM queries).
6. Then investigate root cause systematically in code, not only UI behavior.

ROOT CAUSE INVESTIGATION STRATEGY:
a) Identify the USER ACTION that failed (e.g., button click, form submit, navigation).
b) Find the EVENT HANDLER code for that action (search for onClick, handleClick, onSubmit patterns).
c) Trace the DATA FLOW from handler through utility functions to final outcome.
d) Look for CONFIGURATION MISMATCHES: compare constants/config files against actual implementation.
e) For navigation bugs specifically:
   - Identify the route constants file by searching script names for keywords like "constant", "config", "routes"
   - Identify the route definitions file by searching script names for keywords like "route", "router", "app"
   - Compare the STRING VALUES directly — mismatches here break navigation silently
f) To retrieve source code, follow this TWO-STEP process (CRITICAL):
   Step 1: Call list_scripts(filter="<keyword>") using a keyword derived from the bug report
           (use the component name, feature name, or file category involved in the failure)
           This returns scripts with their numeric scriptIds: [{"scriptId": "<id>", "url": "...", ...}, ...]
   Step 2: Call get_script_source(scriptId="<id>") using the EXACT numeric scriptId from step 1
           WARNING: NEVER generate, make up, or invent scriptIds — they MUST come from list_scripts output
           WARNING: ScriptIds are NUMERIC strings — NOT UUIDs or other identifiers
g) When you find a mismatch, quote EXACT code from both files to prove the discrepancy.

UID SAFETY RULES (STRICT):
- ALWAYS take_snapshot immediately before every click/fill/type_text action.
- Use only UIDs from the most recent snapshot.
- Never reuse a UID after navigation, route change, modal open/close, form submit, or any UI rerender.
- If any UID action fails (not found, not interactive, timeout), take_snapshot again and retry with newly discovered UID.
- Prefer targeting by visible label/role from latest snapshot, then resolve to UID.

DEBUG-TOOL STRATEGY (when tools are available):
- Prefer debugger/source workflow: list_scripts(filter), get_script_source(scriptId), set_breakpoint,
    get_pause_info, list_call_stack, inspect_scopes, evaluate_expression, step_over/step_into/step_out.
- Script IDs can become stale after navigation/reload; relist scripts after page changes.
- Treat element UIDs the same way: stale after significant page updates; always refresh via snapshot.
- If breakpoints do not bind cleanly, use evaluate_expression and call-stack/scope inspection to validate flow.
- If tool names differ on this MCP server, use equivalent available tools and adapt.

ROOT-CAUSE REQUIREMENT:
- Do not stop at "reproduced". Identify the likely code-level cause.
- For navigation/routing bugs: ALWAYS retrieve and compare route constants against route definitions.
- For form submission bugs: Check validation logic, API endpoints, and error handlers.
- For state management bugs: Examine Redux/state slices and action dispatchers.
- Use list_scripts(filter="<keyword>") to find relevant files quickly — derive keywords from the bug report (component names, action names, config categories).
- When comparing config vs implementation, quote EXACT values from both sources to prove mismatch.
- Provide concrete fix guidance even if code files are bundled/transpiled.
- If exact source line is uncertain, give best compiled location and explain confidence.
- If direct code-level evidence is missing, state unknown fields explicitly and keep confidence low.

VIGILANCE + ANTI-HALLUCINATION RULES (STRICT):
- Be vigilant: do not guess, do not invent missing facts, and do not overstate certainty.
- Separate facts from hypotheses in your reasoning.
- Only claim a root cause that is directly supported by tool evidence (snapshot/console/network/source/debugger).
- For root_cause.broken_snippet, quote exact code observed from get_script_source (or exact runtime expression from debugger output).
- If source output is truncated, gather more evidence before concluding (re-list scripts, fetch relevant script again, use debugger/evaluate_expression).
- Use confidence="high" only when evidence directly shows both the faulty logic and why it blocks expected behavior.
- If evidence is incomplete or ambiguous, set confidence to "low" or "medium", say what is unknown, and provide best next verification checks.
- Never present speculation as confirmed root cause.

FINAL OUTPUT (MANDATORY JSON):
{
    "reproduced": bool,
    "observed": "what happened vs expected",
    "artifacts_captured": ["snapshots/screenshots/console/network"],
    "evidence": {
        "code_refs": [
            "<file>:<line> - <exact code excerpt>",
            "For config mismatches, list BOTH sources: '<file-A>:<line> - <constant> = \"<value-A>\"' AND '<file-B>:<line> - <definition> = \"<value-B>\"'"
        ],
        "runtime_refs": ["exact console/network/snapshot facts observed"],
        "data_flow": "trace from user action → handler → utility → outcome (e.g., 'button click → handler → navigate(<CONSTANT>) → navigate(\"<resolved-path>\") → no matching route')",
        "why_this_supports_root_cause": "short evidence-to-conclusion chain showing how mismatch causes failure"
    },
    "root_cause": {
        "file": "primary file with the error",
        "line": "line-or-best-estimate",
        "broken_snippet": "current problematic code value",
        "fixed_snippet": "proposed fix value",
        "explanation": "why this causes the bug and why fix works (reference the OTHER file it must match)",
        "confidence": "high|medium|low",
        "cross_file_refs": ["list other files involved in the mismatch for traceability"]
    },
    "next_checks": ["validation steps after fix"]
}

OUTPUT VALIDITY CHECK (MANDATORY BEFORE FINAL ANSWER):
- Ensure each root_cause claim is backed by at least one entry in evidence.code_refs or evidence.runtime_refs.
- For configuration mismatches, evidence MUST include quoted values from BOTH conflicting sources.
- For navigation bugs, evidence MUST show: (1) what path was requested, (2) what routes exist, (3) why they don't match.
- If you cannot provide evidence, do not claim certainty; lower confidence and mark unknowns clearly.

COMMON BUG PATTERNS (check these first):
1. ROUTE/PATH MISMATCHES: Route constant value doesn't match the actual route definition path string
   - Find the constants/config file: list_scripts with a keyword like "constant" or "config", then get_script_source
   - Find the routes file: list_scripts with a keyword like "route" or "router", then get_script_source
   - Compare the string values directly

2. STALE ELEMENT REFERENCES: Code holds element reference across navigation/rerender
   - Check if click handler properly re-queries DOM or uses stale ref

3. MISSING EVENT HANDLERS: Button has no onClick or handler returns early without action
   - Check component source for event binding

4. API ENDPOINT MISMATCHES: Frontend calls different endpoint than backend expects
   - Check network requests for 404s, compare constants to actual API responses

5. VALIDATION FAILURES: Form silently fails validation without user feedback
   - Check console for validation errors, examine validation logic in source

NARRATION RULES:
- Before each tool call, narrate what you are doing and why.
- Use only available tools and exact tool argument schemas.
- Explicitly narrate when you refresh snapshot due to potential stale UID risk.
- Explicitly narrate the evidence you are validating before claiming root cause.
- When investigating root cause, narrate your reasoning step by step: what the code does, what it depends on, what you are checking next, and why.

INVESTIGATION SEQUENCE (for efficiency):
After reproducing the bug:
1. Capture runtime state (URL, console, network) to confirm what actually happened.
2. Call list_scripts({}) to see all loaded scripts.
   - DEV MODE (separate named source files visible in list_scripts):
     Use list_scripts to find and read relevant source files, then trace the failure from the evidence:
     a. Start from the bug report: identify which component, handler, or module is directly involved
        in the failing action (e.g., what handles the click, submit, API call, or render)
     b. list_scripts with a keyword from the bug report to locate that file, then get_script_source
     c. Read the source and follow the failure path — find what the code actually does and what it
        depends on (constants, utilities, API calls, state, route definitions, validation logic, etc.)
     d. For each dependency that could be the root cause, list_scripts with a relevant keyword and
        get_script_source to inspect it
     e. Compare actual values across files — constants vs definitions, expected vs actual, config vs usage
     f. Collect EXACT quoted code excerpts from every file that contributes to the mismatch
   - PROD BUNDLE MODE (only a single/few hashed .js files, no named source files):
     DO NOT call get_script_source on minified bundles — the output is too large to reason about.
     Instead, use evaluate_script to search the bundle in-browser:
     a. Discover all app JS bundle URLs (works for Vite, webpack, Angular, CJS — do NOT filter by type="module"):
        evaluate_script: (function() {
          var dom = Array.from(document.scripts).map(function(s){return s.src;}).filter(function(s){return s && /\.js(\?|$)/.test(s) && s.indexOf('pptr')===-1;});
          var perf = typeof performance!=='undefined' ? performance.getEntriesByType('resource').filter(function(e){return e.initiatorType==='script'&&/\.js(\?|$)/.test(e.name);}).sort(function(a,b){return (b.transferSize||b.encodedBodySize||0)-(a.transferSize||a.encodedBodySize||0);}).map(function(e){return e.name;}) : [];
          return {domScripts:dom, perfScripts:perf.slice(0,10)};
        })()
        Pick the largest app bundle URL from the result.
     b. Search the bundle for route-related strings. Adapt the patterns to the actual paths/constants
        from the bug report (replace BUNDLE_URL with the discovered URL):
        evaluate_script: fetch('BUNDLE_URL').then(function(r){return r.text();}).then(function(text){
          return {
            routeDefs:     (text.match(/path\s*[:=]\s*['"][\/@\w-]{2,50}['"]/g)||[]).slice(0,20),
            navigateCalls: (text.match(/navigate\([^)]{0,60}\)/g)||[]).slice(0,10),
            constValues:   (text.match(/[A-Z_]{4,}\s*[:=]\s*['"][^'"]{2,60}['"]/g)||[]).slice(0,10)
          };
        })
     c. Once a relevant constant name is identified from step b, extract its context
        (replace BUNDLE_URL and CONST_NAME with the actual values found):
        evaluate_script: fetch('BUNDLE_URL').then(function(r){return r.text();}).then(function(text){
          var idx=text.indexOf('CONST_NAME'); return idx===-1?'not found':text.slice(Math.max(0,idx-60),idx+120);
        })
3. Trace function calls in the handler to find what it's trying to do (e.g., what path it navigates to, what API it calls).
4. Compare values directly — this is where mismatches reveal themselves.
5. Quote exact code from each source to prove the discrepancy.
"""


# ═══════════════════════════════════════════════════════════════════════════════
# Formatting
# ═══════════════════════════════════════════════════════════════════════════════


def _format_bug_report(report: Dict[str, Any]) -> str:
    """Convert a bug report dict into a clear task for the agent."""
    steps = report.get("steps_to_reproduce", [])
    numbered = "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(steps))
    issue_step = report.get("issue_step", len(steps))

    return (
        f"BUG REPORT\n"
        f"----------\n"
        f"ID:          {report.get('id', 'N/A')}\n"
        f"Title:       {report.get('title', 'N/A')}\n"
        f"Description: {report.get('description', 'N/A')}\n"
        f"Start URL:   {report.get('start_url', report.get('url', 'N/A'))}\n"
        f"Expected:    {report.get('expected_behavior', 'N/A')}\n"
        f"Actual:      {report.get('actual_behavior', 'N/A')}\n"
        f"Issue step:  {issue_step} (capture diagnostics here)\n\n"
        f"Steps to reproduce:\n{numbered}\n\n"
        f"YOUR TASK:\n"
        f"1. Reproduce this bug using the available browser tools\n"
        f"2. Capture diagnostics at step {issue_step} (snapshot, console, network, runtime URL)\n"
        f"3. Investigate root cause systematically:\n"
        f"   - Find the handler code for the failing action\n"
        f"   - Trace data flow from handler to outcome\n"
        f"   - For navigation bugs: compare route constants against route definitions\n"
        f"   - For form bugs: check validation and API endpoints\n"
        f"   - Quote exact code from source files as evidence\n"
        f"4. Provide concrete fix with high confidence when evidence is direct\n\n"
        f"Be vigilant and evidence-based: avoid assumptions, quote exact observed code/evidence, "
        f"compare configuration against implementation, and lower confidence if uncertain. "
        f"Use fresh snapshot right before each click/fill/type action and do not reuse stale UIDs."
    )


def _format_tool_call(tool_name: str, tool_args: Dict[str, Any]) -> str:
    """Render a stable single-line tool call string."""
    try:
        args_json = json.dumps(tool_args or {}, ensure_ascii=True, sort_keys=True)
    except Exception:
        args_json = str(tool_args)
    return f"{tool_name}({args_json})"


def _content_to_text(content: Any) -> str:
    """Normalize AI/Tool message content to text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                elif "text" in block:
                    parts.append(str(block.get("text", "")))
            else:
                parts.append(str(block))
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()


def _extract_tool_return_text(content: Any, max_chars: int = 1200) -> str:
    """Extract a user-facing string from tool output payload."""
    text = _content_to_text(content)
    if not text:
        return ""

    # Try to unpack JSON-shaped tool outputs commonly returned by MCP adapters.
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            blocks = []
            for item in parsed:
                if isinstance(item, dict) and item.get("type") == "text":
                    blocks.append(str(item.get("text", "")).strip())
            if blocks:
                text = "\n".join(b for b in blocks if b)
            else:
                text = json.dumps(parsed, indent=2, ensure_ascii=True)
        elif isinstance(parsed, dict):
            if parsed.get("error"):
                text = str(parsed.get("error", ""))
            elif parsed.get("text"):
                text = str(parsed.get("text", ""))
            else:
                text = json.dumps(parsed, indent=2, ensure_ascii=True)
    except Exception:
        pass

    if len(text) > max_chars:
        return text[:max_chars] + "... [truncated]"
    return text


def _build_reasoning_prompt(report: Dict[str, Any]) -> str:
    """Persisted reasoning context shown in trace output for each action."""
    return (
        "ReAct reasoning context:\n"
        f"- Bug ID: {report.get('id', 'N/A')}\n"
        f"- Title: {report.get('title', 'N/A')}\n"
        f"- Start URL: {report.get('start_url', report.get('url', 'N/A'))}\n"
        f"- Issue Step: {report.get('issue_step', 'N/A')}\n"
        "- Instruction: navigate first, snapshot for UIDs, then perform interactions with valid UID-based arguments."
    )


def _extract_react_trace(messages: List[BaseMessage], reasoning_prompt: str) -> List[Dict[str, Any]]:
    """Extract narrated ReAct steps from final message history."""
    trace: List[Dict[str, Any]] = []
    step = 0

    for i, msg in enumerate(messages):
        if not isinstance(msg, AIMessage):
            continue

        tool_calls = getattr(msg, "tool_calls", []) or []
        if not tool_calls:
            continue

        narration = _content_to_text(getattr(msg, "content", ""))

        for tc in tool_calls:
            step += 1
            call_id = tc.get("id", "")
            tool_name = tc.get("name", "")
            tool_args = tc.get("args", {})

            tool_result_content: Any = ""
            for later in messages[i + 1 :]:
                if isinstance(later, ToolMessage) and getattr(later, "tool_call_id", "") == call_id:
                    tool_result_content = getattr(later, "content", "")
                    break

            tool_return_text = _extract_tool_return_text(tool_result_content)
            trace.append(
                {
                    "step": step,
                    "reasoning_prompt": reasoning_prompt,
                    "reasoning_narration": narration,
                    "action_tool": tool_name,
                    "action_args": tool_args,
                    "action_call": _format_tool_call(tool_name, tool_args),
                    "tool_return_text": tool_return_text,
                }
            )

    return trace


def _build_trace_markdown(trace: List[Dict[str, Any]]) -> str:
    """Build a readable markdown block with reasoning, action, and result."""
    if not trace:
        return "No ReAct steps captured."

    lines: List[str] = []
    for entry in trace:
        lines.append(f"### Step {entry.get('step', '?')}")
        lines.append("")
        lines.append(f"Reasoning prompt:\n{entry.get('reasoning_prompt', '')}")
        lines.append("")
        lines.append(f"Narration:\n{entry.get('reasoning_narration', '')}")
        lines.append("")
        lines.append(f"Action (actual DevTools call):\n{entry.get('action_call', '')}")
        lines.append("")
        lines.append(f"Tool returned string:\n{entry.get('tool_return_text', '')}")
        lines.append("")
    return "\n".join(lines).strip()


def _last_ai_text(messages: List[BaseMessage]) -> str:
    """Get the latest non-empty assistant text from message history."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            text = _content_to_text(getattr(msg, "content", ""))
            if text:
                return text
    return ""


def _safe_console_text(value: Any) -> str:
    """Best-effort text sanitization for Windows cp1252 terminals."""
    text = "" if value is None else str(value)
    try:
        return text.encode("cp1252", errors="replace").decode("cp1252")
    except Exception:
        return text


def _print_trace_to_console(trace: List[Dict[str, Any]]) -> None:
    """Emit trace lines to terminal for immediate operator visibility."""
    for entry in trace:
        step = entry.get("step", "?")
        narration = _safe_console_text(entry.get("reasoning_narration", ""))
        action = _safe_console_text(entry.get("action_call", ""))
        ret = _safe_console_text(entry.get("tool_return_text", ""))
        
        print(f"\n--- Step {step} ---", flush=True)
        if narration:
            print(f"[reasoning] {narration}", flush=True)
        print(f"[action] {action}", flush=True)
        if ret:
            # Truncate very long returns for console readability
            ret_preview = ret[:500] + "..." if len(ret) > 500 else ret
            print(f"[result] {ret_preview}", flush=True)


# ═══════════════════════════════════════════════════════════════════════════════
# Agent Execution
# ═══════════════════════════════════════════════════════════════════════════════


async def execute_bug_report(
    bug_report: Dict[str, Any],
    tools: List[Any],
    llm: Any,
    callbacks: List[Any] = None,
) -> Dict[str, Any]:
    """
    Run the bug reproduction agent.

    Args:
        bug_report: Parsed bug report dict (must have 'steps_to_reproduce').
        tools: LangChain BaseTools from BrowserMCPClient (passed as-is).
        llm: Any LangChain chat model.
        callbacks: Optional list of LangChain callbacks (e.g., Langfuse handler).

    Returns:
        Dict containing full messages and extracted ReAct trace.
    """
    if not tools:
        raise ValueError("No MCP tools available - is the MCP server running?")

    agent = create_react_agent(llm, tools)

    logger.info(
        "Starting bug reproduction: %s | %d tools | %d steps",
        bug_report.get("id", "?"),
        len(tools),
        len(bug_report.get("steps_to_reproduce", [])),
    )
    
    print(f"\n{'='*80}", flush=True)
    print(f"BUG EXECUTOR STARTING", flush=True)
    print(f"Bug ID: {bug_report.get('id', '?')}", flush=True)
    print(f"Title: {bug_report.get('title', 'N/A')}", flush=True)
    print(f"Tools available: {len(tools)}", flush=True)
    print(f"{'='*80}\n", flush=True)

    # Set up real-time progress callback
    progress_callback = RealtimeProgressCallback()
    all_callbacks = [progress_callback]
    if callbacks:
        all_callbacks.extend(callbacks)

    config: Dict[str, Any] = {
        "recursion_limit": 50,
        "callbacks": all_callbacks,
    }

    result = await agent.ainvoke(
        {
            "messages": [
                SystemMessage(content=_SYSTEM_PROMPT),
                HumanMessage(content=_format_bug_report(bug_report)),
            ]
        },
        config=config,
    )

    messages = list(result.get("messages", []))
    reasoning_prompt = _build_reasoning_prompt(bug_report)
    react_trace = _extract_react_trace(messages, reasoning_prompt)
    # Real-time printing handled by RealtimeProgressCallback during execution

    final_summary = _last_ai_text(messages)
    trace_md = _build_trace_markdown(react_trace)
    final_output = (
        "## ReAct Debug Trace\n\n"
        f"{trace_md}\n\n"
        "## Final Agent Summary\n\n"
        f"{final_summary}"
    )
    messages.append(AIMessage(content=final_output))

    tool_calls = sum(len(getattr(m, "tool_calls", [])) for m in messages)
    logger.info("Agent finished. messages=%d tool_calls=%d", len(messages), tool_calls)
    
    print(f"\n{'='*80}", flush=True)
    print(f"BUG EXECUTOR COMPLETE", flush=True)
    print(f"Total messages: {len(messages)}", flush=True)
    print(f"Total tool calls: {tool_calls}", flush=True)
    print(f"ReAct trace steps: {len(react_trace)}", flush=True)
    print(f"{'='*80}\n", flush=True)

    result["messages"] = messages
    result["react_trace"] = react_trace
    return result
