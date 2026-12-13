"""Build and query a source-bound directed multigraph with local language parsers."""
from __future__ import annotations

from bisect import bisect_right
import hashlib
import importlib
import json
import re
import subprocess
import sys
from functools import partial
import tempfile
import tokenize
import time
from collections import defaultdict, deque
from pathlib import Path, PurePosixPath, PureWindowsPath

from bc_core import VERSION, atomic_text, external_dir, git, identity, safe_path

SCHEMA = 1
PRODUCER = "Better Codebase"
LIMITS = [
    "Structural candidates only. Dynamic calls, registrations, configuration and external consumers may be missing.",
    "Calls are potential bindings. Shadowed names, alias chains and overloads need source confirmation.",
    "A static test import, execution under coverage and an assertion of a requirement are separate observations.",
]
OPS = ("find", "dependencies", "callers", "references", "impact", "path")


def _rows(data, name):
    if not isinstance(data, dict) or not isinstance(data.get(name), list):
        raise ValueError(f"graph export needs a {name} array")
    items = data[name]
    if any(not isinstance(item, dict) for item in items):
        raise ValueError(f"malformed {name} records")
    return items


def _text(value, field):
    if not isinstance(value, str) or not value:
        raise ValueError(f"missing or invalid graph field {field}")
    return value


def bind(raw, snap, root, graph, producer, version):
    """Attach immutable source evidence to every directed relation and keep parallel rows."""
    nodes = _rows(raw, "nodes")
    edges = _rows(raw, "edges")
    by_path = defaultdict(list)
    for node in nodes:
        if node["path"] is not None and node["path"] not in snap["files"]:
            raise ValueError(f"{producer}: node outside snapshot")
    for edge in edges:
        ev = edge.get("evidence")
        if not isinstance(ev, dict) or ev.get("path") not in snap["files"]:
            raise ValueError(f"{producer}: relation outside snapshot")
        by_path[ev["path"]].append(edge)
    for path, relations in by_path.items():
        file = safe_path(root, path)
        if file.suffix in (".py", ".pyi"):
            with tokenize.open(file) as stream:
                lines = stream.read().splitlines()
        else:
            lines = file.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for edge in relations:
            ev = edge["evidence"]
            line = ev.get("line")
            if type(line) is not int or not 1 <= line <= len(lines):
                raise ValueError(f"{producer}: invalid evidence line for {path}")
            ev.update(location=ev.get("location") or f"L{line}", fingerprint=snap["files"][path],
                      snippet=lines[line - 1][:600])
            edge.update(schema_version=SCHEMA, snapshot=snap["id"], producer=producer, extractor_version=version)
    graph["nodes"].extend(nodes)
    graph["edges"].extend(edges)


def _cache_digest(graph):
    return identity({k: v for k, v in graph.items() if k not in ("metrics", "cache_digest")})


def _result_id(graph):
    # Ignore runtime timing and diagnostic wording. Preserve parallel edges.
    return identity([graph["graph_input_id"], graph["status"], graph["coverage"],
                     sorted(map(identity, graph["nodes"])), sorted(map(identity, graph["edges"]))])


