"""
Copilot SDK Bridge Server
==========================
Exposes an OpenAI-compatible HTTP endpoint backed by the GitHub Copilot SDK.

This allows LangChain/LangGraph agents to use the Copilot SDK as their LLM backend
via the standard OpenAI API interface.

Usage:
    python copilot_runtime/server.py

Prerequisites:
    1. Install GitHub Copilot CLI: https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli
    2. Login: copilot auth login
    3. Run: python copilot_runtime/server.py

Environment variables:
    COPILOT_RUNTIME_PORT  - Port to run the server on (default: 4000)
    COPILOT_MODEL         - Default model to use (default: gpt-4o)

Authentication (choose one):
    - GitHub CLI login: Run `copilot auth login` first
    - Environment variable: Set COPILOT_GITHUB_TOKEN, GH_TOKEN, or GITHUB_TOKEN
    - BYOK: Set provider config for custom API keys
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Thread
from queue import Queue, Empty

from flask import Flask, request, jsonify, Response, g, has_request_context

app = Flask(__name__)

# Configuration
DEFAULT_MODEL = os.getenv("COPILOT_MODEL", "gpt-4o")
PORT = int(os.getenv("COPILOT_RUNTIME_PORT", "4000"))
LOG_DIR = os.getenv("COPILOT_LOG_DIR", "logs")
LOG_LEVEL = os.getenv("COPILOT_LOG_LEVEL", "INFO")

# ─── Logging Setup ────────────────────────────────────────────────────────────

def setup_logging():
    """Configure logging to file and console."""
    log_path = Path(LOG_DIR)
    log_path.mkdir(parents=True, exist_ok=True)
    
    log_file = log_path / "copilot_server.log"
    
    # Create formatters
    file_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(request_id)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # File handler (rotating, max 10MB, keep 5 backups)
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10*1024*1024,
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    console_handler.setFormatter(console_formatter)
    
    # Configure root logger
    logger = logging.getLogger('copilot_server')
    logger.setLevel(logging.DEBUG)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

# Add filter to inject request_id into log records
class RequestIdFilter(logging.Filter):
    def filter(self, record):
        try:
            # Only access g when inside a request context
            from flask import has_request_context
            if has_request_context():
                record.request_id = getattr(g, 'request_id', 'NO_REQ_ID')
            else:
                record.request_id = 'STARTUP'
        except Exception:
            record.request_id = 'STARTUP'
        return True

logger = setup_logging()
logger.addFilter(RequestIdFilter())


def log_request(endpoint: str, data: dict | None = None):
    """Log incoming request."""
    logger.info(f"REQUEST  → {endpoint}")
    if data:
        # Truncate long content for readability
        log_data = truncate_for_log(data)
        logger.debug(f"REQUEST BODY: {json.dumps(log_data, indent=2)}")


def log_response(endpoint: str, response_data: dict, status_code: int = 200, duration_ms: float = 0):
    """Log outgoing response."""
    logger.info(f"RESPONSE ← {endpoint} | {status_code} | {duration_ms:.0f}ms")
    log_data = truncate_for_log(response_data)
    logger.debug(f"RESPONSE BODY: {json.dumps(log_data, indent=2)}")


def log_error(endpoint: str, error: str, status_code: int = 500):
    """Log error response."""
    logger.error(f"ERROR    ✗ {endpoint} | {status_code} | {error}")


def truncate_for_log(data: dict, max_content_len: int = 500) -> dict:
    """Truncate long content fields for logging."""
    if not isinstance(data, dict):
        return data
    
    result = {}
    for key, value in data.items():
        if key in ('content', 'prompt', 'text') and isinstance(value, str) and len(value) > max_content_len:
            result[key] = value[:max_content_len] + f"... [truncated, {len(value)} chars total]"
        elif key == 'messages' and isinstance(value, list):
            result[key] = [truncate_for_log(msg, max_content_len) if isinstance(msg, dict) else msg for msg in value]
        elif key == 'choices' and isinstance(value, list):
            result[key] = [truncate_for_log(c, max_content_len) if isinstance(c, dict) else c for c in value]
        elif key == 'message' and isinstance(value, dict):
            result[key] = truncate_for_log(value, max_content_len)
        elif isinstance(value, dict):
            result[key] = truncate_for_log(value, max_content_len)
        else:
            result[key] = value
    return result


@app.before_request
def before_request():
    """Assign request ID and start timer."""
    g.request_id = uuid.uuid4().hex[:8]
    g.start_time = time.time()


def run_async(coro):
    """Run async coroutine in a new event loop (for Flask sync context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    log_request("/health")
    response = {"status": "ok", "service": "copilot-sdk-bridge"}
    log_response("/health", response, 200, (time.time() - g.start_time) * 1000)
    return jsonify(response)


@app.route("/v1/models", methods=["GET"])
def list_models():
    """List available models (OpenAI-compatible)."""
    log_request("/v1/models")
    
    async def _list():
        from copilot import CopilotClient
        client = CopilotClient()
        await client.start()
        try:
            models = await client.list_models()
            return [
                {
                    "id": m.id if hasattr(m, 'id') else str(m),
                    "object": "model",
                    "created": int(time.time()),
                    "owned_by": "copilot",
                }
                for m in models
            ]
        finally:
            await client.stop()
    
    try:
        model_list = run_async(_list())
        response = {"object": "list", "data": model_list}
        log_response("/v1/models", response, 200, (time.time() - g.start_time) * 1000)
        return jsonify(response)
    except Exception as e:
        log_error("/v1/models", str(e))
        response = {
            "object": "list",
            "data": [{"id": DEFAULT_MODEL, "object": "model", "created": int(time.time()), "owned_by": "copilot"}]
        }
        return jsonify(response)


@app.route("/v1/chat/completions", methods=["POST"])
def chat_completions():
    """
    OpenAI-compatible chat completions endpoint.
    
    Translates OpenAI API requests to Copilot SDK calls.
    """
    data = request.json
    log_request("/v1/chat/completions", data)
    
    messages = data.get("messages", [])
    model = data.get("model", DEFAULT_MODEL)
    stream = data.get("stream", False)
    
    # Build the prompt from messages
    prompt_parts = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        
        if isinstance(content, list):
            # Handle multi-part content (text + images, etc.)
            text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
            content = "\n".join(text_parts)
        
        if role == "system":
            prompt_parts.append(f"[System Instructions]: {content}")
        elif role == "assistant":
            prompt_parts.append(f"[Previous Assistant Response]: {content}")
        elif role == "user":
            prompt_parts.append(f"[User]: {content}")
        elif role == "tool":
            tool_call_id = msg.get("tool_call_id", "")
            prompt_parts.append(f"[Tool Result ({tool_call_id})]: {content}")
    
    prompt = "\n\n".join(prompt_parts)
    
    if stream:
        return stream_response(prompt, model)
    else:
        return non_stream_response(prompt, model)


def non_stream_response(prompt: str, model: str):
    """Handle non-streaming response."""
    async def _send():
        from copilot import CopilotClient, PermissionHandler
        
        client = CopilotClient()
        await client.start()
        try:
            session = await client.create_session(
                on_permission_request=PermissionHandler.approve_all,
                model=model,
            )
            async with session:
                done = asyncio.Event()
                content_parts = []
                
                def on_event(event):
                    if event.type.value == "assistant.message":
                        content_parts.append(event.data.content or "")
                    elif event.type.value == "session.idle":
                        done.set()
                
                session.on(on_event)
                await session.send(prompt)
                await asyncio.wait_for(done.wait(), timeout=120)
                
                return "".join(content_parts)
        finally:
            await client.stop()
    
    try:
        content = run_async(_send())
        
        response = {
            "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": content,
                    },
                    "finish_reason": "stop"
                }
            ],
            "usage": {
                "prompt_tokens": len(prompt.split()),
                "completion_tokens": len(content.split()),
                "total_tokens": len(prompt.split()) + len(content.split())
            }
        }
        log_response("/v1/chat/completions", response, 200, (time.time() - g.start_time) * 1000)
        return jsonify(response)
    except Exception as e:
        log_error("/v1/chat/completions", str(e), 500)
        import traceback
        traceback.print_exc()
        return jsonify({
            "error": {
                "message": str(e),
                "type": "server_error",
                "code": "copilot_sdk_error"
            }
        }), 500


