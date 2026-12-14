// Only allow public fixture identifiers in shared fragments. Never copy a file URL.
const syncTheme = initTheme();
const element = id => document.getElementById(id);
const data = JSON.parse(element("results").textContent);
const toggle = element("extended");
const discovery = element("discovery");
let gap = false;
const choices = [...document.querySelectorAll("[name=variant]")];
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
element("version").textContent = "v" + data.version;

const letters = {inline:"A", zero:"B", remove:"C"};
const steps = ["basic","gap","extended"];
const stage = () => toggle.checked ? "extended" : gap ? "gap" : "basic";
function fragmentFor(variant, inspect=false) {
  return "#patch="+letters[variant]+"&step="+stage()+(inspect?"&inspect=1":"");
}
function rememberDemo(inspect = new URLSearchParams(location.hash.slice(1)).has("inspect")) {
  history.replaceState({
    ...history.state,
    variant: choices.find(input=>input.checked).value,
    extended: toggle.checked,
    gap,
    theme: document.documentElement.dataset.theme
  }, "", fragmentFor(choices.find(input=>input.checked).value,inspect===true));
}
element("theme").addEventListener("click", () => {
  const chapter=new URLSearchParams(location.hash.slice(1)).get("chapter");
  if (["replay","tour"].includes(chapter)) saveChapter(chapter);
  else history.replaceState({...history.state,theme:document.documentElement.dataset.theme},"");
});

const reportLinks = document.querySelectorAll(".trace a, .trace-note a, .panorama a, .layers a[href^=report]");
function matchTheme() {
  syncTheme();
  for (const link of reportLinks) {
    const destination = new URL(link.href);
    const parameters = new URLSearchParams(destination.hash.slice(1));
    parameters.set("theme", document.documentElement.dataset.theme);
    destination.hash = parameters.toString();
    link.href = destination.href;
  }
}
element("theme").addEventListener("click", matchTheme);
for (const link of reportLinks) link.addEventListener("click", () => rememberDemo());

function cell(tag, content) {
  const node = document.createElement(tag);
  node.textContent = content;
  return node;
}

const patchLines = patch => patch.trimEnd().split("\n").slice(3);
const maxRows = Math.max(...Object.values(data.variants).map(variant=>patchLines(variant.patch).length));

function diff(patch) {
  let before = 1, after = 1, added = 0, removed = 0;
  const lines = patchLines(patch);
  const nodes = lines.map(line => {
    const sign = line[0];
    const row = document.createElement("div");
    if (sign === "+") { row.className = "plus"; added++; }
    if (sign === "-") { row.className = "minus"; removed++; }
    row.append(cell("span", sign === "+" ? "" : before++),
               cell("span", sign === "-" ? "" : after++),
               cell("b", sign), cell("code", line.slice(1)));
    return row;
  });
  element("patch").replaceChildren(...nodes);
  element("patch").style.setProperty("--empty-rows", maxRows - lines.length);
  element("added").textContent = "+" + added;
  element("removed").textContent = "−" + removed;
}

// Render the two recorded reductions side by side. The lines are a comparison,
// not an execution trace or a claim that the candidate still calls the helper.
function currentRun(variant) {
  if (toggle.checked) return variant.extended;
  const late = variant.basic.late_flag;
  return gap && late ? {...variant.basic, ...late} : variant.basic;
}

function verdictFor(node, status) {
  const verdict = {accepted:"Accepted", unverified:"Unverified", rejected:"Rejected"}[status];
  if (!verdict) throw new Error("Unknown recorded decision");
  node.classList.toggle("fail", status === "rejected");
  node.classList.toggle("gap", status === "unverified");
  return verdict;
}

