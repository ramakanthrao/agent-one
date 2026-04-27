"""
S1 - Bug Report Formatting

Formats bug reports for the agent.
"""

from typing import Dict, Any


def format_bug_report(report: Dict[str, Any]) -> str:
    """Convert a bug report dict into a clear task for the agent."""
    steps = report.get("reproduction_steps", report.get("steps_to_reproduce", []))
    
    # Convert dict steps to readable strings
    formatted_steps = []
    for step in steps:
        if isinstance(step, dict):
            # Convert structured step to human-readable string
            action = step.get('action', 'unknown')
            if action == 'navigate':
                formatted_steps.append(f"Navigate to {step.get('url', 'N/A')}")
            elif action == 'type':
                formatted_steps.append(f"Type '{step.get('value', '')}' into {step.get('selector', 'element')}")
            elif action == 'click':
                formatted_steps.append(f"Click {step.get('selector', 'element')}")
            elif action == 'wait':
                formatted_steps.append(f"Wait for {step.get('selector', 'element')}")
            else:
                # Fallback for unknown actions
                formatted_steps.append(f"{action.title()} on {step.get('selector', step.get('target', 'element'))}")
        else:
            # Already a string
            formatted_steps.append(str(step))
    
    numbered = "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(formatted_steps))
    issue_step = report.get("issue_step", len(steps))

    return (
        f"BUG REPORT\n"
        f"----------\n"
        f"ID:          {report.get('id', 'N/A')}\n"
        f"Title:       {report.get('title', 'N/A')}\n"
        f"Description: {report.get('description', 'N/A')}\n"
        f"Start URL:   {report.get('start_url', report.get('url', 'N/A'))}\n"
        f"Expected:    {report.get('expected_behavior', report.get('expected_result', 'N/A'))}\n"
        f"Actual:      {report.get('actual_behavior', report.get('actual_result', 'N/A'))}\n"
        f"Issue step:  {issue_step} (capture diagnostics here)\n\n"
        f"Steps to reproduce:\n{numbered}\n\n"
        f"YOUR TASK:\n"
        f"1. Reproduce this bug using the available browser tools\n"
        f"2. Capture diagnostics at step {issue_step} (snapshot, console, network, runtime URL)\n"
        f"3. Investigate root cause systematically:\n"
        f"   - Find the handler code for the failing action\n"
        f"   - Trace data flow from handler to outcome\n"
        f"   - For navigation bugs: compare route constants against route definitions\n"
        f"   - For form bugs: check validation and API endpoints\n"
        f"   - Quote exact code from source files as evidence\n"
        f"4. Provide concrete fix with high confidence when evidence is direct\n\n"
        f"Be vigilant and evidence-based: avoid assumptions, quote exact observed code/evidence, "
        f"compare configuration against implementation, and lower confidence if uncertain. "
        f"Use fresh snapshot right before each click/fill/type action and do not reuse stale UIDs."
    )