# tests

Unit tests, run with pytest:

```
pytest
```

| File | What is tested |
| --- | --- |
| `test_java_parser.py` | Methods and constructors are found with the right class, parameters and lines; anonymous classes; modern Java (records, sealed interfaces, switch expressions, text blocks); files with syntax errors (NFR-08) |
| `test_metrics.py` | Metric values on sample methods, counted by hand (FR-03) |
| `test_scan.py` | The command line tool and its CSV output |

`data/` contains the sample Java files used by the tests.
