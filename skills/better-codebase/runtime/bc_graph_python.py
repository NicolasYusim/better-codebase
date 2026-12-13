"""Resolve Python source structure without importing or executing the reviewed package."""
from __future__ import annotations

import ast
import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Scope:
    id: str
    path: str
    module: str
    kind: str
    parent: Scope | None = None
    bindings: dict = field(default_factory=lambda: defaultdict(set))
    exports: set = field(default_factory=set)
    wildcard: bool = False


class PythonGraph:
    def __init__(self, roots):
        self.roots = {Path(p).parts for p in ("src", *roots)}
        self.trees = []
        self.nodes = {}
        self.scopes = {}
        self.modules = defaultdict(set)
        self.explicit_modules = set()
        self.named_issues = set()
        self.edges = []
        self.pending = []
        self.diagnostics = []
        self.inputs = []
        self.omitted_scopes = defaultdict(list)

    def node(self, preferred, label, kind, path, line):
        key = re.sub(r"[\W_]+", "_", preferred).strip("_") or "module"
        if key in self.nodes:
            # Invalid identifiers in paths, duplicate defs and nested packages can
            # produce the same display slug. Keep each declaration addressable.
            suffix = hashlib.sha256(f"{kind}\0{path}\0{line}\0{preferred}".encode()).hexdigest()[:16]
            key += ":" + suffix
        self.nodes[key] = dict(id=key, label=label, kind=kind, path=path, line=line)
        return key

    def edge(self, scope, target, relation, line, syntax=False, resolution="resolved", column=None):
        ev = dict(path=scope.path, line=line)
        if column is not None:
            ev["column"] = column + 1
        self.edges.append(dict(source=scope.id, target=target, relation=relation,
                               origin="syntax" if syntax else "static_resolution",
                               resolution=resolution, evidence=ev))

    def add_file(self, root, path):
        parts = list(Path(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        module = ".".join(parts)
        key = self.node(path.rsplit(".", 1)[0], Path(path).name, "file", path, 1)
        scope = Scope(key, path, module, "file")
        self.scopes[key] = scope
        self.modules[module].add(key)
        for prefix in self.roots:
            if tuple(parts[:len(prefix)]) == prefix and len(parts) > len(prefix):
                self.modules[".".join(parts[len(prefix):])].add(key)
        try:
            tree = ast.parse((root / path).read_bytes(), filename=path)
        except (SyntaxError, ValueError, RecursionError) as exc:
            scope.wildcard = True  # The module exists but its bindings could not be indexed.
            self.diagnostics.append(f"Python parse failure in {path}:{getattr(exc, 'lineno', None) or '?'}: {exc}")
            return
        self.inputs.append(path)
        self.trees.append((scope, tree))

    def named_targets(self, module, name, attrs, seen):
        qualified = f"{module}.{name}"
        owners = self.modules.get(module, ())
        if len(owners) == 1:
            scope = self.scopes[next(iter(owners))]
            bindings = scope.bindings.get(name, ())
            if len(bindings) == 1 and not scope.wildcard:
                target = next(iter(bindings))
                competing_load = qualified in self.explicit_modules and qualified in self.modules
                if not competing_load or target == ("module", qualified):
                    resolved = self.targets(target, (), seen)
                    if resolved:
                        return set().union(*(self.targets(("node", key), attrs, seen) for key in resolved))
            if bindings or scope.wildcard or "__getattr__" in scope.bindings:
                self.named_issues.add(f"Named import {qualified}: package or module binding is ambiguous, "
                                      "dynamic or unresolved; inspect declarations and submodule load order.")
                return set()
        elif owners:
            self.uncertain = True
            self.named_issues.add(f"Named import {qualified}: more than one local module matches {module}.")
            return set().union(*(self.targets(("node", k), (name, *attrs), seen) for k in owners))
        # No indexed attribute. A namespace package need not have an __init__.py.
        return self.targets(("module", qualified), attrs, seen)

    def targets(self, binding, attrs=(), seen=frozenset()):
        """Follow only locally indexed modules, declarations and explicit imports."""
        state = (binding, tuple(attrs))
        if state in seen or len(seen) >= 24:
            return set()
        seen = seen | {state}
        kind, value = binding
        if kind == "alternatives":
            self.uncertain = True
            return set().union(*(self.targets(choice, attrs, seen) for choice in value))
        if kind == "module":
            # Prefer the package binding for a plain package import. An explicit
            # submodule load can replace it, so keep that case conservative.
            if attrs and self.modules.get(value):
                child = f"{value}.{attrs[0]}"
                owners = self.modules[value]
                if child not in self.explicit_modules and any(
                        attrs[0] in self.scopes[k].bindings or self.scopes[k].wildcard
                        or "__getattr__" in self.scopes[k].bindings for k in owners):
                    return self.named_targets(value, attrs[0], attrs[1:], seen)
            # Namespace packages may lack an initializer.
            for size in range(len(attrs), -1, -1):
                module = ".".join([value, *attrs[:size]])
                if self.modules.get(module):
                    if len(self.modules[module]) > 1:
                        self.uncertain = True
                        self.named_issues.add(f"Multiple Python import roots match {module}. Check import order.")
                    return set().union(*(self.targets(("node", k), attrs[size:], seen)
                                         for k in self.modules[module]))
        if kind == "export":
            module, name = value
            return self.named_targets(module, name, attrs, seen)
        if kind == "node":
            if not attrs:
                return {value}
            if self.scopes[value].kind in ("file", "class") and not self.scopes[value].wildcard:
                bindings = self.scopes[value].bindings.get(attrs[0], ())
                if ("unknown", "") not in bindings:
                    return set().union(*(self.targets(b, attrs[1:], seen) for b in bindings))
        return set()

    def lookup(self, scope, parts):
        while scope:
            if scope.wildcard:
                return set()
            if parts[0] in scope.bindings:
                entries = scope.bindings[parts[0]]
                if ("unknown", "") in entries:
                    return set()
                return set().union(*(self.targets(b, parts[1:]) for b in entries))
            scope = scope.parent
            # Function closures resolve enclosing function scopes and the module.
            # Python class namespaces are not lexical method scopes.
            while scope and scope.kind == "class":
                scope = scope.parent
        return set()

    def finish(self):
        # Index imports only after all potential entry points and aliases are known.
        for scope, tree in self.trees:
            Index(self, scope).visit(tree)
        self.trees.clear()
        for scope, relation, args, line, column in self.pending:
            self.uncertain = False
            if relation in ("calls", "references"):
                targets = self.lookup(scope, args) if args else set()
                if relation == "calls":
                    targets = {key for key in targets if self.nodes[key]["kind"] in ("class", "function")}
                text = ".".join(args) or "<dynamic expression>"
            else:
                targets = self.targets(args)
                display = args[1][0] if args[0] == "alternatives" else args
                text = ".".join(display[1]) if display[0] == "export" else display[1]
            if not targets:
                if relation == "references":
                    continue
                key = f"py:unresolved:{scope.id}:{relation}:{text}"
                self.nodes.setdefault(key, dict(id=key, label=text, kind="unresolved", path=None, line=None))
                self.edge(scope, key, relation, line, resolution="unresolved", column=column)
                continue
            resolution = "possible" if self.uncertain or relation == "calls" or len(targets) > 1 else "resolved"
            for target in sorted(targets):
                self.edge(scope, target, relation, line, resolution=resolution, column=column)
        self.diagnostics.extend(sorted(self.named_issues))
        for path, places in self.omitted_scopes.items():
            self.diagnostics.append(f"Python skipped {len(places)} transient expression scope(s) in {path}, "
                                    f"first at line {places[0]}.")
        return dict(nodes=list(self.nodes.values()), edges=self.edges, inputs=self.inputs,
                    diagnostics=self.diagnostics)


def dotted(expr):
    parts = []
    while isinstance(expr, ast.Attribute):
        parts.append(expr.attr)
        expr = expr.value
    return tuple([expr.id, *reversed(parts)]) if isinstance(expr, ast.Name) else ()


class Index(ast.NodeVisitor):
    def __init__(self, graph, scope):
        self.g = graph
        self.scope = scope
        self.conditional = False

    def bind(self, name, binding):
        entries = self.scope.bindings[name]
        entries.add(binding)
        if self.conditional:
            entries.add(("unknown", ""))

    def visit_conditional(self, node):
        outer = self.conditional
        self.conditional = True
        self.generic_visit(node)
        self.conditional = outer

    visit_If = visit_For = visit_AsyncFor = visit_While = visit_conditional
    visit_Try = visit_TryStar = visit_Match = visit_conditional

    def record_module_load(self, module):
        parts = module.split(".")
        for size in range(2, len(parts) + 1):
            self.g.explicit_modules.add(".".join(parts[:size]))

    def pending(self, expr, relation, args):
        self.g.pending.append((self.scope, relation, args, expr.lineno, expr.col_offset))

    def visit_Module(self, node):
        # __all__ can appear after its imported names.
        for item in node.body:
            if (isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__"
                                                     for t in item.targets)
                    and isinstance(item.value, (ast.List, ast.Tuple))):
                self.scope.exports.update(s.value for s in item.value.elts
                                          if isinstance(s, ast.Constant) and isinstance(s.value, str))
        self.generic_visit(node)

    def visit_definition(self, node):
        cls = isinstance(node, ast.ClassDef)
        kind = "class" if cls else "function"
        key = self.g.node(self.scope.id + "_" + node.name, node.name + ("" if cls else "()"),
                          kind, self.scope.path, node.lineno)
        self.g.edge(self.scope, key, "contains", node.lineno, syntax=True)
        self.bind(node.name, ("node", key))
        sub = Scope(key, self.scope.path, self.scope.module, kind, self.scope)
        self.g.scopes[key] = sub
        outer = node.decorator_list.copy()
        if cls:
            outer += node.bases + node.keywords
        else:
            args = node.args
            for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
                if arg:
                    sub.bindings[arg.arg].add(("unknown", ""))
            outer += args.defaults + [d for d in args.kw_defaults if d is not None]
        for item in outer:
            self.visit(item)
        inner = Index(self.g, sub)
        for item in node.body:
            inner.visit(item)

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_definition

    def import_binding(self, module, name=None, *, relative=False):
        def binding(path):
            return ("module", path) if name is None else ("export", (path, name))

        # Running a nested script directly adds its directory to sys.path.
        # A module launch may instead use a different file with the same name.
        parent = Path(self.scope.path).parent.parts
        sibling = ".".join((*parent, module))
        if (not relative and parent and self.g.modules.get(sibling)
                and self.g.modules[sibling] != self.g.modules.get(module)):
            self.g.named_issues.add(f"Python import {module} in {self.scope.path} depends on the entry point. "
                                    "Check the script directory and import roots.")
            return ("alternatives", (binding(module), binding(sibling)))
        return binding(module)

    def visit_Import(self, node):
        for alias in node.names:
            local = alias.asname or alias.name.split(".")[0]
            self.record_module_load(alias.name)
            imported = self.import_binding(alias.name)
            bound = imported
            if not alias.asname and "." in alias.name:
                # A bare dotted import binds its first component, including when
                # that component is a namespace package without an initializer.
                bound = self.import_binding(local)
                if imported[0] == "alternatives":
                    suffix = alias.name[len(local):]
                    bound = ("alternatives", tuple(("module", path.removesuffix(suffix))
                                                   for _, path in imported[1]))
            self.bind(local, bound)
            self.pending(node, "imports", imported)

    def visit_ImportFrom(self, node):
        module = node.module or ""
        if node.level:
            package = self.scope.module.split(".")
            if Path(self.scope.path).stem != "__init__":
                package.pop()
            if node.level > len(package):
                module = "<beyond-package-root>"
            else:
                package = package[:len(package) - node.level + 1]
                module = ".".join([*package, *([module] if module else [])])
        self.record_module_load(module)
        self.pending(node, "imports_from", self.import_binding(module, relative=node.level))
        for alias in node.names:
            if alias.name == "*":
                self.scope.wildcard = True
                self.g.diagnostics.append(f"Wildcard import at {self.scope.path}:{node.lineno}; inspect its exports.")
                continue
            binding = self.import_binding(module, alias.name, relative=node.level)
            local = alias.asname or alias.name
            if (self.scope.kind == "file" and module == self.scope.module and local == alias.name and
                    Path(self.scope.path).stem == "__init__" and local not in self.scope.bindings):
                # 'from . import child' in the package initializer introduces its own binding.
                binding = ("module", f"{module}.{local}")
            self.bind(local, binding)
            self.pending(node, "imports", binding)
            if self.scope.kind == "file" and (local in self.scope.exports or
                    (Path(self.scope.path).stem == "__init__" and not local.startswith("_"))):
                self.pending(node, "re_exports", binding)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.scope.bindings[node.id].add(("unknown", ""))
        elif isinstance(node.ctx, ast.Load):
            self.pending(node, "references", (node.id,))

    def visit_Attribute(self, node):
        if dotted(node):
            self.pending(node, "references", dotted(node))
        else:
            self.generic_visit(node)

    def visit_Call(self, node):
        self.pending(node, "calls", dotted(node.func))
        if not dotted(node.func):
            self.visit(node.func)
        for expr in (*node.args, *node.keywords):
            self.visit(expr)

    def visit_Global(self, node):
        for name in node.names:
            self.scope.bindings[name].add(("unknown", ""))

    visit_Nonlocal = visit_Global

    def visit_ExceptHandler(self, node):
        if node.name:
            self.scope.bindings[node.name].add(("unknown", ""))
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.scope.bindings[node.name].add(("unknown", ""))
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.scope.bindings[node.rest].add(("unknown", ""))
        self.generic_visit(node)

    def visit_Lambda(self, node):
        # Deliberately omit constructs with their own transient binding scope.
        self.g.omitted_scopes[self.scope.path].append(node.lineno)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_Lambda


def extract(root, files, roots=()):
    graph = PythonGraph(roots)
    for path in sorted(files):
        graph.add_file(root, path)
    return graph.finish()