function compare(name, letter) {
  const variant = data.variants[name];
  const hunk = variant.patch.split("\n");
  const [, before, after] = hunk[2].match(/^@@ -1,(\d+) \+1,(\d+) @@/);
  const guard = condition(variant.patch);
  const run = currentRun(variant);
  const negative = run.checks.negative;
  const panel = element(name);
  const verdict = verdictFor(panel, run.status);
  const title = cell("h2", "Patch " + letter);
  title.append(cell("small", before + " → " + after + " lines"));
  const code = cell("code", "");
  code.append(cell("span", "if "), "quantity ", cell("mark", guard.slice("if quantity ".length, -1)), ":");
  const result = cell("div", "");
  result.className = "result";
  const output = negative ? negative.status === "passed" ? "ValueError" :
    negative.output.split(" returned ")[1].replace("-", "−") : "2 / 2";
  const label = negative ? negative.status === "failed" ? "Returned" : "Raised" : "Checks passed";
  const response = cell("div", "");
  response.append(cell("span", label), cell("strong", output));
  result.append(response, cell("b", verdict));
  const link = cell("a", "Inspect diff ↓");
  link.href = fragmentFor(name,true);
  link.setAttribute("aria-label", "Inspect diff for patch " + letter);
  link.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const radio = choices.find(input=>input.value === name);
    radio.checked = true;
    update();
    rememberDemo(true);
    focusDiff(code, radio.value);
    requestAnimationFrame(() => {
      if (radio.checked) radio.focus({preventScroll:true});
    });
  });
  panel.replaceChildren(title, code, result, link);
}

function condition(patch) {
  const guard = patch.split("\n").find(line => !line.startsWith("-") && line.includes("if quantity"));
  return guard?.slice(1).trim();
}

function refreshSuite() {
  const extended = toggle.checked;
  compare("inline", "A");
  compare("zero", "B");
  document.querySelector(".experiment").dataset.step = stage();
  for (const control of document.querySelectorAll(".progress button")) {
    control.setAttribute("aria-pressed", String(control.dataset.step===stage()));
  }
  discovery.querySelector("span").textContent = extended ? "Replay in 3 steps"
    : gap ? "Test charge(−1)" : "Flag the missing check";
  discovery.querySelector("path").setAttribute("d", extended
    ? "M3 9a7 7 0 1 1 1 5M3 4v5h5" : "M3 10h14m-6-6 6 6-6 6");
  element("suite").setAttribute("aria-pressed", String(extended));
  element("observation").textContent = extended
    ? "Checkout must raise ValueError for negative quantities. Only A still does."
    : gap ? "B passed on the last attempt. A reviewer flagged the missing check. Apply is blocked."
    : "Both pass the original checks. What happens with a negative quantity?";
  update();
}

function update() {
  const name = choices.find(input=>input.checked).value;
  const variant = data.variants[name];
  const run = currentRun(variant);
  diff(variant.patch);
  element("checks").replaceChildren(...[["public", 3], ["invalid", 0], ["negative", -1]].map(([key, n]) => {
    const row = document.createElement("li");
    const state = run.checks[key]?.status ?? "skipped";
    row.className = state;
    row.append(cell("code", "charge(" + n + ")"), cell("span", {
      passed: "✓ Passed", failed: "× Failed", skipped: "Unchecked"
    }[state]));
    return row;
  }));
  const verdict = verdictFor(element("decision").parentElement, run.status);
  element("decision").textContent = verdict;
  verdictFor(element("summary"), run.status);
  const failures = Object.values(run.checks).filter(c => c.status === "failed");
  const observation = failures.length ? failures[0].output.replace(" returned ", " → ").replaceAll("-", "−")
    : run.checks.negative ? "charge(−1) → ValueError" : "charge(−1) unchecked";
  element("summary").replaceChildren(cell("code", condition(variant.patch) || "Guard removed"),
    cell("span", observation), cell("strong", verdict));
  element("why").textContent = run.status === "unverified" ? run.reason : failures.length
    ? failures.map(c => c.output).join(". ") + ". Expected ValueError."
    : name === "zero" ? "Both checks pass. What happens if a customer orders −1 items?"
    : "The helper is gone. The original guard still rejects nonpositive quantities.";
}

