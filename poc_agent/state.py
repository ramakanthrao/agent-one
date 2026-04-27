"""
State schema for PoC agent.
All nodes read from and write to this shared state.
"""

from typing import TypedDict, List, Dict, Any, Optional


class PoCState(TypedDict):
    """
    Shared state passed through all LangGraph nodes.
    """
    # Input
    raw_report: Dict[str, Any]          # Original JSON from bug_report.json
    bug_report: str          # formatted bug report (stringified JSON for LLM input)
    work_dir: str                       # Path to working directory
    db_path: str                        # Path to SQLite DB
    bug_id: str                         # Bug identifier
    url: str
    # Step tracking
    current_step: str                   # 'S1', 'S2', 'S3', etc.
    
    # S2 - Reproduction
    reproduction_successful: bool
    issue_step_index: Optional[int]     # Which step the bug appears at
    screenshots: List[str]              # Paths to screenshot files
    
    # S3 - Architecture
    architecture: Dict[str, Any]        # {framework, state_mgmt, side_effects}
    scripts: List[Dict[str, Any]]       # Chrome script list
    
    # S3.5 - Async flows
    async_flows: List[Dict[str, Any]]   # Detected async operation flows
    anomalies: List[Dict[str, Any]]     # Race conditions, missing responses, etc.
    
    # S4 - Breakpoint setup
    breakpoints: List[Dict[str, Any]]   # All breakpoints (disabled initially)
    
    # S5 - Debugging observations
    observations: List[Dict[str, Any]]  # Runtime observations from breakpoints
    root_cause: Optional[str]           # Root cause description
    
    # S6 - Source mapping
    source_mapping: Dict[str, Any]      # Minified symbol → source file mapping
    bug_location: Optional[Dict[str, str]]  # {file, line, function}
    
    # S7 - Fix generation
    fix_diff: Optional[str]             # Unified diff
    fix_applied: bool
    
    # S8 - Verification
    verification_passed: bool
    
    # Error handling
    error: Optional[str]                # Error message if any step fails
    
    # Output
    report_path: str                    # Path to final markdown report
