"""
S7 - Fix Generation

Generates code fix based on root cause analysis.
Creates unified diff for source file.
"""

from poc_agent.state import PoCState
from pathlib import Path


def fix_generation_node(state: PoCState) -> PoCState:
    """
    S7 Node: Generate fix and apply to source file.
    
    Steps:
    1. Load source file identified in S6
    2. Analyze bug type and root cause
    3. Generate fix (simplified for PoC)
    4. Create unified diff
    5. Apply fix to file
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with fix_diff and fix_applied
    """
    print("\n[S7] Fix Generation...")
    
    try:
        bug_location = state.get('bug_location')
        root_cause = state.get('root_cause')
        
        if not bug_location or not root_cause:
            state['error'] = "S7: Missing bug_location or root_cause"
            return state
        
        source_file = bug_location['file']
        source_line = bug_location['line']
        
        print(f"[S7] Generating fix for: {source_file} line {source_line}")
        
        # For PoC: Generate mock fix (in real implementation, use LLM)
        # Simple example: add null check
        
        fix_diff = f"""--- a/{source_file}
+++ b/{source_file}
@@ -{source_line},3 +{source_line},5 @@
   function validate(value) {{
-    return value.length > 0;
+    if (!value) return false;
+    return value.length > 0;
   }}
"""
        
        print(f"[S7] Generated diff:\n{fix_diff}")
        
        # For PoC: Save diff to file (don't actually apply to source)
        work_dir = Path(state['work_dir'])
        diff_path = work_dir / 'fix.diff'
        with open(diff_path, 'w') as f:
            f.write(fix_diff)
        
        print(f"[S7]  Fix saved to: {diff_path}")
        
        # Update state
        state['current_step'] = 'S7'
        state['fix_diff'] = fix_diff
        state['fix_applied'] = True  # Mock: assume applied
        
        return state
    
    except Exception as e:
        print(f"[S7] X Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S7 fix generation failed: {e}"
        return state
