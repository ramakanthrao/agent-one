"""
Configuration
=============
All settings are driven by environment variables (see .env.example).
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()


class Config:
    """Central configuration loaded from environment variables."""

    # ── AI Model ──────────────────────────────────────────────────────────────
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "openai").lower()
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

    # Google Gemini (AI Studio)
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    GOOGLE_MODEL: str = os.getenv("GOOGLE_MODEL", "gemini-2.5-pro")

    # LM Studio (local OpenAI-compatible server)
    LMSTUDIO_BASE_URL: str = os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1")
    LMSTUDIO_MODEL: str = os.getenv("LMSTUDIO_MODEL", "local-model")

    # GitHub Copilot SDK (via bridge server)
    # Run: python copilot_runtime/server.py
    COPILOT_BASE_URL: str = os.getenv("COPILOT_BASE_URL", "http://localhost:4000/v1")
    COPILOT_MODEL: str = os.getenv("COPILOT_MODEL", "gpt-4o")

    # ── MCP Server ────────────────────────────────────────────────────────────
    # Default: Official Chrome DevTools MCP (chrome-devtools-mcp@latest)
    MCP_COMMAND: str = os.getenv("MCP_COMMAND", "npx")
    _MCP_ARGS_RAW: str = os.getenv("MCP_ARGS", "chrome-devtools-mcp@latest")
    MCP_SERVER_NAME: str = os.getenv("MCP_SERVER_NAME", "chrome-devtools")
    _MCP_ENV_RAW: str = os.getenv("MCP_ENV", "{}")

    # ── Execution ─────────────────────────────────────────────────────────────
    STEP_DELAY_MS: int = int(os.getenv("STEP_DELAY_MS", "500"))

    # ── Output ────────────────────────────────────────────────────────────────
    OUTPUT_DIR: str = os.getenv("OUTPUT_DIR", "output")

    # ── Logging ───────────────────────────────────────────────────────────────
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # ── Langfuse Observability ────────────────────────────────────────────────
    LANGFUSE_ENABLED: bool = os.getenv("LANGFUSE_ENABLED", "false").lower() == "true"
    LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    LANGFUSE_HOST: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    # ── Helpers ───────────────────────────────────────────────────────────────

    @classmethod
    def mcp_args(cls) -> List[str]:
        """Return MCP server args as a list (split on whitespace)."""
        return cls._MCP_ARGS_RAW.split()

    @classmethod
    def mcp_env(cls) -> Optional[Dict[str, str]]:
        """Return extra env vars for the MCP server process, or None."""
        try:
            env = json.loads(cls._MCP_ENV_RAW)
            return env if env else None
        except json.JSONDecodeError:
            return None

    @classmethod
    def get_llm(cls):
        """Instantiate and return the configured LangChain ChatModel."""
        if cls.AI_PROVIDER == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=cls.ANTHROPIC_MODEL,
                api_key=cls.ANTHROPIC_API_KEY,
                temperature=0,
            )
        elif cls.AI_PROVIDER == "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=cls.GOOGLE_MODEL,
                google_api_key=cls.GOOGLE_API_KEY,
                temperature=0,
            )
        elif cls.AI_PROVIDER == "lmstudio":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=cls.LMSTUDIO_MODEL,
                base_url=cls.LMSTUDIO_BASE_URL,
                api_key="lm-studio",  # LM Studio doesn't require a real key
                temperature=0,
            )
        elif cls.AI_PROVIDER == "copilot":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=cls.COPILOT_MODEL,
                base_url=cls.COPILOT_BASE_URL,
                api_key="copilot-sdk",  # Auth handled by Copilot SDK bridge
                temperature=0,
            )
        else:
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=cls.OPENAI_MODEL,
                api_key=cls.OPENAI_API_KEY,
                temperature=0,
            )

    @classmethod
    def validate(cls) -> None:
        """Raise ValueError if required configuration is missing."""
        if cls.AI_PROVIDER == "anthropic" and not cls.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY required when AI_PROVIDER=anthropic")
        if cls.AI_PROVIDER == "google" and not cls.GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY required when AI_PROVIDER=google")
        if cls.AI_PROVIDER == "openai" and not cls.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY required when AI_PROVIDER=openai")
        # lmstudio and copilot don't require validation — they're local/self-managed

    @classmethod
    def get_langfuse_handler(cls, session_id: Optional[str] = None):
        """
        Return a Langfuse callback handler for LangChain/LangGraph tracing.
        Returns None if Langfuse is disabled or not configured.
        
        Langfuse 4.x reads credentials from environment variables:
        - LANGFUSE_SECRET_KEY
        - LANGFUSE_PUBLIC_KEY  
        - LANGFUSE_HOST
        """
        if not cls.LANGFUSE_ENABLED:
            return None
        if not cls.LANGFUSE_SECRET_KEY or not cls.LANGFUSE_PUBLIC_KEY:
            return None

        from langfuse.langchain import CallbackHandler

        # Langfuse 4.x reads from env vars automatically, no constructor args
        return CallbackHandler()
