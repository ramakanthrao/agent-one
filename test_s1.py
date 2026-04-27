"""
Test S1 - Bug Reception node with different bug report formats
"""
import json
import sys
from pathlib import Path

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from poc_agent.nodes.s1_bug_reception import bug_reception_node
from poc_agent.state import PoCState

def test_bug_report(filepath):
    """Test S1 with a bug report file"""
    print(f"\n{'='*80}")
    print(f"Testing: {filepath}")
    print('='*80)
    
    # Load bug report
    with open(filepath, 'r') as f:
        bug_report = json.load(f)
    
    # Create initial state
    state = PoCState(
        bug_report=bug_report,
        work_dir='./test_output',
        db_path=':memory:',
        current_step='START'
    )
    
    # Run S1
    result_state = bug_reception_node(state)
    
    # Check results
    print(f"\n[TEST] Result:")
    if result_state.get('error'):
        print(f"  ERROR: {result_state['error']}")
        return False
    else:
        print(f"  SUCCESS")
        print(f"  Current step: {result_state.get('current_step')}")
        print(f"  Bug ID: {result_state['bug_report']['id']}")
        print(f"  Steps: {len(result_state['bug_report']['reproduction_steps'])}")
        
        # Show step formats
        steps = result_state['bug_report']['reproduction_steps']
        print(f"\n  Step format:")
        for i, step in enumerate(steps[:3], 1):  # Show first 3
            if isinstance(step, str):
                print(f"    {i}. [STRING] {step[:50]}...")
            else:
                print(f"    {i}. [DICT] action={step.get('action')}")
        
        return True

if __name__ == '__main__':
    # Test both formats
    test1 = test_bug_report('schemas/bug_report_start_task_navigation.json')
    test2 = test_bug_report('schemas/bug_report_start_task_navigation_copy.json')
    
    print(f"\n{'='*80}")
    print(f"SUMMARY:")
    print(f"  bug_report_start_task_navigation.json: {'PASS' if test1 else 'FAIL'}")
    print(f"  bug_report_start_task_navigation_copy.json: {'PASS' if test2 else 'FAIL'}")
    print('='*80)
    
    sys.exit(0 if (test1 and test2) else 1)
