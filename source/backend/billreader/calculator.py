import ast
import operator
from statistics import mean
from typing import Any

_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_FUNCS = {
    "sum": sum,
    "mean": lambda xs: mean(xs),
    "avg": lambda xs: mean(xs),
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "len": len,
}


class CalculationError(ValueError):
    pass


def evaluate(expression: str, variables: dict[str, Any]) -> float | list[float]:
    if len(expression) > 300:
        raise CalculationError("Expression too long")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise CalculationError(f"Invalid expression: {e.msg}") from e
    result = _eval(tree.body, variables)
    if isinstance(result, list):
        return [round(float(x), 4) for x in result]
    return round(float(result), 4)


def _eval(node: ast.AST, variables: dict[str, Any]) -> Any:
    match node:
        case ast.Constant(value=v) if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v
        case ast.Name(id=name):
            if name not in variables:
                raise CalculationError(f"Unknown variable '{name}'")
            value = variables[name]
            if value is None:
                raise CalculationError(f"Variable '{name}' is not available on this bill")
            return value
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINOPS:
            lhs, rhs = _eval(left, variables), _eval(right, variables)
            if isinstance(op, ast.Pow) and abs(rhs) > 4:
                raise CalculationError("Exponent too large")
            try:
                return _BINOPS[type(op)](lhs, rhs)
            except ZeroDivisionError as e:
                raise CalculationError("Division by zero") from e
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_eval(operand, variables)
        case ast.List(elts=elts) | ast.Tuple(elts=elts):
            return [_eval(e, variables) for e in elts]
        case ast.Subscript(value=value, slice=sl):
            seq = _eval(value, variables)
            if not isinstance(seq, list):
                raise CalculationError("Only lists can be indexed")
            if isinstance(sl, ast.Slice):
                bounds = [None if b is None else int(_eval(b, variables)) for b in (sl.lower, sl.upper, sl.step)]
                return seq[slice(*bounds)]
            return seq[int(_eval(sl, variables))]
        case ast.Call(func=ast.Name(id=fname), args=args, keywords=[]) if fname in _FUNCS:
            values = [_eval(a, variables) for a in args]
            try:
                return _FUNCS[fname](*values)
            except (TypeError, ValueError) as e:
                raise CalculationError(f"Bad arguments for {fname}") from e
    raise CalculationError(f"Unsupported syntax: {type(node).__name__}")
