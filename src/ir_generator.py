from typing import Any, Optional
from antlr4 import ParserRuleContext

from src.ast_builder import ASTBuilder
from src.ast_nodes import (
    AddOp,
    AssignStmt,
    BinOpExpr,
    DropnaOp,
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
from src.ir import IRProgram
from src.symbol_table import SymbolTable


class IRGeneratorVisitor:
    """Genera Representación Intermedia (IR) de tres direcciones a partir del AST validado."""

    def __init__(self, symbol_table: Optional[SymbolTable] = None):
        self.program = IRProgram()
        self.table = symbol_table or SymbolTable()
        self._current_df: Optional[str] = None
        self._in_dataset: bool = False

    def generate(self, tree_or_ast: Any) -> IRProgram:
        if isinstance(tree_or_ast, ParserRuleContext):
            tree_or_ast = ASTBuilder().build(tree_or_ast)
        self.visit(tree_or_ast)
        return self.program

    def visit(self, node: Any):
        method_name = f"visit_{type(node).__name__}"
        visitor = getattr(self, method_name, None)
        if visitor is None:
            raise ValueError(f"Nodo AST no soportado en IRGeneratorVisitor: {type(node).__name__}")
        return visitor(node)

    # --- Sentencias principales ---

    def visit_Program(self, node: Program):
        for stmt in node.statements:
            self.visit(stmt)
        return self.program

    def visit_LoadStmt(self, node: LoadStmt):
        var_name = node.target.name
        self.program.emit("LOAD_CSV", result=var_name, args=[f'"{node.file_path}"'])
        return var_name

    def visit_AssignStmt(self, node: AssignStmt):
        var_name = node.target.name
        self._in_dataset = False
        self._current_df = None
        val_temp = self.visit(node.expr)
        self.program.emit("ASSIGN", result=var_name, args=[val_temp])
        return var_name

    def visit_TransformStmt(self, node: TransformStmt):
        target_name = node.target.name
        source_name = node.source.name

        df_temp = self.program.new_temp()
        self.program.emit("COPY", result=df_temp, args=[source_name])
        self._current_df = df_temp
        self._in_dataset = True

        for op in node.ops:
            self.visit(op)

        self.program.emit("ASSIGN", result=target_name, args=[self._current_df])
        self._current_df = None
        self._in_dataset = False
        return target_name

    # --- Operaciones de transformación ---

    def visit_DropnaOp(self, node: DropnaOp):
        out_temp = self.program.new_temp()
        self.program.emit("DROPNA", result=out_temp, args=[self._current_df])
        self._current_df = out_temp
        return out_temp

    def visit_FilterOp(self, node: FilterOp):
        cond_temp = self.visit(node.condition)
        out_temp = self.program.new_temp()
        self.program.emit("FILTER", result=out_temp, args=[self._current_df, cond_temp])
        self._current_df = out_temp
        return out_temp

    def visit_AddOp(self, node: AddOp):
        val_temp = self.visit(node.expr)
        out_temp = self.program.new_temp()
        self.program.emit("ADD_COL", result=out_temp, args=[self._current_df, f'"{node.col_name.name}"', val_temp])
        self._current_df = out_temp
        return out_temp

    def visit_SelectOp(self, node: SelectOp):
        cols = [c.name for c in node.columns]
        out_temp = self.program.new_temp()
        self.program.emit("SELECT", result=out_temp, args=[self._current_df, cols])
        self._current_df = out_temp
        return out_temp

    def visit_GroupbyOp(self, node: GroupbyOp):
        cols = [c.name for c in node.columns]
        out_temp = self.program.new_temp()
        self.program.emit("GROUPBY", result=out_temp, args=[self._current_df, cols])
        self._current_df = out_temp
        return out_temp

    def visit_SummarizeOp(self, node: SummarizeOp):
        aggs = {
            item.target_col.name: [item.func_name, item.source_col.name]
            for item in node.items
        }
        out_temp = self.program.new_temp()
        self.program.emit("SUMMARIZE", result=out_temp, args=[self._current_df, aggs])
        self._current_df = out_temp
        return out_temp

    def visit_SortOp(self, node: SortOp):
        out_temp = self.program.new_temp()
        self.program.emit("SORT", result=out_temp, args=[self._current_df, f'"{node.col_name.name}"', f'"{node.order}"'])
        self._current_df = out_temp
        return out_temp

    # --- Visualización ---

    def visit_PlotStmt(self, node: PlotStmt):
        props = {prop.key.name: prop.value for prop in node.properties}
        self.program.emit("PLOT", result=None, args=[f'"{node.plot_type.name}"', node.dataset.name, props])
        return None

    # --- Expresiones ---

    def visit_UnaryOpExpr(self, node: UnaryOpExpr):
        operand = self.visit(node.operand)
        temp = self.program.new_temp()
        self.program.emit("UNOP", result=temp, args=[f'"{node.op}"', operand])
        return temp

    def visit_BinOpExpr(self, node: BinOpExpr):
        left = self.visit(node.left)
        right = self.visit(node.right)
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=[f'"{node.op}"', left, right])
        return temp

    def visit_FuncCallExpr(self, node: FuncCallExpr):
        call_args = [self.visit(arg) for arg in node.args]
        temp = self.program.new_temp()
        self.program.emit("CALL", result=temp, args=[f'"{node.name}"', call_args])
        return temp

    def visit_LiteralExpr(self, node: LiteralExpr):
        temp = self.program.new_temp()
        self.program.emit("CONST", result=temp, args=[node.value])
        return temp

    def visit_IdentifierExpr(self, node: IdentifierExpr):
        temp = self.program.new_temp()
        if self._in_dataset:
            is_scalar = self.table.exists(node.name) and self.table.lookup(node.name).is_scalar()
            if is_scalar:
                self.program.emit("LOAD_VAR", result=temp, args=[node.name])
            else:
                self.program.emit("COL", result=temp, args=[self._current_df, f'"{node.name}"'])
        else:
            self.program.emit("LOAD_VAR", result=temp, args=[node.name])
        return temp
