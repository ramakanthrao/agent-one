"""
Code beautification utilities using jsbeautifier.
"""

import jsbeautifier
from typing import Optional


def beautify_code_at_line(script_source: str, line: int, context_lines: int = 10) -> str:
    """
    Beautify only the code around a specific line.
    
    Args:
        script_source: Minified source from Chrome
        line: Line number where breakpoint hit
        context_lines: How many lines before/after to beautify
    
    Returns:
        Beautified code snippet (not entire file)
    """
    try:
        # 1. Extract rough range (minified lines are very long)
        lines = script_source.split('\n')
        start = max(0, line - 1)  # Minified often has 1 line
        end = min(len(lines), line + 1)
        snippet = '\n'.join(lines[start:end])
        
        # 2. Beautify just this snippet
        opts = jsbeautifier.default_options()
        opts.indent_size = 2
        opts.max_preserve_newlines = 2
        beautified = jsbeautifier.beautify(snippet, opts)
        
        # 3. Return context around target line
        beautified_lines = beautified.split('\n')
        target_index = len(beautified_lines) // 2  # Rough middle
        context_start = max(0, target_index - context_lines)
        context_end = min(len(beautified_lines), target_index + context_lines)
        
        return '\n'.join(beautified_lines[context_start:context_end])
    
    except Exception as e:
        print(f"[Beautifier] Error: {e}")
        # Fallback: return original snippet
        lines = script_source.split('\n')
        start = max(0, line - context_lines)
        end = min(len(lines), line + context_lines)
        return '\n'.join(lines[start:end])


def beautify_full_source(source: str) -> str:
    """
    Beautify entire source code.
    
    Warning: This can be slow for large files (6.6MB bundles).
    Use beautify_code_at_line() for on-demand beautification instead.
    
    Args:
        source: Minified JavaScript source
    
    Returns:
        Beautified source code
    """
    try:
        opts = jsbeautifier.default_options()
        opts.indent_size = 2
        opts.max_preserve_newlines = 2
        return jsbeautifier.beautify(source, opts)
    except Exception as e:
        print(f"[Beautifier] Error beautifying full source: {e}")
        return source
