from dataclasses import dataclass, field
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class ASTNode:
    """Nodo base inmutable para el Árbol de Sintaxis Abstracta (AST) de Mini-R."""
    line: int = field(default=0, kw_only=True)
    column: int = field(default=0, kw_only=True)


@dataclass(frozen=True)
class IdRef(ASTNode):
    """Referencia a un identificador con su ubicación en el código fuente."""
    name: str


# --- Expresiones ---

@dataclass(frozen=True)
class Expr(ASTNode):
    """Clase base para expresiones del lenguaje."""


@dataclass(frozen=True)
class LiteralExpr(Expr):
    value: Any
    raw: str = ""


@dataclass(frozen=True)
class IdentifierExpr(Expr):
    name: str


@dataclass(frozen=True)
class UnaryOpExpr(Expr):
    op: str
    operand: Expr


@dataclass(frozen=True)
class BinOpExpr(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass(frozen=True)
class FuncCallExpr(Expr):
    name: str
    args: Tuple[Expr, ...]


# --- Operaciones de transformación ---

@dataclass(frozen=True)
class TransformOp(ASTNode):
    """Clase base para operaciones dentro de un bloque ':'."""


@dataclass(frozen=True)
class DropnaOp(TransformOp):
    pass


@dataclass(frozen=True)
class FilterOp(TransformOp):
    condition: Expr


@dataclass(frozen=True)
class AddOp(TransformOp):
    col_name: IdRef
    expr: Expr


@dataclass(frozen=True)
class SelectOp(TransformOp):
    columns: Tuple[IdRef, ...]


@dataclass(frozen=True)
class GroupbyOp(TransformOp):
    columns: Tuple[IdRef, ...]


@dataclass(frozen=True)
class SummarizeItem(ASTNode):
    target_col: IdRef
    func_name: str
    source_col: IdRef


@dataclass(frozen=True)
class SummarizeOp(TransformOp):
    items: Tuple[SummarizeItem, ...]


@dataclass(frozen=True)
class SortOp(TransformOp):
    col_name: IdRef
    order: str = "asc"


# --- Visualización ---

@dataclass(frozen=True)
class PlotProperty(ASTNode):
    key: IdRef
    value: Any
    raw_text: str
    is_literal: bool
    value_line: int = 0
    value_column: int = 0


# --- Sentencias y Programa ---

@dataclass(frozen=True)
class Statement(ASTNode):
    """Clase base para sentencias de nivel superior."""


@dataclass(frozen=True)
class LoadStmt(Statement):
    target: IdRef
    file_path: str


@dataclass(frozen=True)
class AssignStmt(Statement):
    target: IdRef
    expr: Expr


@dataclass(frozen=True)
class TransformStmt(Statement):
    target: IdRef
    source: IdRef
    ops: Tuple[TransformOp, ...]


@dataclass(frozen=True)
class PlotStmt(Statement):
    plot_type: IdRef
    dataset: IdRef
    properties: Tuple[PlotProperty, ...]


@dataclass(frozen=True)
class Program(ASTNode):
    statements: Tuple[Statement, ...]
