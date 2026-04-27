"""
Bug Executor Sidecar Agent — Entry Point
=========================================

Usage:
    python main.py <bug_report.json>
    python main.py schemas/bug_report_example.json

Flow:
    1. Load bug report JSON
    2. Connect to the configured MCP server (any browser automation server)
    3. Run the ReAct agent: LLM sees bug report + live MCP tools,
       decides all tool calls autonomously, captures diagnostics
    4. Save full conversation and artifacts to output/
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel

from agent.bug_executor import execute_bug_report
from agent.output_writer import save_run
from config import Config
from tools.browser_mcp_client import BrowserMCPClient

console = Console()


def _configure_logging() -> None:
    """Set up logging to console (rich) and file."""
    level = getattr(logging, Config.LOG_LEVEL.upper(), logging.INFO)
    
    # Ensure output directory exists for log file
    log_dir = Path(Config.OUTPUT_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "agent.log"
    
    # File handler with detailed format
    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    
    # Console handler (rich)
    console_handler = RichHandler(console=console, rich_tracebacks=True, show_path=False)
    console_handler.setLevel(level)
    
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[console_handler, file_handler],
    )
    
    # Quiet noisy libraries
    for lib in ("httpx", "httpcore", "openai", "anthropic", "mcp", "langchain"):
        logging.getLogger(lib).setLevel(logging.WARNING)
    # Suppress Google Gemini schema warnings (MCP tools use fields Gemini doesn't support)
    logging.getLogger("langchain_google_genai._function_utils").setLevel(logging.ERROR)
    logging.getLogger("google_genai._api_client").setLevel(logging.ERROR)


async def run(bug_report_path: str) -> dict:
    """Main async entry point."""
    Config.validate()

    report_file = Path(bug_report_path)
    if not report_file.exists():
        console.print(f"[red]File not found:[/red] {report_file}")
        sys.exit(1)

    bug_report: dict = json.loads(report_file.read_text(encoding="utf-8"))

    console.print(
        Panel(
            f"[bold]Bug ID:[/bold]  {bug_report.get('id', 'N/A')}\n"
            f"[bold]Title:[/bold]   {bug_report.get('title', 'N/A')}\n"
            f"[bold]Steps:[/bold]   {len(bug_report.get('steps_to_reproduce', []))}",
            title="[cyan]Bug Executor Sidecar Agent[/cyan]",
            border_style="cyan",
        )
    )

    mcp_args = Config.mcp_args()
    console.print(f"\n[yellow]Connecting to MCP server:[/yellow] {Config.MCP_COMMAND} {' '.join(mcp_args)}")

    async with BrowserMCPClient(
        command=Config.MCP_COMMAND,
        args=mcp_args,
        env=Config.mcp_env(),
        server_name=Config.MCP_SERVER_NAME,
    ) as browser:
        console.print(f"[green]Connected.[/green] {len(browser.tools)} tools available: {[t.name for t in browser.tools]}\n")

        llm = Config.get_llm()

        # Set up Langfuse tracing if enabled
        callbacks = []
        langfuse_handler = Config.get_langfuse_handler(session_id=bug_report.get("id"))
        if langfuse_handler:
            callbacks.append(langfuse_handler)
            console.print("[dim]Langfuse tracing enabled[/dim]")

        console.print("[cyan]Running agent…[/cyan]")
        agent_result = await execute_bug_report(
            bug_report, browser.tools, llm, callbacks=callbacks or None
        )

    # Save results
    saved = await save_run(bug_report, agent_result, Config.OUTPUT_DIR)
    _print_results(saved)
    return saved


def _print_results(saved: dict) -> None:
    """Print summary of saved artifacts."""
    console.print(f"\n[bold green]Done.[/bold green] Output: {saved['output_directory']}")
    files = saved.get("files", [])
    if files:
        console.print("[dim]Files:[/dim]")
        for f in files:
            console.print(f"  • {Path(f).name}")


def main() -> None:
    """CLI entry point."""
    _configure_logging()

    if len(sys.argv) < 2:
        console.print("[yellow]Usage:[/yellow] python main.py <bug_report.json>")
        console.print("[dim]Example:[/dim] python main.py schemas/bug_report_example.json")
        sys.exit(1)

    try:
        asyncio.run(run(sys.argv[1]))
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(130)
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        logging.exception("Fatal error")
        sys.exit(1)


if __name__ == "__main__":
    main()
