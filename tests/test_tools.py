"""Tests for all tool implementations."""
import pytest

from audited_agent.tools.calculator import CalculatorTool
from audited_agent.tools.python_repl import PythonReplTool


class TestCalculatorTool:
    def setup_method(self):
        self.tool = CalculatorTool()

    def test_basic_arithmetic(self):
        assert self.tool.run("2 + 2").output == "4"
        assert self.tool.run("10 - 3").output == "7"
        assert self.tool.run("6 * 7").output == "42"
        assert self.tool.run("10 / 4").output == "2.5"

    def test_power(self):
        result = self.tool.run("2 ** 32")
        assert result.output == "4294967296"
        assert result.success

    def test_floor_division(self):
        assert self.tool.run("17 // 5").output == "3"

    def test_modulo(self):
        assert self.tool.run("17 % 5").output == "2"

    def test_math_functions(self):
        result = self.tool.run("sqrt(16)")
        assert result.output == "4.0"
        assert result.success

    def test_constants(self):
        result = self.tool.run("pi")
        assert result.success
        assert "3.14" in result.output

    def test_nested_expression(self):
        result = self.tool.run("round(sqrt(2), 4)")
        assert result.success
        assert "1.4142" in result.output

    def test_division_by_zero(self):
        result = self.tool.run("1 / 0")
        assert not result.success
        assert "zero" in result.error.lower()

    def test_forbidden_import(self):
        result = self.tool.run("__import__('os')")
        assert not result.success

    def test_string_literal_rejected(self):
        result = self.tool.run("'hello'")
        assert not result.success


class TestPythonReplTool:
    def setup_method(self):
        self.tool = PythonReplTool()

    def test_simple_print(self):
        result = self.tool.run("print('hello world')")
        assert result.success
        assert "hello world" in result.output

    def test_math_import(self):
        result = self.tool.run("import math\nprint(math.sqrt(25))")
        assert result.success
        assert "5.0" in result.output

    def test_json_import(self):
        result = self.tool.run("import json\nprint(json.dumps({'a': 1}))")
        assert result.success
        assert '"a"' in result.output

    def test_forbidden_import_os(self):
        result = self.tool.run("import os")
        assert not result.success
        assert "not allowed" in result.error.lower()

    def test_forbidden_import_sys(self):
        result = self.tool.run("import sys")
        assert not result.success

    def test_forbidden_open(self):
        # open should be blocked
        result = self.tool.run("open('/etc/passwd')")
        assert not result.success

    def test_forbidden_subprocess(self):
        result = self.tool.run("import subprocess")
        assert not result.success

    def test_arithmetic(self):
        result = self.tool.run("x = 2**10\nprint(x)")
        assert result.success
        assert "1024" in result.output

    def test_loop(self):
        result = self.tool.run("total = sum(range(10))\nprint(total)")
        assert result.success
        assert "45" in result.output

    def test_syntax_error(self):
        result = self.tool.run("def f(\n")
        assert not result.success

    def test_runtime_error(self):
        result = self.tool.run("x = 1 / 0")
        assert not result.success
        assert "error" in result.error.lower()
