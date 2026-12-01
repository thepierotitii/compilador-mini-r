import os
import sys
import tempfile
import unittest
import subprocess
from antlr4 import InputStream, CommonTokenStream

from src.generated.MiniRLexer import MiniRLexer
from src.generated.MiniRParser import MiniRParser
from src.ast_builder import ASTBuilder
from src.ast_nodes import Program, LoadStmt, TransformStmt, PlotStmt
from src.seman_visitor import SemanVisitor
from src.ir_generator import IRGeneratorVisitor
from src.code_generator import PythonCodeGenerator
from main import CustomErrorListener, collect_tokens


def compile_source(source: str, base_path: str = ".", plot_dir: str = "output/plots"):
    input_stream = InputStream(source)
    lexer = MiniRLexer(input_stream)
    lexical_listener = CustomErrorListener()
    lexer.removeErrorListeners()
    lexer.addErrorListener(lexical_listener)

    tokens = CommonTokenStream(lexer)
    parser = MiniRParser(tokens)

    syntax_listener = CustomErrorListener()
    parser.removeErrorListeners()
    parser.addErrorListener(syntax_listener)

    tree = parser.program()
    if lexical_listener.errors or syntax_listener.errors:
        return lexical_listener.errors + syntax_listener.errors, [], None, None

    ast = ASTBuilder().build(tree)

    seman = SemanVisitor(base_path=base_path)
    seman.visit(ast)
    if seman.errors:
        return [], seman.errors, None, None

    ir_prog = IRGeneratorVisitor(seman.table).generate(ast)
    py_code = PythonCodeGenerator(plot_dir=plot_dir, show_plots=False).generate(ir_prog, source_name="test.mr")
    return [], [], ir_prog, py_code


class TestMiniRCompiler(unittest.TestCase):
    def test_valid_examples_compile_and_execute(self):
        valid_files = [
            ("examples/01_bar.mr", ["test_1_bar.png"]),
            ("examples/02_scatter_line.mr", ["test_1_scatter.png", "test_2_line.png"]),
            ("examples/03_hist_pie.mr", ["test_1_hist.png", "test_2_pie.png"]),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            for mr_file, expected_plots in valid_files:
                with self.subTest(file=mr_file):
                    with open(mr_file, "r", encoding="utf-8") as f:
                        source = f.read()

                    plot_dir = os.path.join(tmpdir, os.path.basename(mr_file))
                    syn_err, sem_err, ir_prog, py_code = compile_source(source, plot_dir=plot_dir)

                    self.assertEqual(syn_err, [])
                    self.assertEqual(sem_err, [])
                    self.assertIsNotNone(ir_prog)
                    self.assertGreater(len(ir_prog.instructions), 0)
                    self.assertIsNotNone(py_code)

                    py_file = os.path.join(tmpdir, os.path.basename(mr_file) + ".py")
                    with open(py_file, "w", encoding="utf-8") as f:
                        f.write(py_code)

                    res = subprocess.run([sys.executable, py_file], capture_output=True, text=True)
                    self.assertEqual(res.returncode, 0, msg=res.stderr)

                    for plot_name in expected_plots:
                        self.assertTrue(
                            os.path.exists(os.path.join(plot_dir, plot_name)),
                            msg=f"No se generó el gráfico esperado: {plot_name}",
                        )

    def test_semantic_error_examples(self):
        error_cases = [
            ("examples/04_error_columna.mr", "columna_falsa"),
            ("examples/05_error_dataset.mr", "dataset_inexistente"),
            ("examples/06_error_variable_no_declarada.mr", "total_ventas"),
            ("examples/07_error_tipo_invalid.mr", "no es un dataset"),
            ("examples/08_error_tipo_grafico.mr", "grafico_radar"),
            ("examples/09_error_redefinicion.mr", "redefinir"),
            ("examples/10_error_propiedad_plot.mr", "requiere obligatoriamente"),
            ("examples/11_error_division_cero.mr", "Division estatica por cero"),
        ]
        for mr_file, expected_fragment in error_cases:
            with self.subTest(file=mr_file):
                with open(mr_file, "r", encoding="utf-8") as f:
                    source = f.read()
                syn_err, sem_err, ir_prog, py_code = compile_source(source)
                self.assertEqual(syn_err, [])
                self.assertGreater(len(sem_err), 0)
                messages = " ".join(e["message"] for e in sem_err)
                self.assertIn(expected_fragment, messages)
                self.assertIsNone(ir_prog)
                self.assertIsNone(py_code)

    def test_full_pipeline_scalars_expressions_and_boxplot(self):
        source = """
        ventas = read("data/ventas.csv")
        factor = 1.18
        umbral = 30

        proc = ventas:
            dropna()
            add(con_igv = total * factor)
            filter(con_igv > umbral and cantidad >= 1)
            select(cliente, con_igv, cantidad)
            sort(con_igv, "asc")

        res = proc:
            groupby(cliente)
            summarize(prom = mean(con_igv), n = count(cantidad), mx = max(con_igv), mn = min(con_igv))

        plot boxplot(proc) { x: con_igv, title: "Distribucion con IGV" }
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            syn_err, sem_err, ir_prog, py_code = compile_source(source, plot_dir=tmpdir)
            self.assertEqual(syn_err, [])
            self.assertEqual(sem_err, [])
            self.assertIn("ADD_COL", ir_prog.to_text())
            self.assertIn("DROPNA", ir_prog.to_text())
            self.assertIn("SELECT", ir_prog.to_text())

            py_file = os.path.join(tmpdir, "full.py")
            with open(py_file, "w", encoding="utf-8") as f:
                f.write(py_code)

            res = subprocess.run([sys.executable, py_file], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue(os.path.exists(os.path.join(tmpdir, "test_1_boxplot.png")))

    def test_ast_builder_and_quadruples_triples(self):
        source = """
        x = 10 + 2 * 5
        """
        input_stream = InputStream(source)
        lexer = MiniRLexer(input_stream)
        tokens = CommonTokenStream(lexer)
        token_list = collect_tokens(tokens)
        self.assertIn(("ID", "x"), token_list)
        self.assertIn(("ASSIGN", "="), token_list)

        parser = MiniRParser(tokens)
        ast = ASTBuilder().build(parser.program())
        self.assertIsInstance(ast, Program)
        self.assertEqual(len(ast.statements), 1)

        ir_prog = IRGeneratorVisitor().generate(ast)
        quads = ir_prog.to_quadruples()
        triples = ir_prog.to_triples()
        self.assertEqual(len(quads), len(triples))
        self.assertTrue(any(q[0] == "*" for q in quads))
        self.assertTrue(any(q[0] == "+" for q in quads))

    def test_lexical_and_syntax_error_capture(self):
        lex_err_src = 'ventas = @ "data/ventas.csv"'
        front_errs, sem_errs, ir_prog, _ = compile_source(lex_err_src)
        self.assertGreater(len(front_errs), 0)
        self.assertEqual(sem_errs, [])
        self.assertIsNone(ir_prog)


if __name__ == "__main__":
    unittest.main()
