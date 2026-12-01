from typing import Optional
from src.generated.MiniRVisitor import MiniRVisitor
from src.generated.MiniRParser import MiniRParser
from src.ir import IRProgram
from src.symbol_table import SymbolTable


class IRGeneratorVisitor(MiniRVisitor):
    """Genera Representación Intermedia (IR) de tres direcciones a partir del AST validado."""

    def __init__(self, symbol_table: Optional[SymbolTable] = None):
        super().__init__()
        self.program = IRProgram()
        self.table = symbol_table or SymbolTable()
        self._current_df: Optional[str] = None
        self._in_dataset: bool = False

    def generate(self, tree) -> IRProgram:
        self.visit(tree)
        return self.program

    # --- Sentencias principales ---

    def visitProgram(self, ctx: MiniRParser.ProgramContext):
        for stmt in ctx.statement():
            self.visit(stmt)
        return self.program

    def visitLoadStmt(self, ctx: MiniRParser.LoadStmtContext):
        var_name = ctx.ID().getText()
        raw_path = ctx.STRING().getText()
        self.program.emit("LOAD_CSV", result=var_name, args=[raw_path])
        return var_name

    def visitAssignStmt(self, ctx: MiniRParser.AssignStmtContext):
        var_name = ctx.ID().getText()
        self._in_dataset = False
        self._current_df = None
        val_temp = self.visit(ctx.expr())
        self.program.emit("ASSIGN", result=var_name, args=[val_temp])
        return var_name

    def visitTransformStmt(self, ctx: MiniRParser.TransformStmtContext):
        target_name = ctx.ID(0).getText()
        source_name = ctx.ID(1).getText()

        df_temp = self.program.new_temp()
        self.program.emit("COPY", result=df_temp, args=[source_name])
        self._current_df = df_temp
        self._in_dataset = True

        for op in ctx.transformOp():
            self.visit(op)

        self.program.emit("ASSIGN", result=target_name, args=[self._current_df])
        self._current_df = None
        self._in_dataset = False
        return target_name

    # --- Operaciones de transformación ---

    def visitDropnaOp(self, ctx: MiniRParser.DropnaOpContext):
        out_temp = self.program.new_temp()
        self.program.emit("DROPNA", result=out_temp, args=[self._current_df])
        self._current_df = out_temp
        return out_temp

    def visitFilterOp(self, ctx: MiniRParser.FilterOpContext):
        cond_temp = self.visit(ctx.expr())
        out_temp = self.program.new_temp()
        self.program.emit("FILTER", result=out_temp, args=[self._current_df, cond_temp])
        self._current_df = out_temp
        return out_temp

    def visitAddOp(self, ctx: MiniRParser.AddOpContext):
        col_name = ctx.ID().getText()
        val_temp = self.visit(ctx.expr())
        out_temp = self.program.new_temp()
        self.program.emit("ADD_COL", result=out_temp, args=[self._current_df, f'"{col_name}"', val_temp])
        self._current_df = out_temp
        return out_temp

    def visitSelectOp(self, ctx: MiniRParser.SelectOpContext):
        cols = [id_node.getText() for id_node in ctx.idList().ID()]
        out_temp = self.program.new_temp()
        self.program.emit("SELECT", result=out_temp, args=[self._current_df, cols])
        self._current_df = out_temp
        return out_temp

    def visitGroupbyOp(self, ctx: MiniRParser.GroupbyOpContext):
        cols = [id_node.getText() for id_node in ctx.idList().ID()]
        out_temp = self.program.new_temp()
        self.program.emit("GROUPBY", result=out_temp, args=[self._current_df, cols])
        self._current_df = out_temp
        return out_temp

    def visitSummarizeOp(self, ctx: MiniRParser.SummarizeOpContext):
        aggs = {}
        for item in ctx.summarizeItem():
            new_col = item.ID().getText()
            agg_call = item.aggCall()
            func_name = agg_call.aggFunc().getText()
            source_col = agg_call.ID().getText()
            aggs[new_col] = [func_name, source_col]

        out_temp = self.program.new_temp()
        self.program.emit("SUMMARIZE", result=out_temp, args=[self._current_df, aggs])
        self._current_df = out_temp
        return out_temp

    def visitSortOp(self, ctx: MiniRParser.SortOpContext):
        col_name = ctx.ID().getText()
        order = "asc"
        if ctx.sortOrder():
            order = ctx.sortOrder().getText().strip('"\'').lower()
        out_temp = self.program.new_temp()
        self.program.emit("SORT", result=out_temp, args=[self._current_df, f'"{col_name}"', f'"{order}"'])
        self._current_df = out_temp
        return out_temp

    # --- Visualización ---

    def visitPlotStmt(self, ctx: MiniRParser.PlotStmtContext):
        plot_type = ctx.ID(0).getText()
        dataset_name = ctx.ID(1).getText()
        props = {}
        if ctx.plotPropertyList():
            for prop in ctx.plotPropertyList().plotProperty():
                key = prop.ID(0).getText()
                val_node = prop.getChild(2)
                val_text = val_node.getText()
                if val_text.startswith(('"', "'")):
                    props[key] = val_text.strip('"\'')
                elif val_text.isdigit():
                    props[key] = int(val_text)
                else:
                    try:
                        props[key] = float(val_text)
                    except ValueError:
                        props[key] = val_text

        self.program.emit("PLOT", result=None, args=[f'"{plot_type}"', dataset_name, props])
        return None

    # --- Expresiones ---

    def visitParenExpr(self, ctx: MiniRParser.ParenExprContext):
        return self.visit(ctx.expr())

    def visitNotExpr(self, ctx: MiniRParser.NotExprContext):
        operand = self.visit(ctx.expr())
        temp = self.program.new_temp()
        self.program.emit("UNOP", result=temp, args=['"NOT"', operand])
        return temp

    def visitUnaryMinusExpr(self, ctx: MiniRParser.UnaryMinusExprContext):
        operand = self.visit(ctx.expr())
        temp = self.program.new_temp()
        self.program.emit("UNOP", result=temp, args=['"-"', operand])
        return temp

    def visitMulDivExpr(self, ctx: MiniRParser.MulDivExprContext):
        left = self.visit(ctx.expr(0))
        right = self.visit(ctx.expr(1))
        op = ctx.getChild(1).getText()
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=[f'"{op}"', left, right])
        return temp

    def visitAddSubExpr(self, ctx: MiniRParser.AddSubExprContext):
        left = self.visit(ctx.expr(0))
        right = self.visit(ctx.expr(1))
        op = ctx.getChild(1).getText()
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=[f'"{op}"', left, right])
        return temp

    def visitRelationalExpr(self, ctx: MiniRParser.RelationalExprContext):
        left = self.visit(ctx.expr(0))
        right = self.visit(ctx.expr(1))
        op = ctx.getChild(1).getText()
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=[f'"{op}"', left, right])
        return temp

    def visitAndExpr(self, ctx: MiniRParser.AndExprContext):
        left = self.visit(ctx.expr(0))
        right = self.visit(ctx.expr(1))
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=['"AND"', left, right])
        return temp

    def visitOrExpr(self, ctx: MiniRParser.OrExprContext):
        left = self.visit(ctx.expr(0))
        right = self.visit(ctx.expr(1))
        temp = self.program.new_temp()
        self.program.emit("BINOP", result=temp, args=['"OR"', left, right])
        return temp

    def visitFuncCallExpr(self, ctx: MiniRParser.FuncCallExprContext):
        func_name = ctx.ID().getText()
        call_args = []
        if ctx.exprList():
            for sub in ctx.exprList().expr():
                call_args.append(self.visit(sub))
        temp = self.program.new_temp()
        self.program.emit("CALL", result=temp, args=[f'"{func_name}"', call_args])
        return temp

    def visitAtomExpr(self, ctx: MiniRParser.AtomExprContext):
        primary = ctx.primary()
        temp = self.program.new_temp()

        if primary.INT():
            self.program.emit("CONST", result=temp, args=[int(primary.INT().getText())])
        elif primary.FLOAT():
            self.program.emit("CONST", result=temp, args=[float(primary.FLOAT().getText())])
        elif primary.STRING():
            self.program.emit("CONST", result=temp, args=[primary.STRING().getText()])
        elif primary.TRUE():
            self.program.emit("CONST", result=temp, args=[True])
        elif primary.FALSE():
            self.program.emit("CONST", result=temp, args=[False])
        elif primary.ID():
            name = primary.ID().getText()
            if self._in_dataset:
                is_scalar = self.table.exists(name) and self.table.lookup(name).is_scalar()
                if is_scalar:
                    self.program.emit("LOAD_VAR", result=temp, args=[name])
                else:
                    self.program.emit("COL", result=temp, args=[self._current_df, f'"{name}"'])
            else:
                self.program.emit("LOAD_VAR", result=temp, args=[name])
        return temp