def validate_graph(graph):
    if not isinstance(graph, dict) or graph.get("schema_version") != SCHEMA:
        raise ValueError("unsupported graph schema")
    snapshot = _text(graph.get("snapshot"), "snapshot")
    for field in ("producer", "extractor_version"):
        _text(graph.get(field), field)
    if not isinstance(graph.get("metrics"), dict):
        raise ValueError("invalid graph metrics")
    if graph.get("status") not in ("ready", "partial", "disabled", "unavailable"):
        raise ValueError("invalid graph status")
    for key in ("limitations", "changed"):
        if not isinstance(graph.get(key), list) or any(not isinstance(s, str) for s in graph[key]):
            raise ValueError(f"invalid graph {key}")
    ids = set()
    for n in _rows(graph, "nodes"):
        key = _text(n.get("id"), "node id")
        if key in ids:
            raise ValueError("duplicate graph node")
        ids.add(key)
        for field in ("label", "kind"):
            _text(n.get(field), field)
        if "path" not in n or (n["path"] is not None and not isinstance(n["path"], str)):
            raise ValueError("invalid node path")
        if "line" not in n or (n["line"] is not None and (type(n["line"]) is not int or n["line"] < 1)):
            raise ValueError("invalid node line")
    for e in _rows(graph, "edges"):
        if e.get("source") not in ids or e.get("target") not in ids or e.get("snapshot") != snapshot:
            raise ValueError("graph edge endpoint/snapshot mismatch")
        if e.get("origin") not in ("syntax", "static_resolution", "runtime_observation", "model_hypothesis"):
            raise ValueError("unknown edge origin")
        if e.get("resolution") not in ("resolved", "possible", "unresolved") or e.get("schema_version") != SCHEMA:
            raise ValueError("unknown edge resolution/schema")
        for field in ("relation", "producer", "extractor_version"):
            _text(e.get(field), field)
        ev = e.get("evidence")
        if not isinstance(ev, dict) or not re.fullmatch("[a-f0-9]{64}", str(ev.get("fingerprint"))):
            raise ValueError("invalid graph evidence")
        _text(ev.get("path"), "evidence path")
        if "location" not in ev or "snippet" not in ev or (ev["snippet"] is not None and not isinstance(ev["snippet"], str)):
            raise ValueError("invalid evidence location or snippet")
        if "line" not in ev or (ev["line"] is not None and (type(ev["line"]) is not int or ev["line"] < 1)):
            raise ValueError("invalid evidence line")
    if "graph_result_id" in graph and (graph["graph_result_id"] != graph.get("graph_id")
            or "graph_input_id" not in graph or "coverage" not in graph or graph["graph_id"] != _result_id(graph)):
        raise ValueError("graph result differs from its recorded identity")
    if "cache_digest" in graph and graph["cache_digest"] != _cache_digest(graph):
        raise ValueError("graph cache content changed")
    return graph


LANGUAGES = {
    "Python": ({".py", ".pyi"}, None),
    "JavaScript/TypeScript": ({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}, "bc_graph_js"),
    "Ruby": ({".rb"}, "bc_ruby"),
}


def python_extract(tree, paths, timeout, *, roots=()):
    manifest = tree.parent / "python-inputs.json"
    output = tree.parent / "python-rows.json"
    manifest.write_text(json.dumps(dict(paths=paths, roots=roots)), encoding="utf-8")
    worker = Path(__file__).resolve().with_name("graph_worker.py")
    result = subprocess.run([sys.executable, "-I", "-S", "-B", str(worker), str(tree), str(manifest), str(output)],
                            cwd=tree.parent, capture_output=True, timeout=timeout)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace")[-1000:] or "Python parser failed")
    return json.loads(output.read_text(encoding="utf-8"))


def cache_text(graph):
    return json.dumps(dict(graph, cache_digest=_cache_digest(graph)), ensure_ascii=True)