function changeSuite() {
  refreshSuite();
  rememberDemo();
  if (!reducedMotion.matches) {
    for (const [i,result] of [...document.querySelectorAll(".result")].entries()) {
      result.animate([{opacity:.28,transform:"translateY(5px)"},{opacity:1,transform:"none"}],
        {duration:260,delay:210+i*110,fill:"backwards",easing:"ease-out"});
    }
    for (const condition of document.querySelectorAll("article mark")) {
      condition.animate([{outline:"1px solid currentColor"}, {outline:"1px solid transparent"}],
        {duration: 320, delay: 240});
    }
    for (const signal of document.querySelectorAll(".signal")) {
      signal.animate([{strokeDashoffset: 26}, {strokeDashoffset: -370}], {duration: 440});
    }
  }
}
toggle.addEventListener("change", () => {
  gap = false;
  changeSuite();
});
discovery.addEventListener("click", () => {
  const test = gap;
  gap = !toggle.checked && !test;
  toggle.checked = test;
  choices.find(input=>input.value === "zero").checked = true;
  changeSuite();
});
element("suite").addEventListener("click", () => toggle.click());
for (const choice of choices) choice.addEventListener("change", () => {
  update();
  revealPatch();
  rememberDemo();
});

// Keep the native disclosure open until the closing animation completes.
const disclosure = element("reproduce");
const panel = disclosure.querySelector(".repro");
let reveal;
function finishDisclosure() {
  disclosure.open = !disclosure.classList.contains("closing");
  disclosure.classList.remove("closing");
  reveal.cancel();
  reveal = null;
}
disclosure.querySelector("summary").addEventListener("click", event => {
  if (reducedMotion.matches || !panel.animate) return;
  event.preventDefault();
  if (reveal) {
    disclosure.classList.toggle("closing");
    reveal.reverse();
    return;
  }
  const opening = !disclosure.open;
  disclosure.classList.toggle("closing", !opening);
  disclosure.open = true;
  const shut = {gridTemplateRows:"0fr", opacity:0, transform:"translateY(-4px)"};
  const full = {gridTemplateRows:"1fr", opacity:1, transform:"translateY(0)"};
  reveal = panel.animate(opening ? [shut, full] : [full, shut], {
    duration:opening ? 255 : 190,
    easing:opening ? "cubic-bezier(.22,.82,.27,1)" : "cubic-bezier(.35,.02,.36,1)",
    fill:"both"
  });
  reveal.onfinish = event => {
    if (event.target === reveal) finishDisclosure();
  };
});
reducedMotion.addEventListener("change", () => {
  if (reveal) finishDisclosure();
});

