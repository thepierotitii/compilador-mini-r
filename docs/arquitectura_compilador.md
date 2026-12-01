# Arquitectura del Compilador Mini-R

**Curso:** Teoría de Compiladores  
**Hito:** Trabajo Final (Hito 3 - Semana 15)  
**Lenguaje Diseñado:** Mini-R (DSL Declarativo para Análisis y Visualización de Datos)  

---

## 1. Visión General de la Arquitectura

El compilador de **Mini-R** está diseñado siguiendo la arquitectura clásica de compiladores en tres etapas principales: **Front-end**, **Middle-end (Semántica y Tabla de Símbolos)** y **Back-end (Generación de Código Intermedio y Código Destino)**. Su objetivo es procesar scripts declarativos de manipulación y graficación de datos, validando preventivamente esquemas de datos, consistencia dimensional y reglas de tipado estático antes de emitir representación intermedia y código ejecutable.

```mermaid
flowchart TD
    subgraph FRONTEND ["1. Front-end (ANTLR4)"]
        A["Código Fuente Mini-R (.mr)"] --> B["Analizador Léxico (MiniRLexer)"]
        B -->|Flujo de Tokens| C["Analizador Sintáctico (MiniRParser)"]
        C -->|Parse Tree| D["Constructor de AST (ASTBuilder -> Program)"]
    end

    subgraph MIDDLEEND ["2. Middle-end (Análisis Semántico)"]
        D -->|AST Inmutable| E["Visitor Semántico (SemanVisitor)"]
        F[("Tabla de Símbolos (SymbolTable)")] <-->|Registro y Consulta de Símbolos| E
        G[("Esquema CSV en Disco (data/*.csv)")] -.->|Lectura de Cabeceras| E
        E --> H{"¿Errores Semánticos?"}
        H -->|Sí| I["Reporte de Errores Semánticos (Línea / Columna)"]
        H -->|No| J["AST Validado"]
    end

    subgraph BACKEND ["3. Back-end (IR y Generación de Código)"]
        J --> K["Generador de IR (IRGeneratorVisitor)"]
        K -->|output/*.ir| L["Generador de Código Python (PythonCodeGenerator)"]
        L -->|output/*.py| M["Ejecución Runtime (Pandas + Matplotlib / PNG)"]
    end
```

---

## 2. Descripción de Componentes por Fases

### 2.1. Front-end (Léxico y Sintáctico)
Implementado mediante **ANTLR4** con gramática unificada en `grammar/MiniR.g4`:

1. **Analizador Léxico (`MiniRLexer`):**
   - Transforma la cadena de caracteres de entrada en un flujo continuo de tokens categorizados.
   - Maneja palabras clave (`read`, `dropna`, `filter`, `add`, `select`, `groupby`, `summarize`, `sort`, `plot`), funciones estadísticas (`sum`, `mean`, `count`, `max`, `min`), operadores aritméticos (`+`, `-`, `*`, `/`, `%`), lógicos (`and`, `or`, `not`), relacionales (`==`, `!=`, `<`, `<=`, `>`, `>=`), literales (`INT`, `FLOAT`, `STRING`, `TRUE`, `FALSE`) e identificadores (`ID`).
   - Descarta comentarios de línea (`//`), comentarios de bloque (`/* ... */`) y espacios en blanco (`WS`) mediante la directiva `-> skip`.

2. **Analizador Sintáctico (`MiniRParser`):**
   - Aplica las reglas gramaticales libres de contexto (CFG) para validar la estructura del lenguaje.
   - Resuelve la estructura de sentencias principales (`loadStmt`, `assignStmt`, `transformStmt`, `plotStmt`).
   - Modela las transformaciones encadenadas mediante bloques delimitados por dos puntos (`:`), permitiendo una sintaxis limpia sin sobrecarga visual.
   - Aplica precedencia estricta de operadores en las expresiones mediante ordenamiento de alternativas (operadores unarios > multiplicativos > aditivos > relacionales > lógicos).

3. **Manejador de Errores Léxicos y Sintácticos (`CustomErrorListener`):**
   - Desacopla la detención abrupta de ANTLR mediante listeners personalizados en `main.py` conectados tanto a `MiniRLexer` como a `MiniRParser`.
   - Captura y acumula errores léxicos y sintácticos por separado con número de línea, columna y mensaje para reportarlos ordenadamente al usuario.

