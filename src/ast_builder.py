from typing import Any, Tuple
from src.generated.MiniRVisitor import MiniRVisitor
from src.generated.MiniRParser import MiniRParser
from src.ast_nodes import (
    AddOp,
    AssignStmt,
    BinOpExpr,
    DropnaOp,
    Expr,
    FilterOp,
    FuncCallExpr,
    GroupbyOp,
    IdentifierExpr,
    IdRef,
    LiteralExpr,
    LoadStmt,
    PlotProperty,
    PlotStmt,
    Program,
    SelectOp,
    SortOp,
    SummarizeItem,
    SummarizeOp,
    TransformStmt,
    UnaryOpExpr,
)


def _pos(node: Any) -> Tuple[int, int]:
    """Extrae (línea, columna) de un TerminalNode o ParserRuleContext."""
    if hasattr(node, "symbol") and node.symbol is not None:
        return node.symbol.line, node.symbol.column
    if hasattr(node, "start") and node.start is not None:
        return node.start.line, node.start.column
    return 0, 0


def _id_ref(node: Any) -> IdRef:
    line, col = _pos(node)
    return IdRef(name=node.getText(), line=line, column=col)


class ASTBuilder(MiniRVisitor):
    """Construye un AST propio e inmutable a partir del Parse Tree de ANTLR4."""

    def build(self, tree: MiniRParser.ProgramContext) -> Program:
        return self.visitProgram(tree)

    def visitProgram(self, ctx: MiniRParser.ProgramContext) -> Program:
        line, col = _pos(ctx)
        stmts = tuple(self.visit(s) for s in ctx.statement())
        return Program(statements=stmts, line=line, column=col)

    def visitLoadStmt(self, ctx: MiniRParser.LoadStmtContext) -> LoadStmt:
        line, col = _pos(ctx)
        target = _id_ref(ctx.ID())
        file_path = ctx.STRING().getText().strip('"\'')
        return LoadStmt(target=target, file_path=file_path, line=line, column=col)

    def visitAssignStmt(self, ctx: MiniRParser.AssignStmtContext) -> AssignStmt:
        line, col = _pos(ctx)
        target = _id_ref(ctx.ID())
        expr = self.visit(ctx.expr())
        return AssignStmt(target=target, expr=expr, line=line, column=col)

    def visitTransformStmt(self, ctx: MiniRParser.TransformStmtContext) -> TransformStmt:
        line, col = _pos(ctx)
        target = _id_ref(ctx.ID(0))
        source = _id_ref(ctx.ID(1))
        ops = tuple(self.visit(op) for op in ctx.transformOp())
        return TransformStmt(target=target, source=source, ops=ops, line=line, column=col)

    # --- Operaciones de transformación ---

    def visitDropnaOp(self, ctx: MiniRParser.DropnaOpContext) -> DropnaOp:
        line, col = _pos(ctx)
        return DropnaOp(line=line, column=col)

    def visitFilterOp(self, ctx: MiniRParser.FilterOpContext) -> FilterOp:
        line, col = _pos(ctx)
        return FilterOp(condition=self.visit(ctx.expr()), line=line, column=col)

    def visitAddOp(self, ctx: MiniRParser.AddOpContext) -> AddOp:
        line, col = _pos(ctx)
        return AddOp(col_name=_id_ref(ctx.ID()), expr=self.visit(ctx.expr()), line=line, column=col)

    def visitSelectOp(self, ctx: MiniRParser.SelectOpContext) -> SelectOp:
        line, col = _pos(ctx)
        cols = tuple(_id_ref(id_node) for id_node in ctx.idList().ID())
        return SelectOp(columns=cols, line=line, column=col)

    def visitGroupbyOp(self, ctx: MiniRParser.GroupbyOpContext) -> GroupbyOp:
        line, col = _pos(ctx)
        cols = tuple(_id_ref(id_node) for id_node in ctx.idList().ID())
        return GroupbyOp(columns=cols, line=line, column=col)

    def visitSummarizeOp(self, ctx: MiniRParser.SummarizeOpContext) -> SummarizeOp:
        line, col = _pos(ctx)
        items = []
        for item in ctx.summarizeItem():
            il, ic = _pos(item)
            agg_call = item.aggCall()
            items.append(
                SummarizeItem(
                    target_col=_id_ref(item.ID()),
                    func_name=agg_call.aggFunc().getText(),
                    source_col=_id_ref(agg_call.ID()),
                    line=il,
                    column=ic,
                )
            )
        return SummarizeOp(items=tuple(items), line=line, column=col)

    def visitSortOp(self, ctx: MiniRParser.SortOpContext) -> SortOp:
        line, col = _pos(ctx)
        order = "asc"
        if ctx.sortOrder():
            order = ctx.sortOrder().getText().strip('"\'').lower()
        return SortOp(col_name=_id_ref(ctx.ID()), order=order, line=line, column=col)

    # --- Visualización ---

    def visitPlotStmt(self, ctx: MiniRParser.PlotStmtContext) -> PlotStmt:
        line, col = _pos(ctx)
        plot_type = _id_ref(ctx.ID(0))
        dataset = _id_ref(ctx.ID(1))
        props = []
        if ctx.plotPropertyList():
            for prop in ctx.plotPropertyList().plotProperty():
                pl, pc = _pos(prop)
                key = _id_ref(prop.ID(0))
                val_node = prop.getChild(2)
                val_text = val_node.getText()
                vl, vc = _pos(val_node)
                is_literal = val_text.startswith(('"', "'")) or val_text.replace(".", "", 1).isdigit()

                if val_text.startswith(('"', "'")):
                    parsed_val: Any = val_text.strip('"\'')
                elif val_text.isdigit():
                    parsed_val = int(val_text)
                else:
                    try:
                        parsed_val = float(val_text)
                    except ValueError:
                        parsed_val = val_text

                props.append(
                    PlotProperty(
                        key=key,
                        value=parsed_val,
                        raw_text=val_text,
                        is_literal=is_literal,
                        value_line=vl,
                        value_column=vc,
                        line=pl,
                        column=pc,
                    )
                )
        return PlotStmt(plot_type=plot_type, dataset=dataset, properties=tuple(props), line=line, column=col)

    # --- Expresiones ---

    def visitParenExpr(self, ctx: MiniRParser.ParenExprContext) -> Expr:
        return self.visit(ctx.expr())

    def visitNotExpr(self, ctx: MiniRParser.NotExprContext) -> UnaryOpExpr:
        line, col = _pos(ctx)
        return UnaryOpExpr(op="NOT", operand=self.visit(ctx.expr()), line=line, column=col)

    def visitUnaryMinusExpr(self, ctx: MiniRParser.UnaryMinusExprContext) -> UnaryOpExpr:
        line, col = _pos(ctx)
        return UnaryOpExpr(op="-", operand=self.visit(ctx.expr()), line=line, column=col)

    def visitMulDivExpr(self, ctx: MiniRParser.MulDivExprContext) -> BinOpExpr:
        op_token = ctx.getChild(1)
        line, col = _pos(op_token)
        return BinOpExpr(
            op=op_token.getText(),
            left=self.visit(ctx.expr(0)),
            right=self.visit(ctx.expr(1)),
            line=line,
            column=col,
        )

    def visitAddSubExpr(self, ctx: MiniRParser.AddSubExprContext) -> BinOpExpr:
        op_token = ctx.getChild(1)
        line, col = _pos(op_token)
        return BinOpExpr(
            op=op_token.getText(),
            left=self.visit(ctx.expr(0)),
            right=self.visit(ctx.expr(1)),
            line=line,
            column=col,
        )

    def visitRelationalExpr(self, ctx: MiniRParser.RelationalExprContext) -> BinOpExpr:
        op_token = ctx.getChild(1)
        line, col = _pos(op_token)
        return BinOpExpr(
            op=op_token.getText(),
            left=self.visit(ctx.expr(0)),
            right=self.visit(ctx.expr(1)),
            line=line,
            column=col,
        )

    def visitAndExpr(self, ctx: MiniRParser.AndExprContext) -> BinOpExpr:
        op_token = ctx.getChild(1)
        line, col = _pos(op_token)
        return BinOpExpr(
            op="AND",
            left=self.visit(ctx.expr(0)),
            right=self.visit(ctx.expr(1)),
            line=line,
            column=col,
        )

    def visitOrExpr(self, ctx: MiniRParser.OrExprContext) -> BinOpExpr:
        op_token = ctx.getChild(1)
        line, col = _pos(op_token)
        return BinOpExpr(
            op="OR",
            left=self.visit(ctx.expr(0)),
            right=self.visit(ctx.expr(1)),
            line=line,
            column=col,
        )

    def visitFuncCallExpr(self, ctx: MiniRParser.FuncCallExprContext) -> FuncCallExpr:
        line, col = _pos(ctx)
        args = tuple(self.visit(sub) for sub in ctx.exprList().expr()) if ctx.exprList() else ()
        return FuncCallExpr(name=ctx.ID().getText(), args=args, line=line, column=col)

    def visitAtomExpr(self, ctx: MiniRParser.AtomExprContext) -> Expr:
        primary = ctx.primary()
        line, col = _pos(primary)
        raw = primary.getText()

        if primary.INT():
            return LiteralExpr(value=int(raw), raw=raw, line=line, column=col)
        if primary.FLOAT():
            return LiteralExpr(value=float(raw), raw=raw, line=line, column=col)
        if primary.STRING():
            return LiteralExpr(value=raw, raw=raw, line=line, column=col)
        if primary.TRUE():
            return LiteralExpr(value=True, raw=raw, line=line, column=col)
        if primary.FALSE():
            return LiteralExpr(value=False, raw=raw, line=line, column=col)
        return IdentifierExpr(name=raw, line=line, column=col)
