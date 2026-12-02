// First-party extraction over TypeScript's compiler API. The reviewed modules are data.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const ts = require(process.argv[2]);
const request = JSON.parse(fs.readFileSync(0, "utf8"));
const root = fs.realpathSync(request.root);
const nodes = new Map(), edges = [], diagnostics = new Set(), inputs = new Set();
const allowed = new Set(request.files.map(name => path.resolve(root, name)));
const captured = file => allowed.has(path.resolve(file));
const rel = file => path.relative(root, file).split(path.sep).join("/");
const inRoot = file => {
  const relative = path.relative(root, path.resolve(file));
  return relative !== ".." && !relative.startsWith(".." + path.sep) && !path.isAbsolute(relative);
};
function regular(file) {
  // Only captured code and JSON resolver data can enter the compiler host.
  const abs = path.resolve(file);
  if (!inRoot(abs) || !(allowed.has(abs) || abs.endsWith(".json"))) return false;
  try { return fs.realpathSync(abs) === abs && fs.statSync(abs).isFile(); }
  catch { return false; }
}
const readFile = file => regular(file) ? fs.readFileSync(file, "utf8") : undefined;
function directoryExists(directory) {
  const abs = path.resolve(directory);
  try { return inRoot(abs) && fs.realpathSync(abs) === abs && fs.statSync(abs).isDirectory(); }
  catch { return false; }
}
function issue(diagnostic) {
  let position = "";
  if (diagnostic.file && diagnostic.start !== undefined) {
    const where = diagnostic.file.getLineAndCharacterOfPosition(diagnostic.start);
    position = rel(diagnostic.file.fileName) + ":" + (where.line + 1) + " ";
  }
  diagnostics.add(position + "TS" + diagnostic.code + " " +
    ts.flattenDiagnosticMessageText(diagnostic.messageText, " ").replaceAll(root + path.sep, ""));
}
function nearestConfig(file) {
  let dir = path.dirname(file);
  while (inRoot(dir)) {
    for (const name of ["tsconfig.json", "jsconfig.json"]) {
      const candidate = path.join(dir, name);
      if (regular(candidate)) return candidate;
    }
    if (dir === root) break;
    dir = path.dirname(dir);
  }
  return null;
}
function position(node) {
  const sf = node.getSourceFile();
  const {line, character} = sf.getLineAndCharacterOfPosition(node.getStart(sf));
  return {path: rel(sf.fileName), line: line + 1, location: "L" + (line + 1) + ":" + (character + 1)};
}
const modules = new Map();
const malformed = new WeakSet();
function moduleNode(sf) {
  if (!modules.has(sf.fileName)) {
    const file = rel(sf.fileName), id = "js:file:" + file;
    nodes.set(id, {id, kind: "file", label: path.basename(file), path: file, line: 1});
    modules.set(sf.fileName, id);
  }
  return modules.get(sf.fileName);
}
function unknown(label, kind, site) {
  const key = kind === "external" ? label : [site.path, site.location, label];
  const id = "js:" + kind + ":" + JSON.stringify(key);
  nodes.set(id, {id, kind, label, path: null, line: null});
  return id;
}
function edge(source, target, relation, origin, resolution, node, metadata) {
  const record = {source, target, relation, origin, resolution, evidence: position(node)};
  if (metadata) record.metadata = metadata;
  edges.push(record);
}
function declaration(n) {
  if (!n || !n.getSourceFile() || malformed.has(n.getSourceFile()) || !captured(n.getSourceFile().fileName)) return null;
  if (ts.isSourceFile(n)) return moduleNode(n);
  if ((ts.isArrowFunction(n) || ts.isFunctionExpression(n)) && n.parent && n.parent.initializer === n) n = n.parent;
  let kind = null;
  if (ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n) || ts.isConstructorDeclaration(n) ||
      ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isGetAccessorDeclaration(n) ||
      ts.isSetAccessorDeclaration(n)) kind = "function";
  else if (ts.isClassLike(n)) kind = "class";
  else if (ts.isInterfaceDeclaration(n) || ts.isEnumDeclaration(n) || ts.isTypeAliasDeclaration(n)) kind = "type";
  else if ((ts.isVariableDeclaration(n) || ts.isPropertyDeclaration(n)) && n.name && ts.isIdentifier(n.name)) {
    kind = n.initializer && (ts.isArrowFunction(n.initializer) || ts.isFunctionExpression(n.initializer))
      ? "function" : "variable";
  }
  if (!kind) return null;
  const sf = n.getSourceFile(), site = position(n), id = "js:decl:" + JSON.stringify([site.path, n.getStart(sf)]);
  const label = n.name ? n.name.getText(sf) : ts.isConstructorDeclaration(n) ? "constructor" : "<anonymous>";
  if (!nodes.has(id)) nodes.set(id, {id, kind, label, path: site.path, line: site.line});
  return id;
}
function analyze(config, group) {
  const confined = {
    fileExists: regular, readFile, directoryExists, getCurrentDirectory: () => root,
    useCaseSensitiveFileNames: true,
    // Root names are the supplied snapshot. Program construction also resolves its imports.
    readDirectory: dir => Array.from(allowed).filter(file => file.startsWith(path.resolve(dir) + path.sep)),
    onUnRecoverableConfigFileDiagnostic: issue
  };
  const parsed = config ? ts.getParsedCommandLineOfConfigFile(config, {}, confined) : undefined;
  if (parsed) parsed.errors.forEach(issue);
  if (parsed?.projectReferences?.length) diagnostics.add(rel(config) + ": project references may require separate resolution");
  const options = {
    module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
    target: ts.ScriptTarget.ESNext, jsx: ts.JsxEmit.Preserve, ...parsed?.options,
    noEmit: true, allowJs: true, noLib: true, types: [], typeRoots: [], plugins: [], traceResolution: false
  };
  const host = {
    ...ts.createCompilerHost(options), ...confined, useCaseSensitiveFileNames: () => true,
    getSourceFile: (file, version) => {
      const content = readFile(file);
      return content === undefined ? undefined : ts.createSourceFile(file, content, version, true);
    },
    realpath: file => path.resolve(file), getDirectories: () => [],
    writeFile() { throw Error("analysis cannot emit project files"); }
  };
  const program = ts.createProgram(group, options, host), checker = program.getTypeChecker();
  for (const sf of program.getSourceFiles()) {
    if (!captured(sf.fileName)) continue;
    const errors = program.getSyntacticDiagnostics(sf);
    if (errors.length) {
      malformed.add(sf);
      errors.forEach(issue);
    }
  }
  function symbolAt(node) {
    const sym = checker.getSymbolAtLocation(node);
    return sym && sym.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(sym) : sym;
  }
  function resolvedDeclarations(symbol) {
    const ds = symbol?.declarations || [];
    const implementation = ds.filter(d => !!d.body);
    return [...new Set((implementation.length ? implementation : ds).map(declaration).filter(Boolean))];
  }
  function moduleEdge(owner, arg, relation, originNode, sf) {
    const spec = arg.text;
    const resolved = ts.resolveModuleName(spec, sf.fileName, options, host).resolvedModule;
    const targetFile = resolved && program.getSourceFile(resolved.resolvedFileName);
    const target = targetFile && captured(targetFile.fileName) ? moduleNode(targetFile) : null;
    const kind = spec.startsWith(".") || spec.startsWith("/") ? "unresolved" : "external";
    edge(owner, target || unknown(spec, kind, position(arg)), relation,
         target ? "static_resolution" : "syntax", target ? "resolved" : "unresolved", originNode, {specifier: spec});
  }
  function visit(n, owner, sf) {
    const defined = declaration(n);
    if (defined && defined !== owner) {
      edge(owner, defined, "contains", "syntax", "resolved", n);
      if (nodes.get(defined).kind !== "variable") owner = defined;
    }
    if ((ts.isImportDeclaration(n) || ts.isExportDeclaration(n)) &&
        n.moduleSpecifier && ts.isStringLiteralLike(n.moduleSpecifier)) {
      const relation = ts.isExportDeclaration(n) ? "re_exports" : "imports";
      moduleEdge(owner, n.moduleSpecifier, relation, n.moduleSpecifier, sf);
      if (ts.isExportDeclaration(n) && n.exportClause && ts.isNamedExports(n.exportClause)) {
        for (const spec of n.exportClause.elements) {
          for (const target of resolvedDeclarations(symbolAt(spec.name))) {
            edge(owner, target, relation, "static_resolution", "resolved", spec.name, {exported: spec.name.text});
          }
        }
      }
    } else if (ts.isCallExpression(n) || ts.isNewExpression(n)) {
      const expr = n.expression, arg = n.arguments?.[0];
      const moduleCall = expr.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isIdentifier(expr) && expr.text === "require" &&
          !checker.getSymbolAtLocation(expr)?.declarations?.some(d => captured(d.getSourceFile().fileName)));
      if (moduleCall && arg && ts.isStringLiteralLike(arg)) moduleEdge(owner, arg, "imports", arg, sf);
      else {
        const named = ts.isPropertyAccessExpression(expr) ? expr.name : expr;
        const sym = symbolAt(named);
        let targets = resolvedDeclarations(sym).filter(id => ["function", "class"].includes(nodes.get(id).kind));
        const binding = sym?.valueDeclaration;
        const mutable = binding && ts.isVariableDeclaration(binding) && !(binding.parent.flags & ts.NodeFlags.Const);
        let possible = ts.isPropertyAccessExpression(expr) || mutable || binding?.getSourceFile().isDeclarationFile;
        if (!targets.length && ts.isIdentifier(expr) && checker.getSymbolAtLocation(expr)?.declarations?.some(ts.isBindingElement)) {
          const signature = checker.getResolvedSignature(n)?.declaration;
          const target = signature && declaration(signature);
          if (target && nodes.get(target).kind === "function") { targets = [target]; possible = true; }
        }
        if (targets.length) {
          const resolution = possible || targets.length > 1 ? "possible" : "resolved";
          targets.forEach(t => edge(owner, t, "calls", "static_resolution", resolution, expr));
        } else {
          const label = expr.getText(sf).slice(0, 140);
          edge(owner, unknown(label, "unresolved", position(expr)), "calls", "syntax", "unresolved", expr);
        }
      }
    } else if (ts.isIdentifier(n) && n.parent && !ts.isDeclarationName(n) &&
               !ts.isImportSpecifier(n.parent) && !ts.isExportSpecifier(n.parent)) {
      const targets = resolvedDeclarations(symbolAt(n));
      for (const t of targets) {
        if (t !== owner) edge(owner, t, "references", "static_resolution", targets.length > 1 ? "possible" : "resolved", n);
      }
    }
    ts.forEachChild(n, child => visit(child, owner, sf));
  }
  for (const file of group) {
    const sf = program.getSourceFile(file);
    if (!sf) { diagnostics.add(rel(file) + ": source not available to the compiler"); continue; }
    moduleNode(sf);
    if (malformed.has(sf)) continue;
    inputs.add(rel(file));
    ts.forEachChild(sf, n => visit(n, moduleNode(sf), sf));
  }
}
const groups = new Map();
for (const file of allowed) {
  if (!regular(file)) { diagnostics.add(rel(file) + ": source is missing or outside the snapshot"); continue; }
  const config = nearestConfig(file);
  if (!groups.has(config)) groups.set(config, []);
  groups.get(config).push(file);
}
for (const [config, group] of groups) analyze(config, group);
process.stdout.write(JSON.stringify({nodes: Array.from(nodes.values()), edges,
  diagnostics: Array.from(diagnostics), inputs: Array.from(inputs)}));