4. **Construcción del AST Propio (`ASTBuilder` y `ast_nodes.py`):**
   - Transforma el Parse Tree de ANTLR4 en un Árbol de Sintaxis Abstracta inmutable (`@dataclass(frozen=True)`), desacoplando las fases semántica y de generación de código del parser.

---

### 2.2. Middle-end: Analizador Semántico y Tabla de Símbolos
El núcleo de validación preventiva de Mini-R se ejecuta en `src/seman_visitor.py` y `src/symbol_table.py`:

```mermaid
classDiagram
    class Symbol {
        +str name
        +str type_
        +Set~str~ columns
        +str source
        +Any value
        +is_dataset() bool
        +is_scalar() bool
    }

    class SymbolTable {
        +Dict~str, Symbol~ symbols
        +declare(name, type_, columns, source, value) Symbol
        +lookup(name) Symbol
        +exists(name) bool
        +assign(name, value)
        +show() List
    }

    class SemanVisitor {
        +SymbolTable table
        +List~dict~ errors
        +str current_dataset_name
        +Set~str~ current_columns
        +Set~str~ current_group_cols
        +visitProgram(ctx)
        +visitLoadStmt(ctx)
        +visitAssignStmt(ctx)
        +visitTransformStmt(ctx)
        +visitSelectOp(ctx)
        +visitFilterOp(ctx)
        +visitAddOp(ctx)
        +visitGroupbyOp(ctx)
        +visitSummarizeOp(ctx)
        +visitSortOp(ctx)
        +visitPlotStmt(ctx)
        +validate_expression(expr_ctx, in_dataset)
        +check_division_by_zero(ctx)
        +check_column(node, col_name)
    }

    SemanVisitor --> SymbolTable : gestiona
    SymbolTable o-- Symbol : almacena
```

#### Funcionalidades Clave del Middle-end:
1. **Patrón Visitor:** Recorre el Parse Tree de forma estructurada sin modificar la representación sintáctica.
2. **Contexto Activo de Transformación:**
   - Durante un bloque `resumen = ventas: ...`, el visitor almacena el `current_dataset_name` y el conjunto mutable `current_columns`.
   - A medida que se ejecutan operaciones como `add(nueva_col = ...)`, la nueva columna se añade al esquema activo para que operaciones posteriores en la misma cadena puedan utilizarla.
   - En operaciones como `select(...)` o `summarize(...)`, el esquema se recalcula según las proyecciones o agrupaciones especificadas.
3. **Inspección de Esquemas Externos:**
   - Al procesar `ventas = read("data/ventas.csv")`, el compilador lee la primera fila del CSV en tiempo de compilación para inferir el conjunto real de columnas disponibles.
4. **Validación de Errores Semánticos (7 errores cubiertos):**
   - **E1:** Uso de datasets no declarados.
   - **E2:** Referencia a variables escalares no declaradas.
   - **E3:** Invocación de columnas inexistentes en el esquema activo.
   - **E4:** Intentar transformar variables que no son datasets.
   - **E5:** Redefinición o conflicto incompatible de tipos (ej: pisar un dataset con un escalar).
   - **E6:** Tipo de gráfico no soportado o falta de propiedades dimensionales obligatorias (`x`, `y`).
   - **E7:** Detección estática de divisiones por cero en expresiones constantes.

---

### 2.3. Back-end (Generación de IR y Código Destino)
La arquitectura desacopla el análisis de la síntesis de código en dos subfases implementadas en [`src/ir.py`](../src/ir.py), [`src/ir_generator.py`](../src/ir_generator.py) y [`src/code_generator.py`](../src/code_generator.py):
- **Representación Intermedia (`IRGeneratorVisitor` -> `IRProgram`):** Traduce el AST validado a instrucciones de tres direcciones orientadas a pipelines de datos (`LOAD_CSV`, `COPY`, `COL`, `BINOP`, `UNOP`, `DROPNA`, `FILTER`, `ADD_COL`, `SELECT`, `GROUPBY`, `SUMMARIZE`, `SORT`, `PLOT`) usando temporales `t0, t1, ...`, con soporte para exportación a cuádruplos (`to_quadruples()`), triples (`to_triples()`) y archivos `.ir`.
- **Generación de Código Destino (`PythonCodeGenerator`):** Traduce el `IRProgram` a scripts ejecutables en Python utilizando `pandas` para el procesamiento tabular y `matplotlib` para la exportación de gráficos `.png` en `output/plots/`.

