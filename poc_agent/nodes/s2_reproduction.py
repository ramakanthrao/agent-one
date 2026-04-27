"""
S2 - Reproduction (Phase 1: Observe)

Invokes an LLM agent to execute reproduction steps using MCP tools.
The agent interprets the steps and decides which tools to call.
"""

from poc_agent.state import PoCState
from poc_agent.nodes.s1_bug_reception import format_bug_report
from pathlib import Path
import asyncio
import os
import sys
import json

# Add parent directory to path for BrowserMCPClient import
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from tools.browser_mcp_client import BrowserMCPClient

# Import LangChain components
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.prebuilt import create_react_agent
from langchain_core.messages import SystemMessage, HumanMessage

# System prompt for the agent
SYSTEM_PROMPT = """You are a bug reproduction agent with browser automation tools.

MANDATORY FIRST STEP:
Before doing ANYTHING else, call navigate_page to open the starting URL.
Example: navigate_page({"type": "url", "url": "http://localhost:4173/"})

Then follow this workflow for every interaction:

STEP 1 - TAKE SNAPSHOT (before every click/fill):
Call take_snapshot({}) to see all elements on the page.

STEP 2 - FIND UID IN OUTPUT:
Look in the snapshot text for the element you need.
UIDs look like: "uid=2_8 button 'Sign In'" or "uid=1_42 textbox 'Username'"
Extract just the number part: "2_8" or "1_42"

STEP 3 - USE THE UID:
Call click, fill, or type_text with that EXACT uid.
Example: click({"uid": "2_8"})
Example: fill({"uid": "1_42", "value": "johndoe"})

CRITICAL RULES:
- NEVER make up UIDs like "username-input-uid" - you will get an error
- NEVER skip the snapshot step - you will get "No snapshot found" error
- UIDs ONLY come from take_snapshot output
- Take a fresh snapshot before EVERY click/fill (UIDs become stale)

Execute the task systematically and report what you observe."""


async def execute_reproduction_with_agent(state: PoCState, work_dir: Path) -> dict:
    """Execute reproduction steps using LangChain ReAct agent with MCP tools"""
    
    # Get MCP command from environment
    mcp_command = os.getenv('MCP_COMMAND', 'C:\\Users\\India\\AppData\\Roaming\\npm\\chrome-devtools-mcp.cmd')
    mcp_args = os.getenv('MCP_ARGS', '').split() if os.getenv('MCP_ARGS') else []
    
    # Get LLM settings
    api_key = os.getenv('GOOGLE_API_KEY')
    model_name = os.getenv('GOOGLE_MODEL', 'gemini-2.0-flash-exp')
    
    if not api_key:
        raise ValueError("GOOGLE_API_KEY not set in environment")
    
    # Initialize LLM
    llm = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=0
    )
    
    # Get formatted task from state (already formatted by format_bug_report)
    formatted_task = state.get('bug_report', '')
    
    if not formatted_task:
        raise ValueError("No bug_report found in state")
    
    print(f"[S2] Using formatted task from state")
    print(formatted_task)  # Uncomment to see the full formatted task

    
    # Connect to MCP server and get tools
    async with BrowserMCPClient(mcp_command, mcp_args) as browser:
        print(f"[S2] Connected to MCP server, {len(browser.tools)} tools available")
        
        # Create ReAct agent with MCP tools
        agent = create_react_agent(llm, browser.tools)
        
        print(f"[S2] Invoking ReAct agent...")
        
        try:
            # Execute agent with SystemMessage + HumanMessage (like bug_executor.py)
            result = await agent.ainvoke(
                {
                    "messages": [
                        SystemMessage(content=SYSTEM_PROMPT),
                        HumanMessage(content=formatted_task)
                    ]
                },
                config={"recursion_limit": 50}  # Allow agent to make up to 50 tool calls
            )
        except Exception as e:
            print(f"[S2] Agent invocation error: {e}")
            import traceback
            traceback.print_exc()
            raise
        
        # Extract observations from agent result
        messages = result.get('messages', [])
        
        # Count tool calls
        tool_calls = sum(1 for m in messages if hasattr(m, 'tool_calls') and m.tool_calls)
        tool_responses = sum(1 for m in messages if m.__class__.__name__ == 'ToolMessage')
        
        print(f"[S2] Agent execution complete")
        print(f"[S2] Total messages: {len(messages)}")
        print(f"[S2] Tool calls made: {tool_calls}")
        print(f"[S2] Tool responses: {tool_responses}")
        
        # Debug: print all messages in detail
        for i, msg in enumerate(messages):
            msg_type = msg.__class__.__name__
            print(f"\n[S2] Message {i}: {msg_type}")
            if hasattr(msg, 'content'):
                content = str(msg.content)
                if len(content) > 500:
                    print(f"     Content: {content[:500]}...\n     ... ({len(content)} chars total)")
                else:
                    print(f"     Content: {content}")
            if hasattr(msg, 'tool_calls') and msg.tool_calls:
                print(f"     Tool calls: {msg.tool_calls}")
            if hasattr(msg, 'response_metadata'):
                print(f"     Response metadata: {msg.response_metadata}")
            if hasattr(msg, 'additional_kwargs'):
                print(f"     Additional kwargs: {msg.additional_kwargs}")
        
        observations = {
            'agent_messages': [str(m) for m in messages],
            'tool_calls_made': tool_calls,
            'tool_responses': tool_responses,
            'final_response': str(messages[-1].content) if messages else 'No response'
        }
        
        return observations


def reproduction_node(state: PoCState) -> PoCState:
    """
    S2 Node: Execute reproduction steps using LLM agent with MCP tools.
    
    Strategy:
    1. Connect to chrome-devtools-mcp server
    2. Create LangChain ReAct agent with MCP tools
    3. Give agent the reproduction task
    4. Let agent execute steps using tools (navigate, click, fill, snapshot, etc.)
    5. Collect agent's observations
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with observations from reproduction
    """
    print("\n[S2] Reproduction - Executing steps via LLM agent with MCP tools...")
    
    try:
        work_dir = Path(state.get('work_dir', './output'))
        
        # Create work directory
        work_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"[S2] Starting bug reproduction...")
        
        # Execute with agent
        observations = asyncio.run(execute_reproduction_with_agent(state, work_dir))
        
        # Mark reproduction as complete
        state['current_step'] = 'S2'
        state['observations'] = observations
        state['reproduction_successful'] = True
        
        print(f"[S2] Reproduction complete")
        
        return state
    
    except Exception as e:
        print(f"[S2] Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S2 reproduction failed: {e}"
        state['reproduction_successful'] = False
        return state
