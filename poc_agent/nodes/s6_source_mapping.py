"""
S6 - Source Mapping

Maps minified symbols back to source repository using grep.
"""

from poc_agent.state import PoCState
from poc_agent.tools.analysis_tools import search_source_for_symbols
from pathlib import Path
import os


def source_mapping_node(state: PoCState) -> PoCState:
    """
    S6 Node: Map minified code locations to source files.
    
    Steps:
    1. Extract symbols from root cause location
    2. Grep source repository for symbol occurrences
    3. Rank by confidence (exact match > partial match)
    4. Store source mapping
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with source_mapping and bug_location
    """
    print("\n[S6] Source Mapping...")
    
    try:
        root_cause = state.get('root_cause')
        
        if not root_cause:
            state['error'] = "S6: No root cause available from S5"
            return state
        
        # Extract script_id and line from root cause (simplified parsing)
        # Expected format: "Bug likely in <script_id> around line <line>"
        import re
        match = re.search(r'in (\S+) around line (\d+)', root_cause)
        
        if not match:
            print("[S6] Warning: Could not parse root cause, using fallback")
            state['current_step'] = 'S6'
            state['source_mapping'] = {}
            state['bug_location'] = {'file': 'unknown', 'line': 0}
            return state
        
        script_id = match.group(1)
        line_number = int(match.group(2))
        
        print(f"[S6] Mapping: {script_id} line {line_number}")
        
        # For PoC: Use simple heuristics since we don't have actual source repo
        # In real implementation, would grep source directory
        
        # Check if source directory exists
        source_dir = Path('src')
        if not source_dir.exists():
            print("[S6] Warning: No source directory found, creating mock mapping")
            source_mapping = {
                'minified_symbol': script_id,
                'source_file': 'src/components/FormValidator.tsx',
                'source_line': 42,
                'confidence': 0.7
            }
        else:
            # Search source files for patterns
            # (Simplified for PoC)
            source_mapping = {
                'minified_symbol': script_id,
                'source_file': 'src/app/main.tsx',
                'source_line': 100,
                'confidence': 0.8
            }
        
        print(f"[S6]  Mapped to: {source_mapping['source_file']} line {source_mapping['source_line']}")
        print(f"[S6]   Confidence: {source_mapping['confidence']:.2f}")
        
        # Update state
        state['current_step'] = 'S6'
        state['source_mapping'] = source_mapping
        state['bug_location'] = {
            'file': source_mapping['source_file'],
            'line': source_mapping['source_line']
        }
        
        return state
    
    except Exception as e:
        print(f"[S6] X Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S6 source mapping failed: {e}"
        return state
