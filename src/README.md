# src

Source code of the system. Everything is in the Python package `defect_detection`.

| Module | What it does | Task |
| --- | --- | --- |
| `java_parser.py` | Parses Java code with tree-sitter and finds every method and constructor: class, name, parameter types, first and last line. Also finds the method that contains a given line (needed to label the methods changed by a bug fix). Files with syntax errors are still parsed. | DIP-22 |
| `metrics.py` | Computes 15 code metrics for one method: lines of code, parameters, statements, cyclomatic complexity, nesting depth, loops, method calls, object creations, local variables, returns, throws, try and catch blocks, `null` literals and `null` checks. | DIP-23 |
| `scan.py` | Command line tool: writes one CSV row per method with its metrics. | DIP-23 |

Feature extraction, rule checks, the model and the web application will be added in the next stages (see `docs/project-plan.md`).

## Example

```
python -m defect_detection.scan path/to/java/project --output methods.csv
```

On Apache Commons Lang (241 files, 4,609 methods) the scan takes about one second.
