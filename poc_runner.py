#!/usr/bin/env python3
"""
PoC Runner — Entry point for bug-fixing PoC.

Usage:
    python poc_runner.py <bug_report_json_path>

Example:
    python poc_runner.py schemas/bug_report_example.json
"""

import sys
import json
import os
from pathlib import Path
from datetime import datetime
import sqlite3
from dotenv import load_dotenv

# Load environment variables from poc_agent/.env
env_path = Path(__file__).parent / 'poc_agent' / '.env'
load_dotenv(dotenv_path=env_path)

from poc_agent.graph import create_poc_graph
from poc_agent.state import PoCState
from poc_agent.tools.db_tools import initialize_database


def main():
    # 1. Parse CLI arguments
    if len(sys.argv) != 2:
        print("Usage: python poc_runner.py <bug_report_json_path>")
        print("\nExample:")
        print("  python poc_runner.py schemas/bug_report_example.json")
        sys.exit(1)
    
    # Check mock mode
    use_mock = os.getenv('MOCK_CHROME', 'true').lower() == 'true'
    if use_mock:
        print("\n" + "="*80)
        print("[!] RUNNING IN MOCK MODE (no real browser)")
        print("="*80)
        print("This mode uses fake scripts and generic root causes for testing.")
        print("To use a REAL browser, set environment variable: MOCK_CHROME=false")
        print("="*80 + "\n")
    else:
        print("\n" + "="*80)
        print("[REAL BROWSER MODE] Connecting to Chrome via MCP")
        print("="*80)
        print("Make sure:")
        print("  1. Your app is running (e.g., http://localhost:4173)")
        print("  2. chrome-devtools-mcp is available (npx chrome-devtools-mcp@latest)")
        print("="*80 + "\n")
    
    bug_report_path = Path(sys.argv[1])
    if not bug_report_path.exists():
        print(f"Error: Bug report not found: {bug_report_path}")
        sys.exit(1)
    
    # 2. Load bug report
    print(f"[PoC Runner] Loading bug report: {bug_report_path}")
    with open(bug_report_path, 'r', encoding='utf-8') as f:
        bug_report = json.load(f)
    
    # 3. Create working directory
    bug_id = bug_report.get('id', bug_report.get('bug_id', 'UNKNOWN'))
    timestamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    work_dir = Path('poc-working') / f"{bug_id}_{timestamp}"
    work_dir.mkdir(parents=True, exist_ok=True)
    
    # Create subdirectories
    (work_dir / 'screenshots').mkdir(exist_ok=True)
    (work_dir / 'timeline').mkdir(exist_ok=True)
    
    # 4. Initialize SQLite database
    db_path = work_dir / 'working_memory.db'
    initialize_database(str(db_path))
    
    print(f"\n[PoC Runner] Starting bug fix for: {bug_id}")
    print(f"[PoC Runner] Working directory: {work_dir}")
    print(f"[PoC Runner] Database: {db_path}\n")
    
    # 5. Create initial state
    initial_state: PoCState = {
        'bug_report': bug_report,
        'work_dir': str(work_dir),
        'db_path': str(db_path),
        'bug_id': bug_id,
        'current_step': 'S1',
        'reproduction_successful': False,
        'issue_step_index': None,
        'screenshots': [],
        'architecture': {},
        'scripts': [],
        'async_flows': [],
        'anomalies': [],
        'breakpoints': [],
        'observations': [],
        'root_cause': None,
        'source_mapping': {},
        'bug_location': None,
        'fix_diff': None,
        'fix_applied': False,
        'verification_passed': False,
        'error': None,
        'report_path': str(work_dir / 'report.md')
    }
    
    # 6. Create and run LangGraph agent
    print("[PoC Runner] Creating LangGraph agent...")
    try:
        graph = create_poc_graph()
    except Exception as e:
        print(f"\n[FATAL ERROR] Could not create graph: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("[PoC Runner] Running agent workflow...\n")
    print("=" * 80)
    
    try:
        # Run the graph (synchronous execution)
        final_state = graph.invoke(initial_state)
        
        print("=" * 80)
        print()
        
        # 7. Check final status
        if final_state.get('verification_passed'):
            print(f"[SUCCESS] Bug {bug_id} fixed and verified!")
            print(f"\nReport: {final_state['report_path']}")
            sys.exit(0)
        elif final_state.get('error'):
            print(f"[FAILURE] Bug {bug_id} could not be fixed")
            print(f"\nError: {final_state['error']}")
            print(f"Report: {final_state['report_path']}")
            sys.exit(1)
        else:
            print(f"[INCOMPLETE] Bug {bug_id} processing incomplete")
            print(f"Report: {final_state['report_path']}")
            sys.exit(1)
    
    except KeyboardInterrupt:
        print("\n\n[INTERRUPTED] Cancelled by user")
        sys.exit(130)
    
    except Exception as e:
        print(f"\n\n[FATAL ERROR] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
