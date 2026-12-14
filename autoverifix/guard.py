"""Narrow model language for unattended small-circuit trials, not general sandboxing."""
import ast
import re


def check_model(source):
    if len(source) > 16000:
        raise ValueError("Use a compact Model class")
    tree = ast.parse(source)
    defs = [n for n in tree.body if not isinstance(n, ast.Expr)]
    if len(defs) != 1 or not isinstance(defs[0], ast.ClassDef) or defs[0].name != "Model":
        raise ValueError("Use a single class named Model")
    cls = defs[0]
    if cls.bases or cls.keywords or cls.decorator_list or getattr(cls, "type_params", []):
        raise ValueError("Use a plain class Model")
    allowed = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.arguments, ast.arg,
               ast.Assign, ast.AugAssign, ast.AnnAssign, ast.If, ast.IfExp, ast.Return,
               ast.Expr, ast.Pass, ast.Name, ast.Load, ast.Store, ast.Attribute,
               ast.Constant, ast.Dict, ast.Tuple, ast.List, ast.Compare, ast.cmpop,
               ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.boolop, ast.unaryop, ast.Call,
               ast.Add, ast.Sub, ast.BitAnd, ast.BitXor, ast.BitOr, ast.RShift, ast.LShift,
               ast.Mod, ast.FloorDiv, ast.Subscript, ast.Slice)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"Unsupported {type(node).__name__}. Use integer arithmetic and if/else only.")
        if isinstance(node, ast.FunctionDef):
            if (node not in cls.body or node.name not in ("__init__", "step")
                    or node.decorator_list or getattr(node, "type_params", [])):
                raise ValueError("Use only __init__ and step methods")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise ValueError("Reserved name")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or
                not isinstance(node.value, ast.Name) or node.value.id != "self"):
            raise ValueError("Only plain self state attributes allowed")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or
                node.func.id not in {"int","bool","min","max","abs"}):
            raise ValueError("Only int, bool, min, max and abs calls allowed")
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.LShift,ast.RShift)):
            if not isinstance(node.right,ast.Constant) or type(node.right.value) is not int or not 0<=node.right.value<=256:
                raise ValueError("Use constant shift counts up to 256")
        if isinstance(node,ast.AugAssign) and isinstance(node.op,(ast.LShift,ast.RShift)):
            raise ValueError("Use explicit assignment for shifts")


def check_rtl(source):
    if len(source)>24000 or re.search(r"[$\x60\\]", source):
        raise ValueError("Use only synthesizable RTL without system tasks, macros or initial blocks.")
    # Preserve quoted strings so comment markers inside them cannot hide code.
    code = re.sub(r'"[^"\r\n]*"|//[^\r\n]*|/\*.*?\*/',
                  lambda m: m[0] if m[0].startswith('"') else " ", source, flags=re.S)
    if re.search(r"\b(?:initial|forever|while|import|export|bind|final)\b", code):
        raise ValueError("Use only synthesizable RTL without system tasks, macros or initial blocks.")
