import os
import csv
from typing import Any, List, Optional, Set
from antlr4 import ParserRuleContext

from src.ast_builder import ASTBuilder
from src.ast_nodes import (
    ASTNode,
    AddOp,
    AssignStmt,
    BinOpExpr,
    DropnaOp,
    Expr,
    FilterOp,
    FuncCallExpr,
    GroupbyOp,
    IdentifierExpr,
    LiteralExpr,
    LoadStmt,
    PlotStmt,
    Program,
    SelectOp,
    SortOp,
    SummarizeOp,
    TransformStmt,
    UnaryOpExpr,
)
from src.symbol_table import SymbolTable


class SemanVisitor:
    """Analizador semántico basado en el AST propio de Mini-R y la Tabla de Símbolos."""

    VALID_PLOTS = {"bar", "scatter", "line", "hist", "pie", "boxplot"}

    def __init__(self, base_path: str = "."):
        self.base_path = base_path
        self.table = SymbolTable()
        self.errors: List[dict] = []

        self.current_dataset_name: Optional[str] = None
        self.current_columns: Optional[Set[str]] = None
        self.current_group_cols: Set[str] = set()

    @property
    def symbol_table(self):
        return self.table.symbols

    def visit(self, node: Any):
        """Acepta un ASTNode o un ParseTree de ANTLR4 (construyendo el AST automáticamente)."""
        if isinstance(node, ParserRuleContext):
            node = ASTBuilder().build(node)
        method_name = f"visit_{type(node).__name__}"
        visitor = getattr(self, method_name, None)
        if visitor is None:
            return None
        return visitor(node)

    # --- Métodos auxiliares ---

    def add_error(self, node: Any, message: str, line: Optional[int] = None, col: Optional[int] = None):
        if line is None or col is None:
            if isinstance(node, ASTNode):
                line = node.line
                col = node.column
            elif hasattr(node, "symbol") and node.symbol:
                line = node.symbol.line
                col = node.symbol.column
            elif hasattr(node, "start") and node.start:
                line = node.start.line
                col = node.start.column
            else:
                line = 0
                col = 0

        self.errors.append({
            "line": line,
            "column": col,
            "message": message,
        })

    def check_column(self, node: ASTNode, col_name: str) -> bool:
        """Verifica si una columna existe en el dataset activo del pipeline."""
        if self.current_columns is not None and col_name not in self.current_columns:
            self.add_error(
                node,
                f"La columna '{col_name}' no existe en el dataset '{self.current_dataset_name}'.",
            )
            return False
        return True

    def extract_identifiers(self, expr: Optional[Expr]) -> List[IdentifierExpr]:
        """Recolecta recursivamente los identificadores dentro de una expresión del AST."""
        if expr is None:
            return []
        if isinstance(expr, IdentifierExpr):
            return [expr]
        if isinstance(expr, UnaryOpExpr):
            return self.extract_identifiers(expr.operand)
        if isinstance(expr, BinOpExpr):
            return self.extract_identifiers(expr.left) + self.extract_identifiers(expr.right)
        if isinstance(expr, FuncCallExpr):
            result: List[IdentifierExpr] = []
            for arg in expr.args:
                result.extend(self.extract_identifiers(arg))
            return result
        return []

    def check_division_by_zero(self, expr: Optional[Expr]):
        """Error 7: Verifica división estática por cero en expresiones."""
        if expr is None:
            return
        if isinstance(expr, BinOpExpr):
            if expr.op in ("/", "%") and isinstance(expr.right, LiteralExpr):
                val = expr.right.value
                if isinstance(val, (int, float)) and not isinstance(val, bool) and val == 0:
                    self.add_error(expr, "Division estatica por cero detectada.")
            self.check_division_by_zero(expr.left)
            self.check_division_by_zero(expr.right)
        elif isinstance(expr, UnaryOpExpr):
            self.check_division_by_zero(expr.operand)
        elif isinstance(expr, FuncCallExpr):
            for arg in expr.args:
                self.check_division_by_zero(arg)

    def validate_expression(self, expr: Optional[Expr], in_dataset: bool = False):
        if expr is None:
            return

        self.check_division_by_zero(expr)

        for id_node in self.extract_identifiers(expr):
            name = id_node.name
            if in_dataset:
                is_col = (self.current_columns is None) or (name in self.current_columns)
                is_scalar = self.table.exists(name) and self.table.lookup(name).is_scalar()
                if not is_col and not is_scalar:
                    self.add_error(
                        id_node,
                        f"La columna o variable '{name}' no existe en el dataset '{self.current_dataset_name}'.",
                    )
            else:
                try:
                    self.table.lookup(name)
                except ValueError:
                    self.add_error(
                        id_node,
                        f"La variable '{name}' no ha sido declarada previamente.",
                    )

    # --- Visitadores de nodos AST ---

    def visit_Program(self, node: Program):
        for stmt in node.statements:
            self.visit(stmt)
        return self.errors

    def visit_LoadStmt(self, node: LoadStmt):
        var_name = node.target.name

        if self.table.exists(var_name):
            prev_symbol = self.table.lookup(var_name)
            if prev_symbol.is_scalar():
                self.add_error(
                    node.target,
                    f"No se puede redefinir la variable escalar '{var_name}' como un dataset.",
                )

        file_path = node.file_path
        full_path = os.path.join(self.base_path, file_path) if not os.path.isabs(file_path) else file_path

        columns: Optional[Set[str]] = None
        if os.path.exists(full_path):
            try:
                with open(full_path, mode="r", encoding="utf-8") as f:
                    header = next(csv.reader(f), None)
                    if header:
                        columns = {col.strip() for col in header}
            except Exception as e:
                self.add_error(node, f"No se pudo leer el archivo '{file_path}': {str(e)}")
                columns = set()

        self.table.declare(
            name=var_name,
            type_="dataset",
            columns=columns,
            source=file_path,
        )
        return None

    def visit_AssignStmt(self, node: AssignStmt):
        var_name = node.target.name

        if self.table.exists(var_name):
            prev_symbol = self.table.lookup(var_name)
            if prev_symbol.is_dataset():
                self.add_error(
                    node.target,
                    f"No se puede redefinir el dataset '{var_name}' como una variable escalar.",
                )

        self.validate_expression(node.expr, in_dataset=False)
        self.table.declare(name=var_name, type_="scalar")
        return None

    def visit_TransformStmt(self, node: TransformStmt):
        target_name = node.target.name
        source_name = node.source.name

        if self.table.exists(target_name):
            prev_target = self.table.lookup(target_name)
            if prev_target.is_scalar():
                self.add_error(
                    node.target,
                    f"No se puede redefinir la variable escalar '{target_name}' como un dataset transformado.",
                )

        try:
            source_symbol = self.table.lookup(source_name)
        except ValueError:
            self.add_error(node.source, f"El dataset '{source_name}' no ha sido declarado previamente.")
            self.table.declare(name=target_name, type_="dataset", columns=None)
            return None

        if not source_symbol.is_dataset():
            self.add_error(node.source, f"'{source_name}' no es un dataset y no puede ser transformado.")
            return None

        self.current_dataset_name = source_name
        self.current_columns = set(source_symbol.columns) if source_symbol.columns is not None else None
        self.current_group_cols = set()

        for op in node.ops:
            self.visit(op)

        self.table.declare(
            name=target_name,
            type_="dataset",
            columns=set(self.current_columns) if self.current_columns is not None else None,
        )

        self.current_dataset_name = None
        self.current_columns = None
        self.current_group_cols = set()
        return None

    def visit_DropnaOp(self, node: DropnaOp):
        return None

    def visit_SelectOp(self, node: SelectOp):
        new_cols = set()
        for col_ref in node.columns:
            self.check_column(col_ref, col_ref.name)
            new_cols.add(col_ref.name)

        if self.current_columns is not None:
            self.current_columns = new_cols
        return None

    def visit_FilterOp(self, node: FilterOp):
        self.validate_expression(node.condition, in_dataset=True)
        return None

    def visit_AddOp(self, node: AddOp):
        self.validate_expression(node.expr, in_dataset=True)
        if self.current_columns is not None:
            self.current_columns.add(node.col_name.name)
        return None

    def visit_GroupbyOp(self, node: GroupbyOp):
        self.current_group_cols = set()
        for col_ref in node.columns:
            self.check_column(col_ref, col_ref.name)
            self.current_group_cols.add(col_ref.name)
        return None

    def visit_SummarizeOp(self, node: SummarizeOp):
        summary_cols = set()
        for item in node.items:
            self.check_column(item.source_col, item.source_col.name)
            summary_cols.add(item.target_col.name)

        if self.current_columns is not None:
            self.current_columns = self.current_group_cols | summary_cols
        return None

    def visit_SortOp(self, node: SortOp):
        self.check_column(node.col_name, node.col_name.name)
        return None

    def visit_PlotStmt(self, node: PlotStmt):
        plot_type = node.plot_type.name
        dataset_name = node.dataset.name

        if plot_type not in self.VALID_PLOTS:
            self.add_error(
                node.plot_type,
                f"El tipo de grafico '{plot_type}' no es valido. Soportados: {sorted(list(self.VALID_PLOTS))}.",
            )

        try:
            dataset_symbol = self.table.lookup(dataset_name)
        except ValueError:
            self.add_error(node.dataset, f"El dataset '{dataset_name}' utilizado en plot no ha sido declarado.")
            return None

        if not dataset_symbol.is_dataset():
            self.add_error(node.dataset, f"'{dataset_name}' no es un dataset y no puede ser graficado.")
            return None

        available_cols = dataset_symbol.columns
        present_properties = set()

        for prop in node.properties:
            prop_key = prop.key.name
            present_properties.add(prop_key)

            if prop_key in ("x", "y"):
                val_text = prop.raw_text
                is_scalar = self.table.exists(val_text) and self.table.lookup(val_text).is_scalar()
                if available_cols is not None:
                    if not prop.is_literal and not is_scalar and val_text not in available_cols:
                        self.add_error(
                            prop,
                            f"La columna '{val_text}' no existe en el dataset '{dataset_name}'.",
                            line=prop.value_line,
                            col=prop.value_column,
                        )

        if plot_type in ("scatter", "line"):
            if "x" not in present_properties or "y" not in present_properties:
                self.add_error(
                    node.plot_type,
                    f"El grafico '{plot_type}' requiere obligatoriamente las propiedades 'x' e 'y'.",
                )
        elif plot_type in ("hist", "boxplot"):
            if "x" not in present_properties:
                self.add_error(
                    node.plot_type,
                    f"El grafico '{plot_type}' requiere obligatoriamente la propiedad 'x'.",
                )

        return None


SemanticVisitor = SemanVisitor
