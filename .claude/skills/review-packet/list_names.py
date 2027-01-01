"""List the files, classes, functions and methods a commit range removes, adds, moves or renames.

    .venv\\Scripts\\python .claude/skills/review-packet/list_names.py b96d1fb..e4abb18

It covers the `.py` files outside `tests/`, and only the names of the files inside it. It reads both ends of the range
from git, so uncommitted work isn't in it. Fields and constants are left out, except a field that holds a function.
A rename is a guess from how alike the two bodies are, so check each one in the code.
"""

import ast
import difflib
import re
import subprocess
import sys
from dataclasses import dataclass

RENAME_LIKENESS = 0.6
"""From 0 to 1: how alike two bodies are before a removed and a new name are shown as a possible rename."""
MIN_WORDS = 8
"""A shorter body is like too many others to say anything."""


@dataclass(frozen=True)
class Name:
    path: str
    name: str
    kind: str
    body: str

    @property
    def last(self) -> str:
        return self.name.rpartition(".")[2]

    def __str__(self) -> str:
        return f"{self.path}: {self.kind} {self.name}"


def run_git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], capture_output=True, check=True).stdout.decode("utf-8")


def is_union(node: ast.Assign) -> bool:
    """Whether it names a union without the `type` keyword, such as `LandingRequest = A | B`."""
    target, value = node.targets[0], node.value
    is_type_name = isinstance(target, ast.Name) and target.id.lstrip("_")[:1].isupper() and not target.id.isupper()
    return is_type_name and isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr)


def read_names(commit: str, path: str) -> dict[str, Name]:
    names: dict[str, Name] = {}

    def add(node: ast.stmt, name: str, kind: str) -> None:
        names[name] = Name(path, name, kind, ast.unparse(node))

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                add(node, prefix + node.name, "class")
                visit(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                add(node, prefix + node.name, "method" if prefix else "function")
            elif isinstance(node, ast.TypeAlias):
                add(node, prefix + node.name.id, "type alias")
            elif isinstance(node, ast.Assign) and is_union(node):
                add(node, prefix + ast.unparse(node.targets[0]), "type alias")
            elif prefix and isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if ast.unparse(node.annotation).startswith("Callable["):
                    add(node, prefix + node.target.id, "function field")

    visit(ast.parse(run_git("show", f"{commit}:{path}")).body, "")
    return names


def compute_likeness(old: Name, new: Name) -> float | None:
    """How alike the two bodies are, with each one's own name taken out. None if one is too short to tell."""
    old_words, new_words = (re.sub(rf"\b{re.escape(n.last)}\b", "", n.body).split() for n in (old, new))
    if min(len(old_words), len(new_words)) < MIN_WORDS:
        return None
    return difflib.SequenceMatcher(None, old_words, new_words, autojunk=False).ratio()


def describe(likeness: float | None) -> str:
    return "too short to compare" if likeness is None else f"{likeness:.0%} alike"


def print_section(title: str, lines: list[str]) -> None:
    print(f"\n{title}")
    print("\n".join(f"  {line}" for line in lines) or "  none")


def main() -> None:
    old_commit, separator, new_commit = sys.argv[1].partition("..")
    if not separator or not old_commit or not new_commit or new_commit.startswith("."):
        sys.exit("Give a range as <old commit>..<new commit>")

    files: dict[str, list[str]] = {"A": [], "D": [], "R": []}
    removed: list[Name] = []
    added: list[Name] = []
    changed_kind: list[str] = []
    for line in run_git("diff", "--name-status", "-M", "--no-ext-diff", old_commit, new_commit).splitlines():
        status, *paths = line.split("\t")
        if status[0] in files:
            files[status[0]].append(" -> ".join(paths))
        old_path, new_path = paths[0], paths[-1]
        if not new_path.endswith(".py") or new_path.startswith("tests/"):
            continue
        old_names = {} if status[0] == "A" else read_names(old_commit, old_path)
        new_names = {} if status[0] == "D" else read_names(new_commit, new_path)
        removed += [name for key, name in old_names.items() if key not in new_names]
        added += [name for key, name in new_names.items() if key not in old_names]
        changed_kind += [
            f"{new_path}: {key}, from {old_names[key].kind} to {name.kind}"
            for key, name in new_names.items()
            if key in old_names and old_names[key].kind != name.kind
        ]

    print_section("Files removed", files["D"])
    print_section("Files added", files["A"])
    print_section("Files moved or renamed", files["R"])
    print_section("Names removed", [str(name) for name in removed])
    print_section("Names added", [str(name) for name in added])
    print_section("Same name, another kind of thing", changed_kind)

    moves: list[str] = []
    renames: list[str] = []
    for old in removed:
        for new in added:
            likeness = compute_likeness(old, new)
            is_alike = likeness is not None and likeness >= RENAME_LIKENESS
            if old.last == new.last and (is_alike or old.name == new.name):
                moves.append(f"{old} -> {new} ({describe(likeness)})")
            elif old.last != new.last and is_alike:
                renames.append(f"{old} -> {new} ({describe(likeness)})")
    print_section("Same name, another place (moved?)", moves)
    print_section("Another name, a similar body (renamed?)", renames)


if __name__ == "__main__":
    main()
