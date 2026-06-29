"""Sandboxed Python REPL tool.

Restrictions:
- Only math and json modules are importable.
- No file system access (open, __builtins__ patched).
- No subprocess, os, sys, etc.
- stdout is captured and returned.
"""
import ast
import io
import math
import json
import contextlib
from typing import Any

from .base import BaseTool, ToolResult

_ALLOWED_IMPORTS = {"math", "json"}

_FORBIDDEN_BUILTINS = {
    "open", "exec", "eval", "compile",
    "breakpoint", "input", "memoryview", "vars", "dir",
    "globals", "locals", "delattr", "setattr",
    "object", "type", "super", "classmethod", "staticmethod",
    "property",
}

_SAFE_BUILTINS = {
    k: v for k, v in __builtins__.items()
    if k not in _FORBIDDEN_BUILTINS
} if isinstance(__builtins__, dict) else {
    k: getattr(__builtins__, k)
    for k in dir(__builtins__)
    if k not in _FORBIDDEN_BUILTINS and not k.startswith("_")
}

# Always allow print (captured), abs, round, etc.
_SAFE_BUILTINS["print"] = print


def _restricted_import(name: str, *args, **kwargs):
    """Replacement for __import__ that only allows permitted modules."""
    base = name.split(".")[0]
    if base not in _ALLOWED_IMPORTS:
        raise ImportError(f"Import of '{name}' is not allowed in the sandbox")
    return __import__(name, *args, **kwargs)


_SAFE_BUILTINS["__import__"] = _restricted_import


def _check_ast(code: str) -> None:
    """Raise if the AST contains forbidden constructs."""
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                base = alias.name.split(".")[0]
                if base not in _ALLOWED_IMPORTS:
                    raise ValueError(f"Import of '{alias.name}' is not allowed")
        elif isinstance(node, ast.ImportFrom):
            base = (node.module or "").split(".")[0]
            if base not in _ALLOWED_IMPORTS:
                raise ValueError(f"Import from '{node.module}' is not allowed")
        elif isinstance(node, ast.Call):
            # Block __import__ calls
            if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                raise ValueError("__import__ is not allowed")


class PythonReplTool(BaseTool):
    name = "python_repl"
    description = (
        "Executes a snippet of Python code in a restricted sandbox. "
        "Only math and json modules may be imported. "
        "No file system or network access. "
        "stdout is captured and returned as the result. "
        "Input: a Python code string."
    )

    def run(self, input: str) -> ToolResult:
        code = input.strip()
        try:
            _check_ast(code)
        except SyntaxError as exc:
            return ToolResult(output="", error=f"Syntax error: {exc}")
        except ValueError as exc:
            return ToolResult(output="", error=str(exc))

        stdout_buf = io.StringIO()
        sandbox_globals: dict[str, Any] = {
            "__builtins__": _SAFE_BUILTINS,
            "math": math,
            "json": json,
        }
        try:
            with contextlib.redirect_stdout(stdout_buf):
                exec(compile(code, "<sandbox>", "exec"), sandbox_globals)
            output = stdout_buf.getvalue()
            if not output:
                # Try to return the last expression value if no print
                lines = code.splitlines()
                for line in reversed(lines):
                    line = line.strip()
                    if line and not line.startswith("#"):
                        try:
                            val = eval(
                                compile(line, "<sandbox>", "eval"),
                                sandbox_globals,
                            )
                            output = repr(val)
                        except Exception:
                            pass
                        break
            return ToolResult(output=output.strip() if output else "(no output)")
        except Exception as exc:
            return ToolResult(output="", error=f"Runtime error: {exc}")
