# Async Architecture Options for PoC

## Current Problem

The MCP (Model Context Protocol) and Chrome DevTools Protocol are **fundamentally async**. Our PoC nodes are **synchronous**. This creates a mismatch.

## Option Comparison

### 1. ❌ Fully Synchronous (asyncio.run per call)

```python
def navigate_page(url):
    # Creates NEW event loop each time
    asyncio.run(mcp_tool.ainvoke({'url': url}))
```

**Pros:** Simple code
**Cons:** 
- Extremely inefficient (creates/destroys loop each time)
- Loses browser connection between calls
- Chrome restarts for each operation
- **Won't work for debugging** (need persistent session)

---

### 2. ⚠️ Background Thread + Sync Wrappers (Current)

```python
# Background thread keeps event loop alive
_event_loop = asyncio.new_event_loop()
_loop_thread = threading.Thread(target=lambda: _event_loop.run_forever())

def navigate_page(url):
    future = asyncio.run_coroutine_threadsafe(tool.ainvoke(...), _event_loop)
    return future.result()
```

**Pros:** 
- Persistent connection
- Same browser instance across calls
- Synchronous API for nodes

**Cons:**
- Complex lifecycle management
- Async generator cleanup errors
- Thread synchronization issues
- Context manager exit problems

---

### 3. ✅ Fully Async (Recommended)

```python
async def bug_reception_node(state: PoCState) -> PoCState:
    await chrome_tools.navigate_page(state['url'])
    return state

async def main():
    async with BrowserMCPClient(...) as browser:
        graph = create_poc_graph(browser.tools)
        final_state = await graph.ainvoke(initial_state)
```

**Pros:**
- Clean, idiomatic Python
- Proper lifecycle management
- Native async/await support
- LangGraph already supports async nodes
- No threading complexity

**Cons:**
- Need to rewrite 8 nodes (add `async` keyword, `await` calls)
- Change `graph.invoke()` to `await graph.ainvoke()`
- ~2 hours of refactoring work

---

## Recommendation

For a **production-ready PoC**, go with **Option 3 (Fully Async)**:

1. Add `async` to all node functions
2. Add `await` to all chrome_tools calls
3. Use `await graph.ainvoke()` in poc_runner.py
4. Run with `asyncio.run(main())`

**Estimated work:** 2-3 hours to convert all nodes

For **quick testing**, stay in **mock mode** (MOCK_CHROME=true) which works fine synchronously.

---

## What's Breaking Now

The background thread approach (Option 2) has this issue:

```python
async def _init_mcp_client_async():
    client = BrowserMCPClient(...)
    await client.__aenter__()  # Starts connection
    # When function returns, async context tries to __aexit__()
    # But event loop is in different thread!
    # → RuntimeError: Attempted to exit cancel scope in different task
```

The async context manager expects to enter AND exit in the same async task, but we're exiting in a different thread's event loop.

---

## Quick Decision Matrix

| Use Case | Best Option |
|----------|-------------|
| Quick testing only | Mock mode (Option 1 simplified) |
| MVP demo | Background thread (Option 2) - fix context lifecycle |
| Production PoC | Fully async (Option 3) |
| Real debugging needed | **Must** be fully async (Option 3) |
