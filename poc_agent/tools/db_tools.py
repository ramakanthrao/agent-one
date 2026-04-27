"""
SQLite database operations for PoC.
Implements the schema from poc-design.md (simplified - no full AST).
"""

import sqlite3
from typing import Dict, Any, List
import json


def initialize_database(db_path: str) -> None:
    """
    Create SQLite database with PoC schema.
    Schema from poc-design.md (simplified - no full AST).
    
    Args:
        db_path: Path to SQLite database file
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Scripts table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS scripts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            script_id TEXT UNIQUE,
            url TEXT,
            hash TEXT,
            size_bytes INTEGER,
            type TEXT,
            discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Breakpoint locations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS breakpoint_locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            script_id TEXT,
            line INTEGER,
            column INTEGER,
            FOREIGN KEY (script_id) REFERENCES scripts(script_id)
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_breakpoint_loc ON breakpoint_locations(script_id, line)')
    
    # Architecture table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS architecture (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE,
            value TEXT,
            evidence TEXT,
            confidence REAL
        )
    ''')
    
    # Async operations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS async_operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp REAL,
            operation_type TEXT,
            initiator TEXT,
            url TEXT,
            event_type TEXT,
            status TEXT,
            duration_ms REAL,
            request_data TEXT,
            response_data TEXT,
            correlation_id TEXT
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_async_timestamp ON async_operations(timestamp)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_async_correlation ON async_operations(correlation_id)')
    
    # Async flows table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS async_flows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flow_name TEXT,
            start_operation_id INTEGER,
            end_operation_id INTEGER,
            operations TEXT,
            anomalies TEXT,
            FOREIGN KEY (start_operation_id) REFERENCES async_operations(id),
            FOREIGN KEY (end_operation_id) REFERENCES async_operations(id)
        )
    ''')
    
    # Breakpoints table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS breakpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            breakpoint_id TEXT UNIQUE,
            script_id TEXT,
            line INTEGER,
            column INTEGER,
            strategy TEXT,
            enabled BOOLEAN,
            condition TEXT,
            FOREIGN KEY (script_id) REFERENCES scripts(script_id)
        )
    ''')
    
    # Runtime observations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS runtime_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            breakpoint_id TEXT,
            call_stack TEXT,
            async_stack_trace TEXT,
            variables_inspected TEXT,
            source_snippet TEXT,
            finding TEXT,
            FOREIGN KEY (breakpoint_id) REFERENCES breakpoints(breakpoint_id)
        )
    ''')
    
    # Source mappings table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS source_mappings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            minified_symbol TEXT,
            source_file TEXT,
            source_line INTEGER,
            confidence REAL
        )
    ''')
    
    # Timeline events table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS timeline_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            step_number INTEGER,
            timestamp REAL,
            event_type TEXT,
            event_data TEXT
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_timeline_step ON timeline_events(step_number)')
    
    conn.commit()
    conn.close()
    print(f"[DB] Initialized database: {db_path}")


def store_script(conn: sqlite3.Connection, script: Dict[str, Any]) -> None:
    """Store a script in the database."""
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR IGNORE INTO scripts (script_id, url, size_bytes, type)
        VALUES (?, ?, ?, ?)
    ''', (
        script['scriptId'],
        script['url'],
        len(script.get('source', '')),
        'app'  # Simplified: all are 'app' type in PoC
    ))


def store_architecture(conn: sqlite3.Connection, architecture: Dict[str, Any]) -> None:
    """Store architectural findings in the database."""
    cursor = conn.cursor()
    for key in ['framework', 'state_management', 'side_effects']:
        if architecture.get(key):
            cursor.execute('''
                INSERT OR REPLACE INTO architecture (key, value, confidence)
                VALUES (?, ?, ?)
            ''', (
                key,
                architecture[key],
                architecture.get('confidence', {}).get(key, 0.0)
            ))


def store_async_operation(conn: sqlite3.Connection, operation: Dict[str, Any]) -> int:
    """
    Store an intercepted async operation.
    Returns the operation ID.
    """
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO async_operations 
        (timestamp, operation_type, initiator, url, event_type, status, 
         correlation_id, request_data, response_data)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        operation.get('timestamp'),
        operation.get('type'),
        operation.get('initiator'),
        operation.get('url'),
        operation.get('eventType'),
        operation.get('status'),
        operation.get('correlationId'),
        json.dumps(operation.get('requestData')) if operation.get('requestData') else None,
        json.dumps(operation.get('responseData')) if operation.get('responseData') else None
    ))
    return cursor.lastrowid


def get_all_async_operations(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Retrieve all async operations ordered by timestamp."""
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM async_operations ORDER BY timestamp ASC')
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in rows]


def store_async_flow(conn: sqlite3.Connection, flow: Dict[str, Any]) -> None:
    """Store an analyzed async flow."""
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO async_flows (flow_name, start_operation_id, end_operation_id, operations, anomalies)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        flow['flow_name'],
        flow['start_operation_id'],
        flow['end_operation_id'],
        json.dumps(flow['operations']),
        json.dumps(flow['anomalies'])
    ))


def store_breakpoint(conn: sqlite3.Connection, breakpoint: Dict[str, Any]) -> None:
    """Store a breakpoint."""
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO breakpoints 
        (breakpoint_id, script_id, line, column, strategy, enabled, condition)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        breakpoint['breakpoint_id'],
        breakpoint['script_id'],
        breakpoint['line'],
        breakpoint['column'],
        breakpoint.get('strategy', ''),
        breakpoint.get('enabled', False),
        breakpoint.get('condition', 'false')
    ))


def store_observation(conn: sqlite3.Connection, observation: Dict[str, Any]) -> None:
    """Store a runtime observation."""
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO runtime_observations 
        (breakpoint_id, call_stack, async_stack_trace, variables_inspected, source_snippet, finding)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        observation.get('breakpoint_id'),
        json.dumps(observation.get('call_stack', [])),
        json.dumps(observation.get('async_stack_trace', [])),
        json.dumps(observation.get('variables', {})),
        observation.get('source_snippet', ''),
        observation.get('finding', '')
    ))


def get_all_breakpoints(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Retrieve all breakpoints."""
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM breakpoints')
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in rows]