def build(repo, snap, output_dir=None, mode="auto", timeout=120, *, write_cache=True, python_roots=()):
    if mode not in ("auto", "off", "build", "refresh") or timeout <= 0:
        raise ValueError("invalid graph mode or timeout")
    roots = set()
    for raw in python_roots:
        path = PurePosixPath(raw.replace("\\", "/"))
        if (not raw.strip() or path.is_absolute() or PureWindowsPath(raw).drive or ".." in path.parts
                or not any(path in PurePosixPath(f).parents and f.endswith((".py", ".pyi")) for f in snap["files"])):
            raise ValueError("--python-root must name a repository-relative directory with indexed Python files")
        roots.add(path.as_posix())
    graph = dict(schema_version=SCHEMA, snapshot=snap["id"], status="disabled", nodes=[], edges=[],
                 changed=list(snap["changed"]), limitations=list(LIMITS), metrics={}, producer=PRODUCER,
                 python_roots=sorted(roots),
                 extractor_version=VERSION)
    if mode == "off":
        graph["limitations"].append("Graph disabled; use direct source inspection.")
        return graph
    if mode == "auto" and (not snap["files"] or len(snap["files"]) > 2000):
        graph["limitations"].append("Auto skipped an empty or large inventory; request an explicit build.")
        return graph
    repo = Path(repo).resolve()
    start = time.perf_counter()
    groups = {name: [] for name in LANGUAGES}
    unsupported = []
    for path in snap["files"]:
        suffix = Path(path).suffix.lower()
        for name, (extensions, _) in LANGUAGES.items():
            if suffix in extensions:
                groups[name].append(path)
                break
        else:
            unsupported.append(path)
    # A portable worktree snapshot can name its root relative to the replay.
    # Only a materialized commit needs a different Git root for the comparison.
    source_root = Path(snap["root"]).resolve() if snap.get("overlay") == "commit" else repo
    versions = {}
    parsers = {}
    diagnostics = []
    try:
        cache = external_dir(output_dir, snap["root"]) / "graph-cache.json" if output_dir else None
        for name, paths in groups.items():
            if not paths:
                continue
            module = LANGUAGES[name][1]
            if module is None:
                versions[name] = {"python": sys.version.split()[0], "extractor": VERSION, "available": True}
                parsers[name] = partial(python_extract, roots=graph["python_roots"])
            else:
                try:
                    backend = importlib.import_module(module)
                    versions[name] = backend.runtime_versions(timeout=timeout, source_root=source_root)
                    if versions[name].get("available") is True:
                        parsers[name] = partial(backend.extract, source_root=source_root)
                    else:
                        diagnostics.append(f"{name} parser unavailable: {versions[name]}")
                except (ImportError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
                    versions[name] = {"available": False}
                    diagnostics.append(f"{name} parser unavailable: {exc}")
        resources = ["bc_graph.py"]
        if "Python" in versions:
            resources.extend(["bc_graph_python.py", "graph_worker.py"])
        if "JavaScript/TypeScript" in versions:
            resources.extend(["bc_graph_js.py", "js_worker.cjs"])
        if "Ruby" in versions:
            resources.extend(["bc_ruby.py", "ruby_structure.rb"])
        packaged = Path(__file__).resolve().parent
        revision = identity({f: hashlib.sha256((packaged / f).read_bytes()).hexdigest()
                             for f in resources if (packaged / f).is_file()})
        input_id = identity([PRODUCER, snap["id"], SCHEMA, VERSION, revision, versions, graph["python_roots"]])
        graph.update(graph_input_id=input_id, engine_revision=revision, versions=versions)
        if mode == "auto" and cache and cache.is_file() and not cache.is_symlink():
            expected_producers = {f"{PRODUCER} {lang}" for lang in parsers}
            try:
                previous = validate_graph(json.loads(cache.read_text(encoding="utf-8")))
                if ("cache_digest" in previous and previous.get("graph_input_id") == input_id and previous.get("graph_result_id") and previous["snapshot"] == snap["id"]
                        and previous["producer"] == PRODUCER and previous.get("engine_revision") == revision
                        and previous.get("python_roots") == graph["python_roots"]
                        and previous.get("versions") == versions and previous["status"] in ("ready", "partial")
                        and previous.get("cacheable") and all(
                            e["producer"] in expected_producers
                            and e["evidence"]["fingerprint"] == snap["files"].get(e["evidence"]["path"])
                            for e in previous["edges"])):
                    previous.pop("cache_digest")
                    previous["metrics"] = {"mode": "cache", "seconds": time.perf_counter() - start}
                    return previous
            except (ValueError, OSError, TypeError, KeyError):
                pass

        with tempfile.TemporaryDirectory(prefix="better-codebase-graph-") as tmp:
            tree = Path(tmp).resolve() / "source"
            tree.mkdir()
            for name, fingerprint in snap["files"].items():
                path = safe_path(repo, name)
                dest = safe_path(tree, name)
                dest.parent.mkdir(exist_ok=True, parents=True)
                check = hashlib.sha256()
                with path.open("rb") as source, dest.open("xb") as copy:
                    for block in iter(lambda: source.read(1 << 20), b""):
                        check.update(block)
                        copy.write(block)
                if check.hexdigest() != fingerprint:
                    raise ValueError(f"source changed during graph capture: {name}")
            inputs = []
            failed = len(versions) != len(parsers)
            for name, parser in parsers.items():
                try:
                    raw = parser(tree, groups[name], timeout)
                    files = raw["inputs"]
                    notes = raw["diagnostics"]
                    if not isinstance(files, list) or not set(files) <= set(groups[name]):
                        raise ValueError("unexpected parser input paths")
                    if not isinstance(notes, list) or any(not isinstance(n, str) for n in notes):
                        raise ValueError("invalid parser diagnostics")
                    segment = dict(graph, nodes=[], edges=[])
                    bind(raw, snap, tree, segment, f"{PRODUCER} {name}", str(versions[name].get("extractor", VERSION)))
                    validate_graph(segment)
                    graph["nodes"].extend(segment["nodes"])
                    graph["edges"].extend(segment["edges"])
                    failed = failed or (not files and bool(notes))
                    inputs.extend(files)
                    diagnostics.extend(notes)
                except (ValueError, OSError, TypeError, KeyError, RecursionError, subprocess.TimeoutExpired) as exc:
                    failed = True
                    diagnostics.append(f"{name} extraction failed: {exc}")
            graph["coverage"] = dict(extracted_inputs=sorted(inputs), inventory_count=len(snap["files"]),
                                     inventory_only=sorted(unsupported),
                                     unparsed=sorted(set(snap["files"]) - set(inputs) - set(unsupported)))
            if unsupported:
                diagnostics.append(f"{len(unsupported)} inventory-only file(s); paths are listed in graph.coverage.")
            if not inputs:
                diagnostics.append("No supported source file was parsed. Use search and read the sources.")
            if snap.get("omitted"):
                diagnostics.append("Non-regular or unreadable files were excluded from the snapshot.")
            graph["limitations"].extend(diagnostics)
            graph["status"] = "unavailable" if failed and not inputs else "partial" if diagnostics else "ready"
            graph["changed_symbols"] = _changed_symbols(source_root, snap, graph)
            graph["cacheable"] = not failed
            # Keep the public graph_id spelling for existing clients.
            graph["graph_id"] = graph["graph_result_id"] = _result_id(graph)
            graph["metrics"] = {"mode": "full rebuild", "seconds": time.perf_counter() - start}
            validate_graph(graph)
            if cache and write_cache:
                atomic_text(cache, cache_text(graph))
    except (ValueError, OSError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        graph.pop("graph_id", None)
        graph.pop("graph_result_id", None)
        graph.update(status="unavailable", nodes=[], edges=[], cacheable=False)
        graph["limitations"].append(f"Graph unavailable ({exc}); use search and read sources.")
        graph["metrics"] = {"mode": "fallback", "seconds": time.perf_counter() - start}
    return graph


def _changed_symbols(root, snap, graph):
    """Rank declarations near changed lines. This is a hint, never an exclusion."""
    if not snap.get("base"):
        return []
    paths = set(snap["changed"])
    by_path = defaultdict(list)
    for node in graph["nodes"]:
        if node["path"] in paths and node["kind"] != "file" and node["line"]:
            by_path[node["path"]].append((node["line"], node["id"]))
    selected = set()
    revisions = [snap["base"]]
    if snap.get("overlay") == "commit":
        revisions.append(snap["head"])
    # Read only changed indexed paths in bounded batches. An unusual quoted
    # path can lose its ranking hint without losing any nodes or relationships.
    names = list(by_path)
    for offset in range(0, len(names), 32):
        literals = [":(literal)" + p for p in names[offset:offset + 32]]
        patch = git(root, "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff",
                    "--no-textconv", "--no-renames", "--unified=0", "--dst-prefix=b/",
                    *revisions, "--", *literals, optional=True)
        declarations = []
        for line in patch.splitlines():
            if line.startswith(b"diff --git "):
                declarations = []
            elif line.startswith(b"+++ b/") and not declarations:
                path = line[6:].rstrip(b"\t").decode(errors="surrogateescape")
                declarations = sorted(by_path.get(path, ()))
                positions = [n for n, _ in declarations]
            elif declarations and line.startswith(b"@@ "):
                hunk = re.match(rb"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
                if hunk:
                    start = int(hunk[1])
                    end = start + max(1, int(hunk[2] or 1)) - 1
                    first = max(0, bisect_right(positions, start) - 1)
                    selected.update(key for _, key in declarations[first:bisect_right(positions, end)])
    return sorted(selected)


def _impact_seeds(graph, nodes, seeds, limit):
    """Share the budget across paths and leave room for indexed consumers."""
    paths = {nodes[k]["path"] for k in seeds}
    incoming = defaultdict(dict)
    starts = set(seeds)
    for index, edge in enumerate(graph["edges"]):
        path = nodes[edge["source"]]["path"]
        if edge["target"] in starts and path and path not in paths:
            group = incoming[edge["target"]]
            if path not in group or (edge["relation"] == "calls" and graph["edges"][group[path]]["relation"] != "calls"):
                group[path] = index
    touched = set(graph.get("changed_symbols", []))
    called = {k for k, group in incoming.items() if any(graph["edges"][i]["relation"] == "calls"
                                                       for i in group.values())}
    # A touched helper may be reached through an unchanged public function in
    # the same file. Reserve its actual call edge before spending all seeds.
    via = {}
    for index, edge in enumerate(graph["edges"]):
        src, dst = edge["source"], edge["target"]
        if (dst in touched and dst not in incoming and src in called and edge["relation"] == "calls"
                and nodes[src]["path"] == nodes[dst]["path"]):
            via.setdefault(dst, (src, index))
    groups = defaultdict(deque)
    for key in sorted(seeds, key=lambda k: (k not in touched, k not in called, k not in via, k not in incoming)):
        groups[nodes[key]["path"]].append(key)
    # A large addition may leave every existing public entry point untouched.
    # Keep the first edited declaration, then make room for a caller's endpoint.
    for group in groups.values():
        if group[0] not in incoming:
            endpoint = next((k for k in group if k in incoming), None)
            if endpoint:
                group.remove(endpoint)
                group.insert(1, endpoint)
    pending = deque(groups.values())
    ordered = []
    bridges = []
    consumers = set()
    while pending and len(ordered) + min(limit // 2, len(consumers)) < limit:
        group = pending.popleft()
        key = group.popleft()
        ordered.append(key)
        consumers.update(incoming.get(key, ()))
        if key in via:
            endpoint, edge_id = via[key]
            if endpoint in group and len(ordered) + 1 + min(limit // 2, len(consumers) + 1) <= limit:
                group.remove(endpoint)
                ordered.append(endpoint)
                bridges.append(edge_id)
                consumers.update(incoming[endpoint])
        if group:
            pending.append(group)

    # Reserve one real edge per distinct consumer file before repeated call sites.
    # Rotate across starts so one widely used API cannot monopolize those slots.
    queues = deque(deque(incoming[k].items()) for k in ordered if k in incoming)
    first = {}
    while queues and len(first) + len(ordered) < limit:
        queue = queues.popleft()
        path, index = queue.popleft()
        first.setdefault(path, index)
        if queue:
            queues.append(queue)
    inventory = dict(changed_symbols=len(touched & starts),
                     direct_consumer_paths=len({p for group in incoming.values() for p in group}))
    return ordered, list(first.values()) + bridges, inventory


def query(graph, operation, term="", target=None, limit=40):
    """Return a bounded directed subgraph. Impact uses reverse traversal from diff paths."""
    if operation not in OPS or type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("unknown graph operation or limit outside 1–500")
    started = time.perf_counter()
    validate_graph(graph)
    nodes = {n["id"]: n for n in graph["nodes"]}
    issues = []
    depth = 4 if operation == "path" else 2 if operation == "impact" else int(operation != "find")
    budget = limit * 4
    answer = dict(operation=operation, status=graph["status"], snapshot=graph["snapshot"],
                  depth=depth, node_limit=limit, edge_limit=budget)
    picked, links = {}, []
    bounds_hit = set()
    def matching(value):
        if not isinstance(value, str) or not value:
            return []
        if value in nodes:
            return [value]
        exact = [k for k, n in nodes.items() if value == n["path"] or value == n["label"]]
        if exact or operation == "impact":
            return exact
        return [k for k, n in nodes.items()
                if value.casefold() in (n["label"] + " " + (n["path"] or "")).casefold()]

    if operation == "impact":
        paths = ([term] if isinstance(term, str) and term else term) or graph["changed"]
        unparsed = set(graph.get("coverage", {}).get("unparsed", []))
        seeds = []
        for path in dict.fromkeys(paths):
            matched = [k for k, n in nodes.items() if n["path"] == path]
            if term and not matched:
                matched = matching(path)
            if path in unparsed:
                issues.append(f"Changed path {path} could not be parsed; inspect it directly.")
            elif not matched:
                issues.append(f"No current node for {path}; inspect the base tree and search consumers.")
            seeds.extend(matched)
    else:
        seeds = matching(term)
    seeds = list(dict.fromkeys(seeds))
    if isinstance(term, str) and term and operation not in ("find", "impact") and len(seeds) > 1:
        if not all(nodes[k]["path"] == term for k in seeds):
            issues.append("Ambiguous source. Select a node ID before traversal.")
            seeds = []
    initial, priority = seeds[:limit], []
    if operation == "impact":
        initial, priority, answer["indexed_candidates"] = _impact_seeds(graph, nodes, seeds, limit)
    if len(seeds) > len(initial):
        bounds_hit.add("seeds")
    picked.update((k, None) for k in initial)
    if operation != "find" and picked:
        reverse = operation in ("callers", "references", "impact")
        adjacency = defaultdict(list)
        reserved = set(priority)
        for index, edge in enumerate(graph["edges"]):
            if index in reserved:
                continue
            if operation == "callers" and edge["relation"] not in ("calls", "indirect_call", "indirect_calls"):
                continue
            src, dst = edge["source"], edge["target"]
            if reverse:
                src, dst = dst, src
            adjacency[src].append((dst, index))
        if operation == "impact":
            # Traverse incoming cross-file edges before local containment and references.
            seed_paths = {nodes[k]["path"] for k in seeds}
            for key in initial:
                adjacency[key].sort(key=lambda pair: nodes[pair[0]]["path"] in seed_paths)
        targets = set(matching(target)) if operation == "path" else set()
        if len(targets) > 1 and not all(nodes[k]["path"] == target for k in targets):
            targets = set()
            issues.append("Ambiguous destination. Select a node ID.")
        queue = deque((k, 0) for k in picked)
        for edge_id in priority:
            edge = graph["edges"][edge_id]
            if edge["source"] not in picked:
                picked[edge["source"]] = (edge["target"], edge_id)
                queue.append((edge["source"], 1))
            links.append(edge_id)
        found = None
        while queue:
            key, distance = queue.popleft()
            if key in targets:
                found = key
                break
            if distance == depth:
                if any(n not in picked for n, _ in adjacency[key]):
                    bounds_hit.add("depth")
                continue
            for neighbor, edge_id in adjacency[key]:
                if len(links) >= budget:
                    bounds_hit.add("edges")
                    break
                if neighbor not in picked:
                    if len(picked) >= limit:
                        bounds_hit.add("nodes")
                        continue
                    picked[neighbor] = (key, edge_id)
                    queue.append((neighbor, distance + 1))
                links.append(edge_id)
        if operation == "path":
            route = []
            while found is not None:
                route.append(found)
                parent = picked[found]
                found = parent[0] if parent else None
            links = [picked[k][1] for k in reversed(route) if picked[k] is not None]
            picked = dict.fromkeys(reversed(route))
            if not route:
                issues.append("No path found within the depth, result budget and extracted scope.")
    for bound, message in (
        ("seeds", f"Traversal truncated at {len(initial)} of {len(seeds)} starting nodes."),
        ("nodes", f"Traversal truncated at the {limit}-node limit."),
        ("edges", f"Traversal truncated at the {budget}-edge limit."),
        ("depth", f"Traversal truncated at the depth limit of {depth} hops."),
    ):
        if bound in bounds_hit:
            issues.append(message)
    if operation == "impact":
        indexed = {nodes[k]["path"] for k in seeds} - {None}
        represented = {nodes[k]["path"] for k in picked} - {None}
        answer["path_coverage"] = dict(indexed=len(indexed), represented=len(represented & indexed),
                                       consumers=len(represented - indexed))
        starts = set(seeds)
        direct = {nodes[graph["edges"][i]["source"]]["path"] for i in links
                  if graph["edges"][i]["target"] in starts} - indexed - {None}
        answer["direct_consumers_shown"] = len(direct)
        if paths and graph["status"] != "ready":
            issues.append(f"Graph extraction is {graph['status']}; consumer coverage is uncertain.")
        answer["traversal"] = ("no_changes" if not paths else "partial" if issues else "exhausted_index")
    answer.update(truncated=bool(bounds_hit), bounds_hit=sorted(bounds_hit), seed_count=len(seeds),
                  limitations=[*graph["limitations"], *issues],
                  nodes=[nodes[k] for k in picked], edges=[graph["edges"][i] for i in links],
                  seconds=time.perf_counter() - started)
    return answer
