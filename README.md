# Bug Executor Sidecar Agent

A ReAct+LangGraph browser debugging agent that reproduces UI defects using browser MCP tools and narrates reasoning before and after each tool call.

## Architecture

```
Bug Report JSON
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  BrowserMCPClient                                   │
│  ─────────────────                                  │
│  Connects to any MCP server (Chrome DevTools,      │
│  Playwright, Puppeteer, etc.) and discovers its    │
│  tools dynamically.                                 │
│                                                     │
│  → browser.tools: list[BaseTool]                   │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  LangGraph StateGraph                               │
│  ───────────────────                                │
│  reason -> act -> interpret -> should_continue      │
│                          -> report                  │
│                                                     │
│  The LLM runs ReAct-style iterations:               │
│  reasoning prompt -> action (tool call) ->          │
│  narration/interpretation, until root cause         │
│  or max_steps.                                      │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  output_writer.save_run()                           │
│  ─────────────────────────                          │
│  Saves conversation, tool calls, screenshots,      │
│  and agent summary to output/{BUG-ID}_{timestamp}/ │
└─────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/macOS

pip install -r requirements.txt
```

### 2. Configure environment

```bash
copy .env.example .env
# Edit .env with your preferred LLM provider
```

If you use a locally linked Chrome DevTools MCP build on Windows, update `.env` to point at the npm shim directly:

```env
MCP_COMMAND=C:\Users\<your-user>\AppData\Roaming\npm\chrome-devtools-mcp.cmd
MCP_ARGS=
MCP_SERVER_NAME=chrome-devtools-mcp
```

### 3. Run the agent

```bash
python main.py schemas/bug_report_example.json
```

### 4. Run the included examples

Basic dashboard reload blank-page example:

```bash
python main.py schemas/bug_report_example.json
```

Detailed dashboard reload / route-guard debugging example:

```bash
python main.py schemas/bug_report_dashboard_reload_detailed.json
```

If you are using the Copilot bridge, start it in a separate terminal first:

```bash
python copilot_runtime/server.py
python main.py schemas/bug_report_dashboard_reload_detailed.json
```

## LLM Providers

### GitHub Copilot SDK (recommended for development)

Uses the GitHub Copilot SDK via a local bridge server. Requires a GitHub Copilot subscription.

**Prerequisites:**
1. Install Copilot CLI: https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli
2. Login: `copilot auth login`

**Setup:**
```bash
# Terminal 1: Start the bridge server
python copilot_runtime/server.py

# Terminal 2: Run the agent
python main.py schemas/bug_report_example.json
```

```env
AI_PROVIDER=copilot
COPILOT_BASE_URL=http://localhost:4000/v1
COPILOT_MODEL=gpt-4o
```

### Other Providers

| Provider | `AI_PROVIDER` | Required Keys |
|----------|--------------|---------------|
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` |
| Google Gemini | `google` | `GOOGLE_API_KEY` |
| LM Studio | `lmstudio` | (local, no key) |

## Configuration

All settings are in `.env` (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `AI_PROVIDER` | `copilot` | `copilot`, `openai`, `anthropic`, `google`, `lmstudio` |
| `COPILOT_BASE_URL` | `http://localhost:4000/v1` | Copilot bridge server URL |
| `COPILOT_MODEL` | `gpt-4o` | Model for Copilot SDK |
| `OPENAI_API_KEY` | — | Your OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o` | Model name |
| `ANTHROPIC_API_KEY` | — | Your Anthropic API key |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-20250514` | Model name |
| `MCP_COMMAND` | `npx` | Command to launch MCP server |
| `MCP_ARGS` | `chrome-devtools-mcp@latest` | Arguments for MCP server |
| `MCP_SERVER_NAME` | `chrome-devtools` | Logical name for connection |
| `OUTPUT_DIR` | `output` | Where to save results |

## Supported MCP Servers

### Chrome DevTools MCP (default)

The official Google Chrome DevTools MCP server. Connects to a running Chrome instance or spawns one.