---

## 3. Estructura Modular del Proyecto

```text
compilador/
├── grammar/
│   ├── MiniR.g4                   # Especificación léxica y sintáctica ANTLR4
│   └── .antlr/                    # Archivos auxiliares de la extensión del IDE
├── src/
│   ├── __init__.py                # Módulo Python principal
│   ├── ast_nodes.py               # Nodos inmutables (@dataclass) del AST propio
│   ├── ast_builder.py             # Constructor del AST desde Parse Tree
│   ├── seman_visitor.py           # Analizador semántico (Visitor sobre AST)
│   ├── symbol_table.py            # Estructura y gestión de la Tabla de Símbolos
│   ├── ir.py                      # Estructuras IRInstruction, IRProgram, cuádruplos y triples
│   ├── ir_generator.py            # Generador de código intermedio (AST -> IR)
│   ├── code_generator.py          # Generador de código Python (Pandas + Matplotlib)
│   └── generated/                 # Clases generadas automáticamente por ANTLR4
│       ├── MiniRLexer.py
│       ├── MiniRParser.py
│       ├── MiniRVisitor.py
│       └── MiniRListener.py
├── data/
│   └── ventas.csv                 # Dataset real de prueba para validación de esquemas
├── examples/                      # Batería de pruebas formales (.mr)
│   ├── 01_bar.mr                  # Caso válido: Carga, agregación y gráfico de barras
│   ├── 02_scatter_line.mr         # Caso válido: Filtros, dispersión y líneas
│   ├── 03_hist_pie.mr             # Caso válido: Histogramas y pie charts
│   ├── 04_error_columna.mr        # Caso error: Columna inexistente
│   ├── 05_error_dataset.mr        # Caso error: Dataset no declarado
│   ├── 06_error_variable_no_declarada.mr # Caso error: Variable escalar no declarada
│   ├── 07_error_tipo_invalid.mr   # Caso error: Transformar variable escalar
│   ├── 08_error_tipo_grafico.mr   # Caso error: Tipo de gráfico desconocido
│   ├── 09_error_redefinicion.mr   # Caso error: Redefinición incompatible
│   ├── 10_error_propiedad_plot.mr # Caso error: Propiedad obligatoria faltante en plot
│   └── 11_error_division_cero.mr  # Caso error: División estática por cero
├── tests/
│   └── test_compiler.py           # Suite unittest end-to-end y casos de error
├── docs/
│   └── arquitectura_compilador.md # Este documento de diseño y arquitectura
├── main.py                        # Driver CLI principal del compilador
├── test_grammar.py                # Script de prueba sintáctica y árboles de derivación
├── requirements.txt               # Dependencias del entorno Python
└── README.md                      # Documentación general del repositorio
```

---

## 4. Flujo de Ejecución del Driver Principal (`main.py`)

El flujo de control del compilador se orquesta mediante el siguiente algoritmo:

1. **Entrada:** Recibe la ruta de un archivo `.mr` por línea de comandos (o procesa el directorio `examples/` por defecto), además de las banderas opcionales `--out-dir`, `--show-ir` y `--run`.
2. **Lectura:** Carga el código fuente en memoria como un `InputStream`.
3. **Tokenización:** El `MiniRLexer` emite el `CommonTokenStream`.
4. **Parseo:** El `MiniRParser` construye el árbol `program`. Si se registran errores sintácticos mediante `CustomSyntaxErrorListener`, se detiene la ejecución y se reportan con código de salida erróneo.
5. **Pase Semántico:** Se instancia `SemanVisitor(base_path=".")` y se ejecuta `visitor.visit(tree)`.
   - Si `visitor.errors` contiene elementos, se imprime cada error semántico con formato `Línea:Columna -> Mensaje` y finaliza el análisis de ese archivo.
   - Si no hay errores, se visualiza el estado final de la `SymbolTable`.
6. **Generación de IR y Código Python:** `IRGeneratorVisitor` genera el archivo `<nombre>.ir` y `PythonCodeGenerator` emite `<nombre>.py` dentro de `output/`. Si se indica `--run`, ejecuta el script Python resultante para producir los gráficos en `output/plots/`.