// Browsers may restore form controls after the initial script, without change events.
function restoreDemo() {
  const params = new URLSearchParams(location.hash.slice(1));
  const step = params.get("step");
  const variant = Object.keys(letters).find(name=>letters[name]===params.get("patch"));
  const state = variant && steps.includes(step)
    ? {variant, extended:step==="extended", gap:step==="gap", theme:history.state?.theme}
    : history.state;
  const choice = choices.find(input=>input.value === state?.variant);
  if (choice && typeof state.extended === "boolean") {
    choice.checked = true;
    toggle.checked = state.extended;
    gap = !state.extended && state.gap === true;
    if (["dark", "light"].includes(state.theme)) document.documentElement.dataset.theme = state.theme;
  }
  if (["light","dark"].includes(history.state?.theme)) document.documentElement.dataset.theme=history.state.theme;
  matchTheme();
  refreshSuite();
}
window.addEventListener("pageshow", () => requestAnimationFrame(() => {
  restoreDemo();
  requestAnimationFrame(() => document.documentElement.classList.add("motion"));
}));
window.addEventListener("popstate", () => requestAnimationFrame(restoreDemo));
for (const control of document.querySelectorAll(".progress button")) {
  control.onclick = () => {
    toggle.checked = control.dataset.step==="extended";
    gap = control.dataset.step==="gap";
    choices.find(input=>input.value==="zero").checked=true;
    changeSuite();
  };
}
function updateCommand() {
  const prefix = ["$better-codebase","/better-codebase:better-codebase","/better-codebase","/better-codebase"][element("client").selectedIndex];
  element("clientLink").href="https://github.com/NicolasYusim/better-codebase#"+["codex","claude-code","mistral-vibe","google-antigravity"][element("client").selectedIndex];
  element("setup").textContent=[
    "codex plugin marketplace add NicolasYusim/better-codebase\ncodex plugin add better-codebase@better-codebase",
    "/plugin marketplace add NicolasYusim/better-codebase\n/plugin install better-codebase@better-codebase",
    "npx skills@1.10.0 add NicolasYusim/better-codebase --agent mistral-vibe --skill '*'",
    "npx skills@1.10.0 add NicolasYusim/better-codebase --agent antigravity antigravity-cli --skill '*'"
  ][element("client").selectedIndex];
  element("environment").textContent=element("client").selectedIndex===1?"In Claude Code":"In your terminal";
  element("invoke").textContent = prefix+" diet preview my diff. Trace callers, preserve behavior and explain which edits I can drop.";
}
element("client").onchange=updateCommand;
updateCommand();
async function copyText(control,text) {
  const label = control.textContent;
  try {
    await navigator.clipboard.writeText(text);
    control.textContent="Copied ✓";
    element("copyStatus").textContent="Copied to clipboard.";
    control.disabled=true;
    setTimeout(()=>{control.disabled=false;control.textContent=label;},1500);
  } catch {
    window.prompt("Copy this text",text);
  }
}
element("copy").onclick = () => copyText(element("copy"),element("invoke").textContent);
element("share").onclick = () => {
  const base = location.protocol==="file:" ? "https://nicolasyusim.github.io/better-codebase/" : location.origin+location.pathname;
  copyText(element("share"),base+fragmentFor(choices.find(input=>input.checked).value,new URLSearchParams(location.hash.slice(1)).has("inspect")));
};

// A sampled wire surface frames the two outcomes. Construct once. Only its
// transform moves, and only while the visitor moves a fine pointer.
const terrain=element("terrain");
for (const side of [-1,1]) {
  const group=document.createElementNS(terrain.namespaceURI,"g");
  group.setAttribute("transform",side===1?"translate(1600 0) scale(-1 1)":"");
  terrain.append(group);
  for (let i=0;i<48;i++) {
    const t=i/47;
    const path=document.createElementNS(terrain.namespaceURI,"path");
    const y = 110+420*t;
    path.setAttribute("d","M-30 "+y+" C180 "+(y-210+320*t)+" 180 "+(490-95*t)+" 405 "+(338+160*t)+" S670 "+(310+310*t)+" 875 440");
    path.setAttribute("opacity",String(.05+.46*Math.sin(t*Math.PI)));
    group.append(path);
  }
}
const scene=document.querySelector(".experiment");
const pointer = matchMedia("(hover: hover) and (pointer: fine)");
function resetDepth() {
  cancelAnimationFrame(depthFrame);
  depthFrame=0;
  scene.style.removeProperty("--dx");
  scene.style.removeProperty("--dy");
}
let depthFrame=0, cursor;
scene.addEventListener("pointermove", e=>{
  if (reducedMotion.matches || !pointer.matches) return;
  cursor=e;
  if (depthFrame) return;
  depthFrame=requestAnimationFrame(()=>{
    depthFrame=0;
    const box=scene.getBoundingClientRect();
    scene.style.setProperty("--dx",String((cursor.clientX-box.left)/box.width-.5));
    scene.style.setProperty("--dy",String((cursor.clientY-box.top)/box.height-.5));
  });
});
scene.addEventListener("pointerleave", resetDepth);
reducedMotion.addEventListener("change",resetDepth);
restoreDemo();
