"""
S3.5 - Async Flow Tracer

Correlates captured async operations into flows.
Detects race conditions, missing responses, out-of-order execution.
"""

from poc_agent.state import PoCState
from poc_agent.tools.db_tools import get_all_async_operations, store_async_flow
from poc_agent.tools.analysis_tools import correlate_async_operations
import sqlite3


def async_tracer_node(state: PoCState) -> PoCState:
    """
    S3.5 Node: Analyze async operations for anomalies.
    
    Steps:
    1. Retrieve all async operations from database
    2. Correlate by correlation_id
    3. Detect anomalies:
       - Race conditions (multiple requests within 100ms)
       - Missing responses (initiated but no completed)
       - Out-of-order execution
    4. Store flows and anomalies in database
    
    Args:
        state: Current PoC state
    
    Returns:
        Updated state with async_flows and anomalies
    """
    print("\n[S3.5] Async Flow Tracer...")
    
    try:
        # Connect to database
        conn = sqlite3.connect(state['db_path'])
        
        # 1. Get all async operations
        print("[S3.5] Retrieving async operations from database...")
        operations = get_all_async_operations(conn)
        
        if not operations:
            print("[S3.5] No async operations captured - skipping async analysis")
            state['current_step'] = 'S3.5'
            state['async_flows'] = []
            state['anomalies'] = []
            return state
        
        print(f"[S3.5] Analyzing {len(operations)} async operations...")
        
        # 2. Correlate into flows and detect anomalies
        flows, anomalies = correlate_async_operations(operations)
        
        print(f"[S3.5] Found {len(flows)} async flows")
        print(f"[S3.5] Detected {len(anomalies)} anomalies")
        
        # Log anomalies
        if anomalies:
            print("\n[S3.5] ⚠️  Anomalies detected:")
            for anomaly in anomalies:
                anomaly_type = anomaly.get('type')
                if anomaly_type == 'race_condition':
                    print(f"     • Race condition: {anomaly.get('time_diff_ms', 0):.1f}ms gap "
                          f"(correlation: {anomaly.get('correlation_id')})")
                elif anomaly_type == 'missing_response':
                    print(f"     • Missing response: {anomaly.get('correlation_id')}")
                elif anomaly_type == 'out_of_order':
                    print(f"     • Out-of-order execution: {anomaly.get('correlation_id')}")
        else:
            print("[S3.5] No anomalies detected")
        
        # 3. Store flows in database
        for flow in flows:
            store_async_flow(conn, flow)
        
        conn.commit()
        conn.close()
        
        # Update state
        state['current_step'] = 'S3.5'
        state['async_flows'] = flows
        state['anomalies'] = anomalies
        
        print(f"[S3.5]  Async flow analysis complete")
        
        return state
    
    except Exception as e:
        print(f"[S3.5] X Error: {e}")
        import traceback
        traceback.print_exc()
        state['error'] = f"S3.5 async tracer failed: {e}"
        return state
