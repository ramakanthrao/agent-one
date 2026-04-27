"""
Analysis tools for architectural pattern detection and async flow correlation.
"""

from typing import Dict, Any, List
import re


def detect_architecture_patterns(source: str) -> Dict[str, Any]:
    """
    Detect architectural patterns in JavaScript source code.
    
    Detects:
    - Framework (React, Vue, Angular)
    - State management (Redux, MobX, Zustand)
    - Side effects (Redux-Saga, Redux-Thunk)
    
    Args:
        source: JavaScript source code (minified or beautified)
    
    Returns:
        Dict with detected patterns and confidence scores
    """
    patterns = {
        'framework': None,
        'framework_confidence': 0.0,
        'state_management': None,
        'state_confidence': 0.0,
        'side_effects': None,
        'side_effects_confidence': 0.0
    }
    
    # Framework detection
    framework_markers = {
        'React': [
            r'React\.createElement',
            r'ReactDOM\.render',
            r'useState',
            r'useEffect',
            r'\.jsx',
            r'Component\(',
        ],
        'Vue': [
            r'Vue\.createApp',
            r'createApp\(',
            r'defineComponent',
            r'\.vue',
            r'ref\(',
            r'reactive\(',
        ],
        'Angular': [
            r'angular\.module',
            r'@Component',
            r'@Injectable',
            r'ngOnInit',
        ]
    }
    
    for framework, markers in framework_markers.items():
        count = sum(1 for marker in markers if re.search(marker, source))
        confidence = min(count / len(markers), 1.0)
        if confidence > patterns['framework_confidence']:
            patterns['framework'] = framework
            patterns['framework_confidence'] = confidence
    
    # State management detection
    state_markers = {
        'Redux': [
            r'createStore',
            r'combineReducers',
            r'applyMiddleware',
            r'dispatch\(',
            r'getState\(',
            r'action\.type',
        ],
        'MobX': [
            r'makeObservable',
            r'observable',
            r'@observable',
            r'@action',
            r'runInAction',
        ],
        'Zustand': [
            r'create\(.*=>',
            r'useStore',
            r'set\(',
            r'get\(',
        ]
    }
    
    for state_mgmt, markers in state_markers.items():
        count = sum(1 for marker in markers if re.search(marker, source))
        confidence = min(count / len(markers), 1.0)
        if confidence > patterns['state_confidence']:
            patterns['state_management'] = state_mgmt
            patterns['state_confidence'] = confidence
    
    # Side effects detection
    side_effects_markers = {
        'Redux-Saga': [
            r'takeEvery',
            r'takeLatest',
            r'takeLeading',
            r'yield\s+call',
            r'yield\s+put',
            r'function\*',
        ],
        'Redux-Thunk': [
            r'dispatch\(',
            r'getState\(',
            r'=>.*dispatch',
            r'async.*dispatch',
        ]
    }
    
    for side_effect, markers in side_effects_markers.items():
        count = sum(1 for marker in markers if re.search(marker, source))
        confidence = min(count / len(markers), 1.0)
        if confidence > patterns['side_effects_confidence']:
            patterns['side_effects'] = side_effect
            patterns['side_effects_confidence'] = confidence
    
    return patterns


def correlate_async_operations(operations: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Correlate async operations into flows and detect anomalies.
    
    Args:
        operations: List of async operations from database
    
    Returns:
        Tuple of (flows, anomalies)
    """
    flows = []
    anomalies = []
    
    # Group by correlation_id
    correlation_groups = {}
    for op in operations:
        corr_id = op.get('correlation_id')
        if corr_id:
            if corr_id not in correlation_groups:
                correlation_groups[corr_id] = []
            correlation_groups[corr_id].append(op)
    
    # Analyze each group
    for corr_id, ops in correlation_groups.items():
        if not ops:
            continue
        
        # Sort by timestamp
        ops_sorted = sorted(ops, key=lambda x: x.get('timestamp', 0))
        
        # Create flow
        flow = {
            'flow_name': f"Flow_{corr_id}",
            'start_operation_id': ops_sorted[0]['id'],
            'end_operation_id': ops_sorted[-1]['id'],
            'operations': [op['id'] for op in ops_sorted],
            'anomalies': []
        }
        
        # Check for race conditions
        initiated_ops = [o for o in ops_sorted if o.get('status') == 'initiated']
        if len(initiated_ops) > 1:
            # Multiple initiations = potential race
            time_diff = initiated_ops[1]['timestamp'] - initiated_ops[0]['timestamp']
            if time_diff < 100:  # Within 100ms
                anomaly = {
                    'type': 'race_condition',
                    'correlation_id': corr_id,
                    'time_diff_ms': time_diff,
                    'operation_ids': [o['id'] for o in initiated_ops]
                }
                flow['anomalies'].append(anomaly)
                anomalies.append(anomaly)
        
        # Check for missing responses
        completed_ops = [o for o in ops_sorted if o.get('status') == 'completed']
        if initiated_ops and not completed_ops:
            anomaly = {
                'type': 'missing_response',
                'correlation_id': corr_id,
                'initiated_at': initiated_ops[0]['timestamp']
            }
            flow['anomalies'].append(anomaly)
            anomalies.append(anomaly)
        
        # Check for out-of-order execution
        for i in range(len(ops_sorted) - 1):
            if ops_sorted[i]['timestamp'] > ops_sorted[i+1]['timestamp']:
                anomaly = {
                    'type': 'out_of_order',
                    'correlation_id': corr_id,
                    'operation_ids': [ops_sorted[i]['id'], ops_sorted[i+1]['id']]
                }
                flow['anomalies'].append(anomaly)
                anomalies.append(anomaly)
        
        flows.append(flow)
    
    return flows, anomalies


def search_source_for_symbols(source_code: str, symbols: List[str]) -> List[Dict[str, Any]]:
    """
    Search source code for minified symbols (for source mapping).
    
    Args:
        source_code: Source file contents
        symbols: List of symbols to search for
    
    Returns:
        List of matches with line numbers
    """
    matches = []
    lines = source_code.split('\n')
    
    for symbol in symbols:
        for i, line in enumerate(lines):
            if symbol in line:
                matches.append({
                    'symbol': symbol,
                    'line': i + 1,
                    'context': line.strip()
                })
    
    return matches
