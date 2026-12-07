"""Facts about a call in a Python syntax tree. Standard library only."""
import ast


def called_name(call):
    """The name a call goes through: `f(x)` and `obj.f(x)` both give `f`; None for any other callee."""
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None
