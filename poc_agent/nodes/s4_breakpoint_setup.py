"""
S4 - Breakpoint Setup (Phase 2: Prepare)

Plans strategic breakpoints based on architecture and async anomalies.
Sets ALL breakpoints DISABLED (condition="false") upfront.
"""

from poc_agent.state import PoCState
# TODO: Use MCP tools directly instead of chrome_tools wrapper
from poc_agent.tools.db_tools import store_breakpoint
import sqlite3


def breakpoint_setup_node(state: PoCState) -> PoCState:
    """
    S4 Node: Set up breakpoints (all disabled initially).
    
    Strategy:
    1. For form bugs: validation functions, submit handlers
    2. For async bugs: fetch/XHR handlers, saga yield points
    3. For display bugs: render functions, data mappers
    
    All breakpoints set with condition="false" (disabled).
    S5 will enable selectively by updating conditions.
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with breakpoints list
    """
    print("\n[S4] Breakpoint Setup (Phase 2: Prepare)...")
    
    try:
        architecture = state.get('architecture', {})
        anomalies = state.get('anomalies', [])
        bug_report = state['bug_report']
        
        # Connect to database
        conn = sqlite3.connect(state['db_path'])
        cursor = conn.cursor()
        
        # Query breakpoint locations from S3
        cursor.execute('SELECT script_id, line, column FROM breakpoint_locations LIMIT 100')
        locations = cursor.fetchall()
        
        if not locations:
            print("[S4] Warning: No breakpoint locations available from S3")
            state['current_step'] = 'S4'
            state['breakpoints'] = []
            return state
        
        print(f"[S4] Found {len(locations)} possible breakpoint locations")
        
        # Simple heuristic: select breakpoints based on bug type
        bug_title_lower = bug_report.get('title', '').lower()
        
        breakpoint_strategy = 'form_validation'  # Default
        if any(word in bug_title_lower for word in ['async', 'race', 'double', 'request']):
            breakpoint_strategy = 'async_flow'
        elif any(word in bug_title_lower for word in ['display', 'undefined', 'missing', 'null']):
            breakpoint_strategy = 'data_flow'
        
        print(f"[S4] Using strategy: {breakpoint_strategy}")
        
        # Select subset of breakpoints (PoC: max 20)
        selected_locations = locations[:20]
        breakpoints = []
        
        for i, (script_id, line, column) in enumerate(selected_locations):
            # Set breakpoint (DISABLED with condition="false")
            # TODO: Use MCP set_breakpoint tool directly
            # breakpoint_id = chrome_tools.set_breakpoint(
            #     script_id=script_id,
            #     line=line,
            #     column=column,
            #     enabled=False,
            #     condition="false"
            # )
            breakpoint_id = f"mock_bp_{i}"
            
            breakpoint = {
                'breakpoint_id': breakpoint_id,
                'script_id': script_id,
                'line': line,
                'column': column,
                'strategy': breakpoint_strategy,
                'enabled': False,
                'condition': 'false'
            }
            
            breakpoints.append(breakpoint)
            store_breakpoint(conn, breakpoint)
        
        conn.commit()
        conn.close()
        
        print(f"[S4]  Set {len(breakpoints)} breakpoints (all disabled)")
        
        # Update state
        state['current_step'] = 'S4'
        state['breakpoints'] = breakpoints
        
        return state
    
    except Exception as e:
        print(f"[S4] X Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S4 breakpoint setup failed: {e}"
        return state
