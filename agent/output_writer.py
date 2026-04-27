"""
Output Writer
=============
Saves the agent's conversation history and extracted artifacts (screenshots,
tool results) to a timestamped directory.

This module does NOT know anything about specific tools or browsers. It simply
walks the LangGraph message list, serialises everything, and extracts any
base64-encoded image data it finds.
"""
from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


async def save_run(
    bug_report: Dict[str, Any],
    agent_result: Dict[str, Any],
    output_dir: str,
) -> Dict[str, Any]:
    """
    Persist everything the agent produced.

    Returns:
        dict with keys: output_directory, files
    """
    bug_id = bug_report.get("id", "BUG-UNKNOWN")
    timestamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path(output_dir) / f"{bug_id}_{timestamp}"
    run_dir.mkdir(parents=True, exist_ok=True)

    messages = agent_result.get("messages", [])
    written: List[str] = []

    # 1. Full conversation log
    conversation = _serialise_messages(messages)
    written.append(_write_json(run_dir / "conversation.json", conversation))

    # 2. Bug report
    written.append(_write_json(run_dir / "bug_report.json", bug_report))

    # 3. Tool call summary
    tool_summary = _extract_tool_summary(messages)
    written.append(_write_json(run_dir / "tool_calls.json", tool_summary))

    # 3b. ReAct trace (reasoning prompt, action call, narration, tool return)
    react_trace = agent_result.get("react_trace", [])
    written.append(_write_json(run_dir / "react_trace.json", react_trace))

    # 4. Screenshots (base64 images embedded in tool results)
    screenshots = _extract_screenshots(messages)
    for i, img_b64 in enumerate(screenshots):
        path = run_dir / f"screenshot_{i + 1}.png"
        try:
            path.write_bytes(base64.b64decode(img_b64))
            written.append(str(path))
            logger.info("Saved screenshot: %s", path.name)
        except Exception as exc:
            logger.warning("Failed to save screenshot %d: %s", i + 1, exc)

    # 5. Final agent response
    final_text = _get_final_text(messages)
    written.append(_write_text(run_dir / "agent_response.md", final_text))

    # 6. Human-readable summary
    summary = _build_summary(bug_report, tool_summary, screenshots, final_text, timestamp, run_dir, react_trace)
    written.append(_write_text(run_dir / "summary.md", summary))

    logger.info("Run saved to %s (%d files)", run_dir, len(written))
    return {"output_directory": str(run_dir), "files": written}


# ═══════════════════════════════════════════════════════════════════════════════
# Serialisation helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _serialise_messages(messages: list) -> List[Dict[str, Any]]:
    """Convert LangGraph messages to JSON-serialisable dicts."""
    result = []
    for msg in messages:
        cls_name = msg.__class__.__name__
        entry: Dict[str, Any] = {"type": cls_name}

        content = getattr(msg, "content", "")
        if isinstance(content, list):
            # Filter out raw image data from JSON — saved separately as PNG files
            cleaned = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "image_url":
                    cleaned.append({"type": "image_url", "note": "saved as screenshot_N.png"})
                else:
                    cleaned.append(block)
            entry["content"] = cleaned
        else:
            entry["content"] = str(content)

        # Tool calls (AIMessage)
        tool_calls = getattr(msg, "tool_calls", [])
        if tool_calls:
            entry["tool_calls"] = [
                {"id": tc.get("id", ""), "name": tc.get("name", ""), "args": tc.get("args", {})}
                for tc in tool_calls
            ]

        # Tool result metadata (ToolMessage)
        if cls_name == "ToolMessage":
            entry["tool_call_id"] = getattr(msg, "tool_call_id", "")
            entry["name"] = getattr(msg, "name", "")

        result.append(entry)
    return result


def _extract_tool_summary(messages: list) -> List[Dict[str, Any]]:
    """Return a flat list of every tool call + its result."""
    calls: Dict[str, Dict[str, Any]] = {}

    for msg in messages:
        for tc in getattr(msg, "tool_calls", []):
            calls[tc.get("id", "")] = {"tool": tc.get("name", ""), "args": tc.get("args", {}), "result": None}

    for msg in messages:
        if msg.__class__.__name__ == "ToolMessage":
            tid = getattr(msg, "tool_call_id", "")
            if tid in calls:
                content = getattr(msg, "content", "")
                if isinstance(content, str) and len(content) > 2000:
                    content = content[:2000] + "… [truncated]"
                calls[tid]["result"] = content

    return list(calls.values())


def _extract_screenshots(messages: list) -> List[str]:
    """Extract base64-encoded image strings from message content."""
    images: List[str] = []
    for msg in messages:
        content = getattr(msg, "content", "")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    # Standard OpenAI image_url format
                    url = block.get("image_url", {}).get("url", "")
                    if url.startswith("data:image"):
                        b64 = url.split(",", 1)[-1]
                        images.append(b64)
                    # Alternative inline base64 format
                    elif block.get("type") == "image" and block.get("data"):
                        images.append(block["data"])
        elif isinstance(content, str):
            # Sometimes screenshots are returned as raw base64 in a ToolMessage
            if _looks_like_base64_png(content):
                images.append(content)
    return images


def _looks_like_base64_png(s: str) -> bool:
    """Heuristic check for base64-encoded PNG data."""
    if len(s) < 100 or len(s) > 10_000_000:
        return False
    # PNG starts with iVBORw0K when base64-encoded
    return s.startswith("iVBORw0K")


def _get_final_text(messages: list) -> str:
    """Extract the final assistant text response."""
    for msg in reversed(messages):
        if msg.__class__.__name__ == "AIMessage":
            content = getattr(msg, "content", "")
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                text_parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
                if text_parts:
                    return "\n".join(text_parts)
    return ""


def _build_summary(
    bug_report: Dict[str, Any],
    tool_summary: List[Dict[str, Any]],
    screenshots: List[str],
    final_text: str,
    timestamp: str,
    run_dir: Path,
    react_trace: List[Dict[str, Any]],
) -> str:
    """Build a human-readable markdown summary."""
    lines = [
        f"# Bug Reproduction Summary",
        f"",
        f"**Bug ID:** {bug_report.get('id', 'N/A')}  ",
        f"**Title:** {bug_report.get('title', 'N/A')}  ",
        f"**Run time:** {timestamp}  ",
        f"**Output directory:** `{run_dir}`",
        f"",
        f"## Tool Calls ({len(tool_summary)})",
        f"",
    ]
    for i, tc in enumerate(tool_summary, 1):
        lines.append(f"{i}. **{tc.get('tool', '?')}**")
    lines.append("")
    lines.append(f"## Screenshots Captured: {len(screenshots)}")
    lines.append("")
    lines.append(f"## ReAct Trace Steps: {len(react_trace)}")
    lines.append("")
    if react_trace:
        last = react_trace[-1]
        lines.append("Latest action call:")
        lines.append("")
        lines.append(str(last.get("action_call", "")))
        lines.append("")
        lines.append("Latest tool returned string:")
        lines.append("")
        lines.append(str(last.get("tool_return_text", "")))
        lines.append("")
    lines.append("## Agent Response")
    lines.append("")
    lines.append(final_text or "_No final response captured._")
    return "\n".join(lines)


def _write_json(path: Path, data: Any) -> str:
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return str(path)


def _write_text(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)
