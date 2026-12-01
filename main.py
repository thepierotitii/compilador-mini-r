import sys
import os
import argparse
import subprocess
from antlr4 import CommonTokenStream, InputStream, Token
from antlr4.error.ErrorListener import ErrorListener

from src.generated.MiniRLexer import MiniRLexer
from src.generated.MiniRParser import MiniRParser
from src.ast_builder import ASTBuilder
from src.seman_visitor import SemanVisitor as SemanticVisitor
from src.ir_generator import IRGeneratorVisitor
from src.code_generator import PythonCodeGenerator


class CustomErrorListener(ErrorListener):
    """Listener personalizado para capturar errores léxicos o sintácticos sin detener la ejecución."""

    def __init__(self):
        super().__init__()
        self.errors = []

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        self.errors.append({
            "line": line,
            "column": column,
            "message": msg,
        })


CustomSyntaxErrorListener = CustomErrorListener


def collect_tokens(tokens: CommonTokenStream):
    """Extrae la lista (TIPO, TEXTO) de un CommonTokenStream omitiendo EOF."""
    tokens.fill()
    resultado = []
    for token in tokens.tokens:
        if token.type == Token.EOF:
            continue
        nombre = MiniRLexer.symbolicNames[token.type]
        resultado.append((nombre, token.text))
    return resultado


def run_pipeline(file_path, out_dir="output", show_ir=False, show_tokens=False, execute=False):
    print(f" EJECUTANDO: {file_path}")

    if not os.path.exists(file_path):
        print(f"[!] Error: El archivo '{file_path}' no existe.")
        return False

    with open(file_path, "r", encoding="utf-8") as f:
        codigo_fuente = f.read()

    # 1. analisis lexico y sintactico con captura separada de errores
    input_stream = InputStream(codigo_fuente)
    lexer = MiniRLexer(input_stream)
    lexical_listener = CustomErrorListener()
    lexer.removeErrorListeners()
    lexer.addErrorListener(lexical_listener)

    tokens = CommonTokenStream(lexer)

    if show_tokens:
        token_list = collect_tokens(tokens)
        print(f"    [TOKENS] ({len(token_list)} tokens):")
        for nombre, texto in token_list:
            print(f"      * {nombre:<15} {texto}")

    parser = MiniRParser(tokens)
    syntax_listener = CustomErrorListener()
    parser.removeErrorListeners()
    parser.addErrorListener(syntax_listener)

    tree = parser.program()

    if lexical_listener.errors:
        print("[!] Errores lexicos detectados:")
        for err in lexical_listener.errors:
            print(f"   - L{err['line']}:C{err['column']} -> {err['message']}")
        return False

    if syntax_listener.errors:
        print("[!] Errores sintacticos detectados:")
        for err in syntax_listener.errors:
            print(f"   - L{err['line']}:C{err['column']} -> {err['message']}")
        return False

    # 2. construccion del AST propio
    ast = ASTBuilder().build(tree)

    # 3. analisis semantico sobre el AST
    visitor = SemanticVisitor(base_path=".")
    visitor.visit(ast)

    if visitor.errors:
        print(f"[X] Se encontraron {len(visitor.errors)} error(es) semantico(s):")
        for err in visitor.errors:
            print(f"   - L{err['line']}:C{err['column']} -> {err['message']}")
        return False

    print("[V] Analisis semantico exitoso! No se detectaron errores.")
    print("    Tabla de simbolos resultante:")
    for id_name, meta in visitor.symbol_table.items():
        print(f"      * {id_name}: {meta}")

    # 4. generacion de codigo intermedio (IR)
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    os.makedirs(out_dir, exist_ok=True)
    ir_path = os.path.join(out_dir, f"{base_name}.ir")
    py_path = os.path.join(out_dir, f"{base_name}.py")

    ir_gen = IRGeneratorVisitor(visitor.table)
    ir_program = ir_gen.generate(ast)
    ir_program.save(ir_path)
    print(f"    [IR] Codigo intermedio generado: {ir_path}")

    if show_ir:
        print("    --- IR ---")
        for line in ir_program.to_text().splitlines():
            print(f"      {line}")
        print("    --- CUADRUPLOS ---")
        for idx, quad in enumerate(ir_program.to_quadruples()):
            print(f"      [{idx}] {quad}")

    # 5. generacion de codigo destino (Python / Pandas / Matplotlib)
    plot_dir = os.path.join(out_dir, "plots")
    codegen = PythonCodeGenerator(plot_dir=plot_dir, show_plots=False)
    py_code = codegen.generate(ir_program, source_name=file_path)
    codegen.save(py_code, py_path)
    print(f"    [PY] Codigo destino generado: {py_path}")

    # 6. ejecucion opcional del codigo generado
    if execute:
        print(f"    [RUN] Ejecutando {py_path}...")
        result = subprocess.run([sys.executable, py_path], capture_output=True, text=True)
        if result.returncode == 0:
            print("    [RUN] Ejecucion completada correctamente.")
        else:
            print(f"    [RUN] Error durante la ejecucion:\n{result.stderr}")
            return False

    return True


def main():
    arg_parser = argparse.ArgumentParser(description="Compilador Mini-R (Front-end, AST, Semántica, IR y Generación de Código)")
    arg_parser.add_argument("filepath", nargs="?", help="Ruta del archivo .mr a compilar (opcional)")
    arg_parser.add_argument("--out-dir", default="output", help="Directorio de salida para archivos .ir y .py")
    arg_parser.add_argument("--tokens", action="store_true", help="Mostrar los tokens reconocidos por el lexer")
    arg_parser.add_argument("--show-ir", action="store_true", help="Mostrar el código intermedio (IR) y cuádruplos en consola")
    arg_parser.add_argument("--run", action="store_true", help="Ejecutar el código Python generado")

    args = arg_parser.parse_args()

    if args.filepath:
        run_pipeline(
            args.filepath,
            out_dir=args.out_dir,
            show_ir=args.show_ir,
            show_tokens=args.tokens,
            execute=args.run,
        )
    else:
        examples_dir = "examples"
        if os.path.exists(examples_dir):
            files = sorted([f for f in os.listdir(examples_dir) if f.endswith(".mr") or f.endswith(".txt")])
            if files:
                for filename in files:
                    filepath = os.path.join(examples_dir, filename)
                    run_pipeline(
                        filepath,
                        out_dir=args.out_dir,
                        show_ir=args.show_ir,
                        show_tokens=args.tokens,
                        execute=args.run,
                    )
            else:
                print(f"[!] No se encontraron archivos de prueba en '{examples_dir}'.")
        else:
            print("Uso: python main.py <ruta_del_archivo.mr>")


if __name__ == "__main__":
    main()
