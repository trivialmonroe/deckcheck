"""Arithmetic formulas for break-even and sensitivity.

Specs are local and trusted, but the evaluator still refuses attribute access,
subscripts, and arbitrary calls so a deck file cannot shell out.
"""

from __future__ import annotations

import ast

_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Pow: lambda a, b: a**b,
}
_FUNCS = {"min": min, "max": max, "abs": abs}


class FormulaError(ValueError):
    """The formula is not safe arithmetic over the declared inputs."""


def eval_formula(formula: str, values: dict[str, float]) -> float:
    """Evaluate ``formula`` using only ``values`` and min/max/abs."""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"could not parse formula: {exc.msg}") from exc
    return float(_eval(tree.body, values))


def _eval(node: ast.AST, values: dict[str, float]) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise FormulaError("only numeric constants are allowed")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in values:
            raise FormulaError(f"unknown name '{node.id}'")
        return float(values[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand, values)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
        left = _eval(node.left, values)
        right = _eval(node.right, values)
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise FormulaError("division by zero")
            return left / right
        return float(_BINOPS[type(node.op)](left, right))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func = _FUNCS.get(node.func.id)
        if func is None:
            raise FormulaError(f"function '{node.func.id}' is not allowed")
        if node.keywords:
            raise FormulaError("keyword arguments are not allowed")
        return float(func(*[_eval(arg, values) for arg in node.args]))
    raise FormulaError(f"unsupported syntax: {type(node).__name__}")
