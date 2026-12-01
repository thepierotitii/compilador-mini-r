import os
from typing import List, Set
from src.ir import IRProgram, IRInstruction


class PythonCodeGenerator:
    """Traduce un programa en Representación Intermedia (IR) a código Python ejecutable (Pandas + Matplotlib)."""

    def __init__(self, plot_dir: str = "output/plots", show_plots: bool = False):
        self.plot_dir = plot_dir
        self.show_plots = show_plots
        self._series_temps: Set[str] = set()
        self._groupby_temps: Set[str] = set()
        self._plot_counter = 0

    def generate(self, ir_program: IRProgram, source_name: str = "programa") -> str:
        self._series_temps.clear()
        self._groupby_temps.clear()
        self._plot_counter = 0

        lines: List[str] = [
            f"# Código Python generado automáticamente por el Compilador Mini-R",
            f"# Origen: {source_name}",
            "import os",
            "import pandas as pd",
            "import matplotlib",
        ]
        if not self.show_plots:
            lines.append('matplotlib.use("Agg")')
        lines.extend([
            "import matplotlib.pyplot as plt",
            "",
        ])

        for instr in ir_program.instructions:
            lines.extend(self._emit_instruction(instr, source_name))

        return "\n".join(lines) + "\n"

    def save(self, code: str, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)

    def _strip_quotes(self, val: str) -> str:
        return val.strip('"\'')

    def _emit_instruction(self, instr: IRInstruction, source_name: str) -> List[str]:
        op = instr.op
        res = instr.result
        args = instr.args

        if op == "LOAD_CSV":
            path = self._strip_quotes(str(args[0]))
            return [f"{res} = pd.read_csv({repr(path)})"]

        if op == "COPY":
            return [f"{res} = {args[0]}.copy()"]

        if op == "ASSIGN":
            return [f"{res} = {args[0]}"]

        if op == "CONST":
            val = args[0]
            if isinstance(val, str) and (val.startswith('"') or val.startswith("'")):
                return [f"{res} = {repr(self._strip_quotes(val))}"]
            return [f"{res} = {repr(val)}"]

        if op == "LOAD_VAR":
            return [f"{res} = {args[0]}"]

        if op == "COL":
            df_var, col_name = args[0], self._strip_quotes(str(args[1]))
            self._series_temps.add(res)
            return [f"{res} = {df_var}[{repr(col_name)}]"]

        if op == "UNOP":
            unop = self._strip_quotes(str(args[0]))
            operand = args[1]
            if unop == "NOT":
                if operand in self._series_temps:
                    self._series_temps.add(res)
                    return [f"{res} = ~({operand})"]
                return [f"{res} = not ({operand})"]
            if unop == "-":
                if operand in self._series_temps:
                    self._series_temps.add(res)
                return [f"{res} = -({operand})"]

        if op == "BINOP":
            binop = self._strip_quotes(str(args[0]))
            left, right = args[1], args[2]
            is_series = (left in self._series_temps) or (right in self._series_temps)
            if is_series:
                self._series_temps.add(res)

            if binop == "AND":
                py_op = "&" if is_series else "and"
                return [f"{res} = ({left}) {py_op} ({right})"]
            if binop == "OR":
                py_op = "|" if is_series else "or"
                return [f"{res} = ({left}) {py_op} ({right})"]
            return [f"{res} = ({left}) {binop} ({right})"]

        if op == "CALL":
            func_name = self._strip_quotes(str(args[0]))
            call_args = ", ".join(str(a) for a in args[1])
            return [f"{res} = {func_name}({call_args})"]

        if op == "DROPNA":
            return [f"{res} = {args[0]}.dropna().copy()"]

        if op == "FILTER":
            df_var, cond_var = args[0], args[1]
            return [f"{res} = {df_var}[{cond_var}].copy()"]

        if op == "ADD_COL":
            df_var, col_name, val_var = args[0], self._strip_quotes(str(args[1])), args[2]
            return [
                f"{res} = {df_var}.copy()",
                f"{res}[{repr(col_name)}] = {val_var}",
            ]

        if op == "SELECT":
            df_var, cols = args[0], args[1]
            return [f"{res} = {df_var}[{repr(cols)}].copy()"]

        if op == "GROUPBY":
            df_var, cols = args[0], args[1]
            self._groupby_temps.add(res)
            return [f"{res} = {df_var}.groupby({repr(cols)}, as_index=False)"]

        if op == "SUMMARIZE":
            df_var, aggs = args[0], args[1]
            if df_var in self._groupby_temps:
                agg_items = [
                    f"{new_col}=({repr(src_col)}, {repr(func)})"
                    for new_col, (func, src_col) in aggs.items()
                ]
                return [f"{res} = {df_var}.agg({', '.join(agg_items)})"]
            else:
                dict_items = [
                    f"{repr(new_col)}: {df_var}[{repr(src_col)}].{func}()"
                    for new_col, (func, src_col) in aggs.items()
                ]
                return [f"{res} = pd.DataFrame([{{{', '.join(dict_items)}}}])"]

        if op == "SORT":
            df_var = args[0]
            col_name = self._strip_quotes(str(args[1]))
            order = self._strip_quotes(str(args[2])).lower()
            ascending = order != "desc"
            return [f"{res} = {df_var}.sort_values(by={repr(col_name)}, ascending={ascending}).reset_index(drop=True)"]

        if op == "PLOT":
            return self._emit_plot(args, source_name)

        return [f"# Instrucción IR no soportada: {instr}"]

    def _emit_plot(self, args: list, source_name: str) -> List[str]:
        plot_type = self._strip_quotes(str(args[0]))
        df_var = args[1]
        props = args[2]

        self._plot_counter += 1
        base_name = os.path.splitext(os.path.basename(source_name))[0]
        out_file = os.path.join(self.plot_dir, f"{base_name}_{self._plot_counter}_{plot_type}.png").replace("\\", "/")

        x_col = props.get("x")
        y_col = props.get("y")
        title = props.get("title", f"Gráfico {plot_type} - {df_var}")

        lines = [
            f"os.makedirs({repr(self.plot_dir.replace(chr(92), '/'))}, exist_ok=True)",
            "plt.figure(figsize=(8, 5))",
        ]

        if plot_type == "bar":
            if x_col and y_col:
                lines.append(f"plt.bar({df_var}[{repr(x_col)}].astype(str), {df_var}[{repr(y_col)}])")
                lines.append(f"plt.xlabel({repr(x_col)})")
                lines.append(f"plt.ylabel({repr(y_col)})")
            elif x_col:
                lines.append(f"{df_var}[{repr(x_col)}].value_counts().plot(kind='bar')")
                lines.append(f"plt.xlabel({repr(x_col)})")
        elif plot_type == "scatter":
            lines.append(f"plt.scatter({df_var}[{repr(x_col)}], {df_var}[{repr(y_col)}])")
            lines.append(f"plt.xlabel({repr(x_col)})")
            lines.append(f"plt.ylabel({repr(y_col)})")
        elif plot_type == "line":
            lines.append(f"plt.plot({df_var}[{repr(x_col)}], {df_var}[{repr(y_col)}], marker='o')")
            lines.append(f"plt.xlabel({repr(x_col)})")
            lines.append(f"plt.ylabel({repr(y_col)})")
        elif plot_type == "hist":
            lines.append(f"plt.hist({df_var}[{repr(x_col)}], bins=10, edgecolor='black')")
            lines.append(f"plt.xlabel({repr(x_col)})")
            lines.append('plt.ylabel("Frecuencia")')
        elif plot_type == "pie":
            if x_col and y_col:
                lines.append(f"plt.pie({df_var}[{repr(y_col)}], labels={df_var}[{repr(x_col)}].astype(str), autopct='%1.1f%%')")
            elif x_col:
                lines.append(f"_counts = {df_var}[{repr(x_col)}].value_counts()")
                lines.append("plt.pie(_counts.values, labels=_counts.index.astype(str), autopct='%1.1f%%')")
        elif plot_type == "boxplot":
            lines.append(f"plt.boxplot({df_var}[{repr(x_col)}].dropna())")
            lines.append(f"plt.xlabel({repr(x_col)})")

        lines.extend([
            f"plt.title({repr(title)})",
            "plt.tight_layout()",
            f"plt.savefig({repr(out_file)})",
        ])
        if self.show_plots:
            lines.append("plt.show()")
        lines.append("plt.close()")
        return lines
