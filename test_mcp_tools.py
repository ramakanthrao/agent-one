"""
Test script to verify MCP tool responses and debug return value handling.
"""

import os
os.environ['MOCK_CHROME'] = 'false'

from poc_agent.tools import chrome_tools
import json

print("="*80)
print("Testing MCP Tool Responses")
print("="*80)

# Initialize connection
print("\n1. Initializing MCP client...")
client = chrome_tools._get_mcp_client()
if client:
    print(f"   ✓ Connected! Client: {client}")
else:
    print("   ✗ Failed to connect")
    exit(1)

# Test navigate_page
print("\n2. Testing navigate_page...")
try:
    result = chrome_tools.navigate_page("http://localhost:4173/")
    print(f"   Result type: {type(result)}")
    print(f"   Result value: {result}")
except Exception as e:
    print(f"   ✗ Error: {e}")

# Test list_scripts
print("\n3. Testing list_scripts...")
try:
    result = chrome_tools.list_scripts()
    print(f"   Result type: {type(result)}")
    if isinstance(result, list):
        print(f"   Scripts found: {len(result)}")
        if result:
            print(f"   First script keys: {result[0].keys() if isinstance(result[0], dict) else 'Not a dict'}")
            print(f"   First script: {json.dumps(result[0], indent=2)[:200]}...")
    else:
        print(f"   Result: {result}")
except Exception as e:
    print(f"   ✗ Error: {e}")
    import traceback
    traceback.print_exc()

# Test evaluate_expression
print("\n4. Testing evaluate_expression...")
try:
    result = chrome_tools.evaluate_expression("1 + 1")
    print(f"   Result type: {type(result)}")
    print(f"   Result value: {json.dumps(result, indent=2) if isinstance(result, (dict, list)) else result}")
except Exception as e:
    print(f"   ✗ Error: {e}")
    import traceback
    traceback.print_exc()

# Test take_screenshot
print("\n5. Testing take_screenshot...")
try:
    import tempfile
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        filepath = f.name
    result = chrome_tools.take_screenshot(filepath)
    print(f"   Result type: {type(result)}")
    print(f"   Screenshot saved to: {filepath}")
    import os
    if os.path.exists(filepath):
        size = os.path.getsize(filepath)
        print(f"   File size: {size} bytes")
        os.unlink(filepath)
except Exception as e:
    print(f"   ✗ Error: {e}")
    import traceback
    traceback.print_exc()

# Check what tools are actually available
print("\n6. Available MCP tools:")
if chrome_tools._mcp_tools_dict:
    for name in sorted(chrome_tools._mcp_tools_dict.keys()):
        print(f"   - {name}")

print("\n" + "="*80)
print("Test complete!")
print("="*80)
