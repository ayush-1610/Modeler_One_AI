"""Every agent of a project takes its model with the company's record of where its files may go (the audit of 2026-11-28,
LLM-05 and J-03; plan 2026-11-28-one-journey P21).

`modeler_api.agent_jobs.chat_model` is the plain resolver: the console's setting and the chain, with no company's data
permissions. `project_model` applies them, and is what an agent's start and a project's page must use. A text search for
"agent_jobs.chat_model(" missed an import of the name, an alias and a `getattr`, and agent_jobs' own call in
`agents_status`, through which four project pages showed an agent "on" that its start then refused. This walks the API's
source instead:

- no module imports `chat_model` from `modeler_api.agent_jobs`, and none but agent_jobs names it as an attribute or
  through `getattr`;
- inside agent_jobs it is called only by `project_model` (which applies the permissions), `log_agents_status` (the
  server's own configuration, at its start) and `agents_status` on its path without a project (the admin console);
- every call of `agents_status` outside agent_jobs passes the project (`ws=`) or is the admin console's (`admin=True`).

The name stays public: the API's tests replace it to fake a model. This is a test of its own, not an entry in the locked
`boundaries.toml`.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.req("T-25")

API = Path(__file__).resolve().parents[2] / "services" / "api" / "src" / "modeler_api"
SEAM = "agent_jobs.py"
NAME = "chat_model"
#: the functions of agent_jobs that may call the plain resolver (see the module's docstring)
CALLERS = ("project_model", "log_agents_status", "agents_status")


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _keywords(call: ast.Call) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in call.keywords if k.arg}


def outside_the_seam(source: str) -> list[str]:
    """What a module other than agent_jobs does with `chat_model` or `agents_status` that it may not."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("agent_jobs") \
                and any(a.name in (NAME, "*") for a in node.names):
            found.append(f"line {node.lineno}: imports {NAME} from agent_jobs")
        elif isinstance(node, ast.Attribute) and node.attr == NAME:
            found.append(f"line {node.lineno}: reads .{NAME}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" \
                and any(isinstance(a, ast.Constant) and a.value == NAME for a in node.args):
            found.append(f"line {node.lineno}: getattr(…, {NAME!r})")
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "agents_status":
            kw = _keywords(node)
            admin = isinstance(kw.get("admin"), ast.Constant) and kw["admin"].value is True
            if "ws" not in kw and not admin:
                found.append(f"line {node.lineno}: agents_status without the project (ws=) or admin=True")
    return sorted(found, key=lambda said: int(said.split(":")[0].removeprefix("line ")))


def inside_the_seam(source: str) -> list[str]:
    """Calls of `chat_model` in agent_jobs outside the functions allowed to make them; in `agents_status`, only on its
    path without a project (the orelse of a test on `ws`)."""
    tree = ast.parse(source)
    parents = _parents(tree)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == NAME):
            continue
        chain, at = [], node
        while at in parents:
            at = parents[at]
            chain.append(at)
        function = next((p for p in chain if isinstance(p, ast.FunctionDef)), None)
        if function is None or function.name not in CALLERS:
            found.append(f"line {node.lineno}: {NAME}() in {function.name if function else 'the module'}")
        elif function.name == "agents_status":
            branch = [(p, c) for c, p in zip([node, *chain], chain, strict=False) if isinstance(p, ast.IfExp | ast.If)]
            unscoped = any(c in (p.orelse if isinstance(p.orelse, list) else [p.orelse]) and "ws" in ast.unparse(p.test)
                           for p, c in branch)
            if not unscoped:
                found.append(f"line {node.lineno}: {NAME}() in agents_status with a project given")
    return found


def test_no_module_takes_an_agents_model_without_the_companys_record():
    found = {}
    for path in sorted(API.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        problems = inside_the_seam(source) if path.name == SEAM else outside_the_seam(source)
        if problems:
            found[str(path.relative_to(API))] = problems
    assert not found, ("these take an agent's model with no company's record (use agent_jobs.project_model, or pass "
                       f"ws= to agents_status): {found}")


def test_the_check_catches_an_import_an_alias_a_getattr_and_a_status_without_the_project():
    caught = outside_the_seam("from modeler_api.agent_jobs import chat_model\n"
                              "from modeler_api import agent_jobs as aj\n"
                              "model = aj.chat_model('A2')\n"
                              "other = getattr(aj, 'chat_model')('A5')\n"
                              "page = aj.agents_status('A4')\n"
                              "fine = aj.agents_status('A4', ws=ws), aj.agents_status(admin=True)\n")
    assert [c.split(":")[0] for c in caught] == ["line 1", "line 3", "line 4", "line 5"]
    assert inside_the_seam("def planning(ws):\n    return chat_model('A5')\n") == ["line 2: chat_model() in planning"]
    assert inside_the_seam("def agents_status(agent=None, ws=None):\n    return chat_model(agent)\n") == [
        "line 2: chat_model() in agents_status with a project given"]
    assert inside_the_seam("def agents_status(agent=None, ws=None):\n"
                           "    return project_model(agent, ws) if ws is not None else chat_model(agent)\n") == []
