"""
S5 - Debugging (Phase 2: Debug)

Enables breakpoints selectively and analyzes execution.
Has micro-loop (max 5 iterations) to refine hypotheses.
"""

from poc_agent.state import PoCState\n# TODO: Use MCP tools directly instead of chrome_tools wrapper
from poc_agent.tools.db_tools import store_observation
from poc_agent.tools.beautifier import beautify_code_at_line
import sqlite3
import time
import os


# Check if running in mock mode
USE_MOCK = os.getenv('MOCK_CHROME', 'true').lower() == 'true'


def debugging_node(state: PoCState) -> PoCState:
    """
    S5 Node: Execute debugging with selective breakpoint enabling.
    
    Micro-loop (max 5 iterations):
    1. Enable subset of breakpoints (update condition to "")
    2. Re-run issue step
    3. When breakpoint hits, inspect:
       - Call stack
       - Async stack trace
       - Local variables
       - Beautified source snippet
    4. Store observation
    5. Formulate hypothesis
    6. If root cause found, exit loop
    7. Otherwise, adjust breakpoints and retry
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with observations and root_cause
    """
    print("\n[S5] Debugging (Phase 2: Debug) - Selective breakpoint enabling...")
    
    try:
        breakpoints = state.get('breakpoints', [])
        bug_report = state['bug_report']
        issue_step_index = state.get('issue_step_index', 0)
        
        if not breakpoints:
            state['error'] = "S5: No breakpoints available from S4"
            return state
        
        # Connect to database
        conn = sqlite3.connect(state['db_path'])
        
        # Micro-loop: max 5 iterations
        max_iterations = 5
        observations = []
        root_cause = None
        
        for iteration in range(1, max_iterations + 1):
            print(f"\n[S5] Iteration {iteration}/{max_iterations}")
            
            # 1. Select breakpoints to enable (simple heuristic: enable first 3)
            enabled_count = min(3, len(breakpoints))
            for i in range(enabled_count):
                bp = breakpoints[i]
                print(f"[S5]   Enabling breakpoint: {bp['script_id']} line {bp['line']}")
                # TODO: Use MCP set_breakpoint_condition tool directly
                # chrome_tools.set_breakpoint_condition(
                #     breakpoint_id=bp['breakpoint_id'],
                #     enabled=True,
                #     condition=""
                # )
            
            # 2. Re-run issue step
            print(f"[S5] Re-running issue step {issue_step_index + 1}...")
            
            step = bug_report['reproduction_steps'][issue_step_index]
            action = step['action']
            
            try:
                if action == 'click':
                    selector = step.get('selector', step.get('target'))
                    # TODO: take_snapshot first, find uid, then use MCP click tool
                    # chrome_tools.click_element(selector)
                    pass
                elif action == 'type':
                    selector = step.get('selector', step.get('target'))
                    value = step.get('value', '')
                    # TODO: take_snapshot first, find uid, then use MCP fill tool
                    # chrome_tools.type_text(selector, value)
                    pass
                
                # Wait for breakpoint hit
                time.sleep(1)
                
                # 3. Check if paused at breakpoint
                # TODO: Use MCP get_pause_info tool directly
                # pause_info = chrome_tools.get_pause_info()
                pause_info = None
                
                # In mock mode, simulate breakpoint hit on first iteration
                if USE_MOCK and iteration == 1:
                    print(f"[S5]  [Mock] Simulating breakpoint hit!")
                    pause_info = {
                        'callFrames': [
                            {
                                'functionName': 'validateEmail',
                                'location': {
                                    'scriptId': breakpoints[0]['script_id'],
                                    'lineNumber': breakpoints[0]['line']
                                },
                                'scopeChain': [{'type': 'local'}]
                            }
                        ]
                    }
                
                if pause_info.get('callFrames'):
                    print(f"[S5]  Breakpoint hit!")
                    
                    # Get top call frame
                    call_frame = pause_info['callFrames'][0]
                    location = call_frame.get('location', {})
                    script_id = location.get('scriptId')
                    line = location.get('lineNumber')
                    
                    # Beautify code at breakpoint
                    # TODO: Use MCP get_script_source tool directly
                    # source = chrome_tools.get_script_source(script_id)
                    source = ""
                    snippet = beautify_code_at_line(source, line)
                    
                    # Inspect variables
                    scope_chain = call_frame.get('scopeChain', [])
                    variables = {}
                    
                    # Get local variables from first scope
                    if scope_chain:
                        local_scope = scope_chain[0]
                        # Simplified: just store scope info
                        variables['scopeType'] = local_scope.get('type')
                    
                    # Create observation
                    observation = {
                        'breakpoint_id': breakpoints[0]['breakpoint_id'],  # Simplified
                        'call_stack': [f"{cf.get('functionName', 'anonymous')} at line {cf.get('location', {}).get('lineNumber')}" 
                                      for cf in pause_info['callFrames'][:5]],
                        'async_stack_trace': pause_info.get('asyncStackTrace', {}),
                        'variables': variables,
                        'source_snippet': snippet,
                        'finding': ''  # To be filled by analysis
                    }
                    
                    # Simple root cause analysis (placeholder for PoC)
                    print(f"[S5] Analyzing execution context...")
                    print(f"[S5] Call stack depth: {len(pause_info['callFrames'])}")
                    print(f"[S5] Source snippet:\n{snippet[:200]}...")
                    
                    # Hypothesis: if we hit a breakpoint, consider it a finding
                    observation['finding'] = f"Execution paused at {script_id}:{line}"
                    
                    store_observation(conn, observation)
                    observations.append(observation)
                    
                    # For PoC: assume root cause found after first hit
                    root_cause = f"Bug likely in {script_id} around line {line}"
                    print(f"[S5]  Root cause hypothesis: {root_cause}")
                    
                    # Resume execution
                    # (In real implementation, would call resume_execution)
                    
                    break  # Exit micro-loop
                else:
                    print(f"[S5] No breakpoint hit in iteration {iteration}")
            
            except Exception as e:
                print(f"[S5] Error in iteration {iteration}: {e}")
            
            # Disable breakpoints for next iteration
            for i in range(enabled_count):
                bp = breakpoints[i]
                # TODO: Use MCP set_breakpoint_condition tool directly
                # chrome_tools.set_breakpoint_condition(
                #     breakpoint_id=bp['breakpoint_id'],
                #     enabled=False,
                #     condition="false"
                # )
        
        conn.commit()
        conn.close()
        
        # Update state
        state['current_step'] = 'S5'
        state['observations'] = observations
        state['root_cause'] = root_cause
        
        if root_cause:
            print(f"[S5]  Debugging complete - root cause identified")
        else:
            print(f"[S5] ⚠️  No root cause found after {max_iterations} iterations")
        
        return state
    
    except Exception as e:
        print(f"[S5] X Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S5 debugging failed: {e}"
        return state
