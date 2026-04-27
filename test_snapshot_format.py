"""Quick test of MCP snapshot format"""
import sys
sys.path.insert(0, 'd:/projects/agent-one')

from poc_agent.tools import chrome_tools

# Initialize MCP
chrome_tools.initialize_mcp_client()

# Navigate to test page
chrome_tools.navigate_page("http://localhost:4173/")

# Take snapshot
import time
time.sleep(2)  # Wait for page load

snapshot = chrome_tools._call_mcp_tool('take_snapshot')
print("=== SNAPSHOT OUTPUT ===")
print(type(snapshot))
print(repr(snapshot)[:2000])

# Try to find username field
if isinstance(snapshot, str):
    for i, line in enumerate(snapshot.split('\n')[:50]):
        print(f"{i}: {line}")
