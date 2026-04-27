# Chrome Tools MCP Integration Fix

## Problem Identified

The current `chrome_tools.py` implementation has fundamental mismatches with chrome-devtools-mcp:

### Actual MCP Tool Signatures (from @mcp_chrome-devtoo):

1. **navigate_page**: `type`, `url`, `handleBeforeUnload`, `timeout`, `initScript`, `ignoreCache`
   - NO `uid` or `pageId` parameter!
   - Works on currently selected page

2. **click**: `uid` (required), `dblClick`, `includeSnapshot`
   - `uid` is from page snapshot, NOT CSS selector
   - NO `selector` parameter!

3. **fill**: `uid` (required), `value` (required), `includeSnapshot`
   - `uid` is from page snapshot, NOT CSS selector
   - NO `selector` parameter!

4. **take_screenshot**: `uid`, `filePath`, `format`, `quality`, `fullPage`
   - `uid` is optional (for element screenshot)
   - NO `pageId` parameter!

5. **take_snapshot**: `filePath`, `verbose`
   - NO `uid` or `pageId` parameter!
   - Returns text snapshot with UIDs for all elements

6. **evaluate_expression**: `expression` (required), `frameIndex`, `returnByValue`
   - NO `uid` or `pageId` parameter!

7. **list_pages**: No parameters
   - Returns list of pages with `pageId`

8. **select_page**: `pageId` (required), `bringToFront`
   - Sets the context for all subsequent operations

## Required Architecture

### Page Management:
```python
# 1. List available pages
pages = mcp_chrome-devtoo_list_pages()

# 2. Select a page (sets global context)
mcp_chrome-devtoo_select_page(pageId=1)

# 3. All subsequent tools operate on selected page
mcp_chrome-devtoo_navigate_page(url="http://localhost:4173")
```

### Element Interaction (CSS Selector → UID):
```python
# 1. Take snapshot to get UIDs
snapshot = mcp_chrome-devtoo_take_snapshot()
# Returns: "1. button [uid=abc123] 'Sign In'"

# 2. Find UID that matches CSS selector
uid = find_uid_by_selector(snapshot, "#sign-in-button")

# 3. Use UID for interaction
mcp_chrome-devtoo_click(uid=uid)
mcp_chrome-devtoo_fill(uid=uid, value="text")
```

## Solution

### Option 1: Add Selector→UID Bridge (Recommended for PoC)
```python
def click_element(selector: str):
    # Take snapshot
    snapshot = _call_mcp_tool('take_snapshot')
    
    # Parse snapshot to find matching UID
    uid = _find_uid_by_selector(snapshot, selector)
    
    # Click using UID
    _call_mcp_tool('click', uid=uid)
```

### Option 2: Change Bug Reports to Use UIDs
- Modify schemas to include UIDs instead of CSS selectors
- Requires taking snapshot first, then building bug report
- More correct but requires workflow change

## Immediate Fixes Needed

1. Remove `uid` parameter from `navigate_page`
2. Remove `uid` parameter from `evaluate_expression`
3. Remove `uid` parameter from `take_snapshot`
4. Add selector→UID translation in `click_element` and `type_text`
5. Use `select_page` instead of passing page context to every tool