```env
MCP_COMMAND=npx
MCP_ARGS=chrome-devtools-mcp@latest
MCP_SERVER_NAME=chrome-devtools
```

### Chrome DevTools MCP (local linked build on Windows)

If you installed a local development build with `npm link`, point the agent at the generated Windows shim instead of `npx`:

```env
MCP_COMMAND=C:\Users\<your-user>\AppData\Roaming\npm\chrome-devtools-mcp.cmd
MCP_ARGS=
MCP_SERVER_NAME=chrome-devtools-mcp
```

This avoids npm registry resolution entirely and is the recommended setup for local unreleased builds such as `chrome-devtools-mcp@0.23.0-beta`.

**Tools exposed:** `navigate_page`, `click`, `fill`, `take_screenshot`, `take_snapshot`, `list_console_messages`, `list_network_requests`, `evaluate_script`, `performance_start_trace`, `lighthouse_audit`, `emulate`, and more.

GitHub: https://github.com/ChromeDevTools/chrome-devtools-mcp

### Playwright MCP

Cross-browser automation (Chrome, Firefox, Safari).

```env
MCP_ARGS=@playwright/mcp@latest
MCP_SERVER_NAME=playwright
```

### Puppeteer MCP

Chrome/Chromium automation.

```env
MCP_ARGS=@anthropic/mcp-server-puppeteer
MCP_SERVER_NAME=puppeteer
```

## Bug Report Schema

```json
{
  "id": "BUG-001",
  "title": "Brief description of the bug",
  "description": "Detailed description",
  "start_url": "https://example.com/page",
  "expected_behavior": "What should happen",
  "actual_behavior": "What actually happens",
  "steps_to_reproduce": [
    "Step 1",
    "Step 2",
    "Step 3"
  ],
  "issue_step": 3
}
```

The agent will:
1. Navigate to `start_url`
2. Execute each step in `steps_to_reproduce`
3. At `issue_step`, capture diagnostics (screenshots, console logs, network requests)
4. Return a summary of findings

Included examples:
1. `schemas/bug_report_example.json` - basic `/dashboard` reload blank-page reproduction
2. `schemas/bug_report_dashboard_reload_detailed.json` - detailed ProtectedRoute / auth-state debugging scenario

## Output

Each run creates a timestamped directory under `output/`:

```
output/BUG-001_20260329T120000Z/
├── bug_report.json       # Original bug report
├── conversation.json     # Full LangGraph message history
├── tool_calls.json       # Summary of all tool invocations
├── react_trace.json      # Step-by-step ReAct trace (reasoning/action/narration/tool return)
├── screenshot_1.png      # Captured screenshots
├── agent_response.md     # Final agent text response
└── summary.md            # Human-readable summary
```

## Project Structure

```
agent-one/
├── main.py                      # CLI entry point
├── config.py                    # Environment configuration
├── requirements.txt             # Dependencies
├── .env.example                 # Example environment file
├── agent/
│   ├── bug_executor.py          # ReAct agent logic
│   └── output_writer.py         # Artifact persistence
├── schemas/
│   ├── bug_report_example.json  # Basic dashboard reload example
│   └── bug_report_dashboard_reload_detailed.json  # Detailed debugging example
├── tools/
│   └── browser_mcp_client.py    # MCP client wrapper
└── output/                      # Agent run outputs
```

## How It Works

1. **Dynamic MCP tool discovery**: The agent loads the connected MCP server's tools at runtime through `BrowserMCPClient`
2. **Narrated debugging loop**: A LangGraph `StateGraph` runs `reason -> act -> interpret -> report`, printing human-readable narration before and after every tool call
3. **Structured state**: The graph tracks messages, hypothesis, step count, findings, and completion state across the session
4. **Browser-debugging workflow**: The system prompt steers the agent through reproduce, inspect scripts, read source, set breakpoints, inspect paused state, verify console/network, cleanup, and report
5. **Evidence capture**: Each run persists the full conversation, tool calls, screenshots, and a human-readable summary under `output/`