def stream_response(prompt: str, model: str):
    """Handle streaming response."""
    stream_start = time.time()
    request_id = getattr(g, 'request_id', 'NO_REQ_ID')
    
    def generate():
        response_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        queue = Queue()
        collected_content = []
        
        async def _stream():
            from copilot import CopilotClient, PermissionHandler
            from copilot.generated.session_events import SessionEventType
            
            client = CopilotClient()
            await client.start()
            try:
                session = await client.create_session(
                    on_permission_request=PermissionHandler.approve_all,
                    model=model,
                    streaming=True,
                )
                async with session:
                        done = asyncio.Event()
                        
                        def on_event(event):
                            if event.type == SessionEventType.ASSISTANT_MESSAGE_DELTA:
                                delta = event.data.delta_content or ""
                                if delta:
                                    queue.put(("delta", delta))
                            elif event.type == SessionEventType.SESSION_IDLE:
                                queue.put(("done", None))
                                done.set()
                        
                        session.on(on_event)
                        await session.send(prompt)
                        await asyncio.wait_for(done.wait(), timeout=120)
            except Exception as e:
                queue.put(("error", str(e)))
            finally:
                await client.stop()
        
        # Run async code in background thread
        def run_stream():
            run_async(_stream())
        
        thread = Thread(target=run_stream)
        thread.start()
        
        try:
            while True:
                try:
                    event_type, data = queue.get(timeout=1)
                except Empty:
                    if not thread.is_alive():
                        break
                    continue
                
                if event_type == "delta":
                    collected_content.append(data)
                    chunk = {
                        "id": response_id,
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": model,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": data},
                                "finish_reason": None
                            }
                        ]
                    }
                    yield f"data: {json.dumps(chunk)}\n\n"
                elif event_type == "done":
                    final_chunk = {
                        "id": response_id,
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]
                    }
                    yield f"data: {json.dumps(final_chunk)}\n\n"
                    yield "data: [DONE]\n\n"
                    # Log completed stream
                    full_content = "".join(collected_content)
                    duration_ms = (time.time() - stream_start) * 1000
                    logger.info(f"RESPONSE ← /v1/chat/completions [stream] | 200 | {duration_ms:.0f}ms | {request_id}")
                    logger.debug(f"STREAM CONTENT: {full_content[:500]}{'...' if len(full_content) > 500 else ''}")
                    break
                elif event_type == "error":
                    logger.error(f"STREAM ERROR: {data} | {request_id}")
                    error_chunk = {"error": {"message": data, "type": "server_error"}}
                    yield f"data: {json.dumps(error_chunk)}\n\n"
                    break
        finally:
            thread.join(timeout=5)
    
    return Response(generate(), mimetype="text/event-stream")


def main():
    """Start the bridge server."""
    log_file = Path(LOG_DIR) / "copilot_server.log"
    print(f"""
╔════════════════════════════════════════════════════════════════════════════╗
║                    GitHub Copilot SDK Bridge Server                        ║
╠════════════════════════════════════════════════════════════════════════════╣
║  Endpoint:  http://localhost:{PORT}/v1/chat/completions                     ║
║  Model:     {DEFAULT_MODEL:<62} ║
║  Log file:  {str(log_file):<62} ║
║                                                                            ║
║  Prerequisites:                                                            ║
║    1. Install Copilot CLI: copilot --version                               ║
║    2. Login: copilot auth login                                            ║
║                                                                            ║
║  This server exposes an OpenAI-compatible API backed by the Copilot SDK.   ║
║  Point your LangChain agent at http://localhost:{PORT}/v1                   ║
╚════════════════════════════════════════════════════════════════════════════╝
""")
    
    logger.info(f"Server starting on port {PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
