# Ejemplos y Salidas Ejecutadas — Compilador Mini-R

Este documento resume los programas de prueba del directorio [`examples/`](../examples/), qué características del lenguaje valida cada uno y los archivos generados en [`output/`](../output/) tras ejecutar `python main.py --run`.

---

## 1. Casos Válidos (Compilación y Ejecución End-to-End)

| Archivo Fuente | Qué hace brevemente | Salida IR y Python | Gráficos Generados (`output/plots/`) |
| :--- | :--- | :--- | :--- |
| **`01_bar.mr`** | Carga `ventas.csv`, filtra `total > 40`, agrupa por `cliente`, suma `total`, ordena descendente y grafica barras. | `01_bar.ir`, `01_bar.py` | `01_bar_1_bar.png` |
| **`02_scatter_line.mr`** | Carga `ventas.csv` y genera un gráfico de dispersión (`cantidad` vs `total`) y uno de líneas (`producto` vs `precio`). | `02_scatter_line.ir`, `02_scatter_line.py` | `02_scatter_line_1_scatter.png`, `02_scatter_line_2_line.png` |
| **`03_hist_pie.mr`** | Carga `ventas.csv` y genera un histograma de distribución de `total` y un gráfico circular de participación por `producto`. | `03_hist_pie.ir`, `03_hist_pie.py` | `03_hist_pie_1_hist.png`, `03_hist_pie_2_pie.png` |
| **`12_boxplot_igv.mr`** | Declara el escalar `igv = 1.18`, limpia nulos (`dropna`), calcula `total_igv = total * igv`, ordena y genera un `boxplot`. | `12_boxplot_igv.ir`, `12_boxplot_igv.py` | `12_boxplot_igv_1_boxplot.png` |
| **`13_select_sort.mr`** | Proyecta las columnas `producto`, `precio` y `cantidad` con `select()`, ordena ascendente por `precio` y grafica barras. | `13_select_sort.ir`, `13_select_sort.py` | `13_select_sort_1_bar.png` |
| **`14_estadisticas_producto.mr`** | Limpia nulos, agrupa por `producto` y calcula múltiples métricas (`mean`, `max`, `min`, `count`) en `summarize()`, graficando líneas. | `14_estadisticas_producto.ir`, `14_estadisticas_producto.py` | `14_estadisticas_producto_1_line.png` |
| **`15_filtro_compuesto.mr`** | Usa escalares (`umbral`, `factor_desc`), filtro lógico compuesto (`or`), añade `precio_desc` y genera gráficos `scatter` y `pie`. | `15_filtro_compuesto.ir`, `15_filtro_compuesto.py` | `15_filtro_compuesto_1_scatter.png`, `15_filtro_compuesto_2_pie.png` |

---

## 2. Errores Léxicos y Sintácticos (2 tipos — Capturados por `CustomErrorListener`)

El compilador separa y reporta ambos tipos de error antes de construir el AST, mediante listeners personalizados en [`main.py`](../main.py) (`lexical_listener` en `MiniRLexer` y `syntax_listener` en `MiniRParser`):

1. **Errores Léxicos:** Ocurren cuando el código fuente contiene caracteres o símbolos que no pertenecen al vocabulario definido en [`grammar/MiniR.g4`](../grammar/MiniR.g4) (por ejemplo: `ventas = @ "data/ventas.csv"`). Se reportan como `[!] Errores lexicos detectados: L<línea>:C<columna> -> ...` (validado en [`tests/test_compiler.py`](../tests/test_compiler.py) dentro de `test_lexical_and_syntax_error_capture`).
2. **Errores Sintácticos:** Ocurren cuando la secuencia de tokens incumple las reglas gramaticales (paréntesis sin cerrar, expresiones incompletas, tokens inesperados). Se reportan como `[!] Errores sintacticos detectados: L<línea>:C<columna> -> ...` (capturado en [`main.py`](../main.py) y [`test_grammar.py`](../test_grammar.py)).

---

## 3. Casos de Error Semántico (8 archivos de prueba en `examples/`)

Estos ejemplos validan que el analizador semántico ([`src/seman_visitor.py`](../src/seman_visitor.py)) detenga la compilación con línea y columna exactas sin generar `.ir` ni `.py`:

1. **[`examples/04_error_columna.mr`](../examples/04_error_columna.mr):** Referencia a una columna inexistente (`columna_falsa`) en `plot` (`L2:C34`).
2. **[`examples/05_error_dataset.mr`](../examples/05_error_dataset.mr):** Uso de un dataset no declarado (`dataset_inexistente`) en `plot` (`L1:C10`).
3. **[`examples/06_error_variable_no_declarada.mr`](../examples/06_error_variable_no_declarada.mr):** Uso de una variable escalar no declarada (`total_ventas`) en una asignación (`L2:C8`).
4. **[`examples/07_error_tipo_invalid.mr`](../examples/07_error_tipo_invalid.mr):** Intento de aplicar el operador de transformación `:` sobre una variable escalar (`limite`) (`L3:C11`).
5. **[`examples/08_error_tipo_grafico.mr`](../examples/08_error_tipo_grafico.mr):** Invocación de un tipo de gráfico no soportado (`grafico_radar`) (`L4:C5`).
6. **[`examples/09_error_redefinicion.mr`](../examples/09_error_redefinicion.mr):** Redefinición incompatible de un dataset (`ventas`) como variable escalar (`L4:C0`).
7. **[`examples/10_error_propiedad_plot.mr`](../examples/10_error_propiedad_plot.mr):** Omisión de la propiedad obligatoria `y` en un gráfico `scatter` (`L4:C5`).
8. **[`examples/11_error_division_cero.mr`](../examples/11_error_division_cero.mr):** Detección estática de división por cero (`/ 0`) en una expresión (`L5:C25`).
