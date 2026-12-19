"""Every third-party module imported by the package must be a declared dependency, not just transitive."""
import ast
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
# import name -> distribution name, where they differ
DIST = {"browser_use": "browser-use", "pydantic_ai": "pydantic-ai-slim"}


def _imports():
    names = set()
    for f in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return {n for n in names if n not in sys.stdlib_module_names and n not in ("__future__", "humanless_browser_use")}


def test_direct_imports_are_declared():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    declared = {re.split(r"[<>=!~\[; ]", d, 1)[0].lower() for d in deps}
    missing = {n for n in _imports() if DIST.get(n, n).replace("_", "-") not in declared}
    assert not missing, f"imported but not declared in pyproject.toml: {sorted(missing)}"
