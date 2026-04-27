"""
Test S2 - Reproduction node with different bug report formats
"""
import json
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).parent / 'poc_agent' / '.env')

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from poc_agent.nodes.s1_bug_reception import format_bug_report
from poc_agent.nodes.s2_reproduction import reproduction_node
from poc_agent.state import PoCState

def test_bug_report(filepath):
    """Test S1 + S2 with a bug report file"""
    print(f"\n{'='*80}")
    print(f"Testing S1 + S2 with: {filepath}")
    print('='*80)
    
    # Load bug report
    with open(filepath, 'r') as f:
        bug_report = json.load(f)
    
    # Create initial state (TypedDict is just a dict with type hints)
    state: PoCState = {
        'raw_report': bug_report,
        'bug_report': json.dumps(bug_report),
        'work_dir': './test_output',
        'db_path': ':memory:',
        'bug_id': bug_report.get('id', 'TEST'),
        'url': bug_report.get('url', ''),
        'current_step': 'START',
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
        'report_path': ''
    }
    
    # Run S1 first (normalizes the bug report)
    print("\n[TEST] Running S1...")
    formatted_report = format_bug_report(bug_report)
    state['bug_report'] = formatted_report
    
    # Run S2
    print("\n[TEST] Running S2...")
    result_state = reproduction_node(state)
    
    # Check results
    print(f"\n[TEST] Result:")
    if result_state.get('error'):
        print(f"  ERROR: {result_state['error']}")
        return False
    else:
        print(f"  Current step: {result_state.get('current_step')}")
        
        observations = result_state.get('observations', {})
        tool_calls = observations.get('tool_calls_made', 0)
        tool_responses = observations.get('tool_responses', 0)
        
        print(f"\n  Tool calls made: {tool_calls}")
        print(f"  Tool responses: {tool_responses}")
        print(f"  Final response length: {len(observations.get('final_response', ''))}")
        
        # Check if agent actually executed tools
        if tool_calls == 0:
            print(f"\n  WARNING: No tool calls were made!")
            return False
        
        if tool_responses < tool_calls:
            print(f"\n  WARNING: Some tool calls failed ({tool_calls} calls, {tool_responses} responses)")
        
        print(f"\n  SUCCESS: Agent executed {tool_calls} tool calls successfully!")
        
        # Print final root cause analysis
        final_response = observations.get('final_response', '')
        if final_response and final_response != 'No response':
            print(f"\n{'='*80}")
            print(f"ROOT CAUSE ANALYSIS")
            print(f"{'='*80}")
            print(final_response)
            print(f"{'='*80}\n")
        
        # Save results to output folder
        output_dir = Path(state['work_dir']) / f"S2_{state['bug_id']}"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save conversation
        conversation_file = output_dir / "conversation.json"
        with open(conversation_file, 'w', encoding='utf-8') as f:
            json.dump({
                'messages': observations.get('agent_messages', []),
                'tool_calls_made': tool_calls,
                'tool_responses': tool_responses
            }, f, indent=2)
        
        # Save final analysis
        analysis_file = output_dir / "root_cause_analysis.md"
        with open(analysis_file, 'w', encoding='utf-8') as f:
            f.write(final_response)
        
        print(f"[TEST] Results saved to: {output_dir}")
        
        return True

if __name__ == '__main__':
    # Test with string format
    test2 = test_bug_report('schemas/bug_report_start_task_navigation_copy.json')
    
    print(f"\n{'='*80}")
    print(f"SUMMARY:")
    print(f"  bug_report_start_task_navigation_copy.json: {'PASS' if test2 else 'FAIL'}")
    print('='*80)
    
    sys.exit(0 if test2 else 1)
