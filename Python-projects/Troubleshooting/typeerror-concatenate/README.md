# Python: TypeError: can only concatenate str (not "int") to str

Each subfolder has a `bug.py` that raises the error and a `fixed.py` with the fix. Run any file with `python bug.py` from inside its folder (the examples `input-is-text` and `other-direction` ask you to type a number). Tested on Python 3.11, 3.12 and 3.14: every `bug.py` fails with the message shown and every `fixed.py` runs cleanly.

| Folder | Cause | Fix |
|---|---|---|
| [`input-is-text`](./input-is-text/) | `input()` returns text, so `age + 1` joins text and a number | `int(input(...))` |
| [`number-in-message`](./number-in-message/) | `"You have " + items + " items"` with `items = 3` | An f-string: `f"You have {items} items"` |
| [`len-in-message`](./len-in-message/) | `"There are " + len(names)` (`len()` returns a number) | `print("There are", len(names), "names.")` |
| [`string-built-in-loop`](./string-built-in-loop/) | `line = line + i + " "` inside a loop | `str(i)` before joining |
| [`csv-values-are-text`](./csv-values-are-text/) | a piece of `split(",")` is text, and `price + 0.50` fails | `float(row[1])` once, right after reading |
| [`other-direction`](./other-direction/) | `total += input(...)` gives `unsupported operand type(s) for +=: 'int' and 'str'` | `int(input(...))` |
| [`list-plus-int`](./list-plus-int/) | `scores + 70` gives `can only concatenate list (not "int") to list` | `scores.append(70)` |
| [`function-returns-none`](./function-returns-none/) | a function that prints but has no `return`, so `"Result: " + greet(...)` joins text and `None` | `return` the text |

Blog post: [TypeError: Can Only Concatenate str (Not "int") to str (Fix)](https://blog.emreguzel.ca/2026/12/03/typeerror-can-only-concatenate-str-not-int-to-str-fix/)
