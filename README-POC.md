# PoC Quick Start Guide

## Prerequisites

1. **Python 3.10+** installed
2. **Chrome DevTools MCP server** running (see [chrome-devtools-mcp docs](https://github.com/modelcontextprotocol/servers))
3. **API keys** set up (OpenAI or Anthropic)

## Installation

```bash
# 1. Install dependencies
pip install -r requirements-poc.txt

# 2. Set up environment variables
cp .env.example .env
# Edit .env and add your API keys

# 3. Ensure chrome-devtools-mcp is running
# (Follow the MCP server setup instructions)
```

## Running the PoC

```bash
# Run on a bug report
python poc_runner.py schemas/bug_report_example.json

# Output will be in: poc-working/BUG-XXX_TIMESTAMP/report.md
```

## Troubleshooting

### "Could not import BrowserMCPClient"
- Ensure `tools/browser_mcp_client.py` exists
- Check that chrome-devtools-mcp server is running

### "OpenAI API key not found"
- Check `.env` file has `OPENAI_API_KEY=sk-...`
- Or set `ANTHROPIC_API_KEY` if using Claude

### "Reproduction failed"
- Check that the bug report URL is accessible
- Verify reproduction steps are correct
- Check Chrome MCP server logs for errors

## Expected Runtime

- **Simple bugs (display):** 2-3 minutes
- **Medium bugs (form):** 3-5 minutes
- **Complex bugs (async/race):** 5-8 minutes

## Success Criteria

The PoC is successful if it can resolve **2 out of 3** bug types:
1. Form bug (validation, submission)
2. Async/race bug (double-click, overlapping requests)
3. Display bug (undefined values, missing data)

## File Structure

```
poc_agent/
├── nodes/          # S1-S8 step implementations
├── tools/          # Chrome, DB, analysis wrappers
├── prompts/        # LLM prompts per step
├── graph.py        # LangGraph state machine
└── state.py        # TypedDict schema

poc_runner.py       # CLI entry point
poc-working/        # Runtime output (gitignored)
```

## Documentation

- **`poc-design.md`** - WHAT to build (specification)
- **`poc-design-impl.md`** - HOW to build (implementation guide)
- **`agent-design-prompt.md`** - Full v1 context (S1-S13)
