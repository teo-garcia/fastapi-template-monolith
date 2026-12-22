"""Keep application diagnostics on the configured logger, including CLI fallback paths."""

import ast
from pathlib import Path


def raw_calls(source: str) -> list[int]:
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        target = ast.unparse(node.func)
        if target in {"print", "builtins.print", "pprint", "pprint.pprint", "os.write"} or f".{target}".endswith(
            (".stdout.write", ".stderr.write", ".stdout.writelines", ".stderr.writelines")
        ):
            lines.append(node.lineno)
    return lines


def test_output_guard() -> None:
    assert raw_calls("print('x')\nsys.stderr.write('x')\nself.stdout.write('x')") == [1, 2, 3]
    for path in (Path(__file__).parents[1] / "app").rglob("*.py"):
        assert not raw_calls(path.read_text()), path
