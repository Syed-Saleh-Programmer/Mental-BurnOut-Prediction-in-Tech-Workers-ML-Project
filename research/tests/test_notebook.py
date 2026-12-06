"""The delivered Colab notebook embeds the reviewed implementation."""
import ast
import base64
import hashlib
import json

import nbformat

from research.build_notebook import ROOT, TARGET, notebook


def test_colab_notebook_is_valid_and_matches_sources():
    actual = nbformat.read(TARGET, as_version=4)
    nbformat.validate(actual)
    assert json.loads(TARGET.read_text(encoding="utf-8")) == notebook()
    assert all(not cell.get("outputs") for cell in actual.cells if cell.cell_type == "code")


def test_embedded_sources_are_exact_and_all_python_cells_compile():
    document = notebook()
    embedded = next(cell["source"] for cell in document["cells"]
                    if cell["cell_type"] == "code" and "SOURCE_SHA256 =" in cell["source"])
    parsed = ast.parse(embedded)
    digest = next(node.value.value for node in parsed.body if isinstance(node, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "SOURCE_SHA256" for t in node.targets))
    decoded_call = next(node.value for node in parsed.body if isinstance(node, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == "_payload" for t in node.targets))
    blob = decoded_call.args[0].value
    payload = base64.b64decode(blob)
    assert hashlib.sha256(payload).hexdigest() == digest
    for relative, source in json.loads(payload).items():
        assert (ROOT / relative).read_text(encoding="utf-8") == source
        if relative.endswith(".py"):
            compile(source, relative, "exec")
    for number, cell in enumerate(document["cells"]):
        if cell["cell_type"] == "code" and not cell["source"].lstrip().startswith("%"):
            compile(cell["source"], f"cell-{number}", "exec")
