"""
LangGraph state machine for PoC agent.
Defines the workflow: S1 → S2 → S3 → S3.5 → S4 → S5 → S6 → S7 → S8
"""

from langgraph.graph import StateGraph, END
from poc_agent.state import PoCState

# Import node implementations
from poc_agent.nodes.s1_bug_reception import bug_reception_node
from poc_agent.nodes.s2_reproduction import reproduction_node
from poc_agent.nodes.s3_architecture import architecture_discovery_node
from poc_agent.nodes.s3_5_async_tracer import async_tracer_node
from poc_agent.nodes.s4_breakpoint_setup import breakpoint_setup_node
from poc_agent.nodes.s5_debugging import debugging_node
from poc_agent.nodes.s6_source_mapping import source_mapping_node
from poc_agent.nodes.s7_fix_generation import fix_generation_node
from poc_agent.nodes.s8_verification import verification_node


def should_continue_after_reproduction(state: PoCState) -> str:
    """Conditional edge: Only continue if reproduction succeeded."""
    if state.get('error'):
        return 'FAIL'
    if state.get('reproduction_successful'):
        return 'S3'
    return 'FAIL'


def should_continue_after_debugging(state: PoCState) -> str:
    """Conditional edge: Only continue if root cause found."""
    if state.get('error'):
        return 'FAIL'
    if state.get('root_cause'):
        return 'S6'
    return 'FAIL'


def should_continue_after_verification(state: PoCState) -> str:
    """Conditional edge: Success or failure."""
    if state.get('verification_passed'):
        return 'SUCCESS'
    return 'FAIL'


def create_poc_graph() -> StateGraph:
    """
    Create the LangGraph state machine.
    
    Flow:
        S1 → S2 → (check) → S3 → S3.5 → S4 → S5 → (check) → S6 → S7 → S8 → (check) → END
    
    Returns:
        Compiled StateGraph ready for execution
    """
    # Create graph
    workflow = StateGraph(PoCState)
    
    # Add nodes (one per step in poc-design.md)
    workflow.add_node("S1_bug_reception", bug_reception_node)
    workflow.add_node("S2_reproduction", reproduction_node)
    workflow.add_node("S3_architecture", architecture_discovery_node)
    workflow.add_node("S3.5_async_tracer", async_tracer_node)
    workflow.add_node("S4_breakpoint_setup", breakpoint_setup_node)
    workflow.add_node("S5_debugging", debugging_node)
    workflow.add_node("S6_source_mapping", source_mapping_node)
    workflow.add_node("S7_fix_generation", fix_generation_node)
    workflow.add_node("S8_verification", verification_node)
    workflow.add_node("FAIL", lambda state: state)  # Terminal fail node
    workflow.add_node("SUCCESS", lambda state: state)  # Terminal success node
    
    # Set entry point
    workflow.set_entry_point("S1_bug_reception")
    
    # Add edges (linear flow with conditional branches)
    workflow.add_edge("S1_bug_reception", "S2_reproduction")
    workflow.add_conditional_edges(
        "S2_reproduction",
        should_continue_after_reproduction,
        {
            'S3': 'S3_architecture',
            'FAIL': 'FAIL'
        }
    )
    workflow.add_edge("S3_architecture", "S3.5_async_tracer")
    workflow.add_edge("S3.5_async_tracer", "S4_breakpoint_setup")
    workflow.add_edge("S4_breakpoint_setup", "S5_debugging")
    workflow.add_conditional_edges(
        "S5_debugging",
        should_continue_after_debugging,
        {
            'S6': 'S6_source_mapping',
            'FAIL': 'FAIL'
        }
    )
    workflow.add_edge("S6_source_mapping", "S7_fix_generation")
    workflow.add_edge("S7_fix_generation", "S8_verification")
    workflow.add_conditional_edges(
        "S8_verification",
        should_continue_after_verification,
        {
            'SUCCESS': 'SUCCESS',
            'FAIL': 'FAIL'
        }
    )
    
    # Terminal nodes
    workflow.add_edge("FAIL", END)
    workflow.add_edge("SUCCESS", END)
    
    # Compile and return
    return workflow.compile()
