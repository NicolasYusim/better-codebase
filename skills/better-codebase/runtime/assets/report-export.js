"use strict";

// Only fixed labels and counts can cross into the shared summary.
function shareableReport(data) {
  const diet = data.diet;
  const attempts = diet?.decisions || [];
  const verdicts = status => attempts.filter(row => row.status === status).length;
  const baseline = diet?.baseline || [];
  const key = c => JSON.stringify([c.id, c.case_sha256, c.input_digest]);
  const originals = new Set(baseline.map(key)), failed = new Set(), additional = new Set(), pending = new Set();
  let baselineRuns = 0, counterexamples = 0;
  const rows = [...baseline];
  const rechecks = diet?.rechecks || [];
  for (let i = 0; i <= attempts.length; i++) {
    for (const event of rechecks) if (event.after_attempt === i) rows.push(...event.checks);
    if (i < attempts.length) rows.push(...attempts[i].checks);
  }
  for (const c of rows) {
    const id = key(c);
    if (["blocked","timeout"].includes(c.status)) { pending.add(id); continue; }
    if (c.replay_of) {
      if (failed.has(id)) counterexamples++;
      else if (originals.has(id)) baselineRuns++;
    }
    pending.delete(id);
    if (c.status === "failed") failed.add(id);
    if (c.status === "passed" && c.case_sha256 && !originals.has(id)) additional.add(id);
  }
  const counts = {
    "Changed paths": data.snapshot.changed.length,
    "Indexed nodes": data.graph.nodes.length,
    "Recorded findings": data.findings.length,
    "Review checks": data.checks.length,
    "Review baseline": data.baseline.length,
    "Domains reviewed": Object.values(data.coverage).filter(row => row.status === "reviewed").length,
    "Domains blocked": Object.values(data.coverage).filter(row => row.status === "blocked").length,
    "Review checks failed": data.checks.filter(row => row.status === "failed").length,
    "Review checks incomplete": data.checks.filter(row => ["blocked", "not_run"].includes(row.status)).length,
    "Snapshots with conflicting results": Object.keys(diet?.check_conflicts || {}).length,
    "Counterexamples replayed": counterexamples,
    "Baseline checks replayed": baselineRuns,
    "Additional verified cases": additional.size,
    "Pending checks": pending.size,
    "Independent checks": diet?.contract.checks.length ?? 0,
    "Diet baseline": diet?.baseline.length ?? 0,
    "Diet checks used": diet?.checks_used ?? 0,
    "Patch attempts": attempts.length,
    "Accepted attempts": verdicts("accepted"),
    "Rejected attempts": verdicts("rejected"),
    "Unverified attempts": verdicts("unverified"),
    "Reviewer flags": diet?.flags?.length ?? 0,
    "Declared gaps": attempts.reduce((n, row) => n + (row.proposal.limitations?.length ?? 0), 0),
    "Reviewed replacements": attempts.filter(row => row.status === "accepted" && row.resolution).length +
      (diet?.resolutions?.length ?? 0),
    "Late confirmations": diet?.resolutions?.length ?? 0
  };
  if (!Object.values(counts).every(n => Number.isSafeInteger(n) && n >= 0)) throw new Error("Invalid report counts");
  const summary = {kind:"shareable-summary", counts};
  const cards = Object.entries(counts).map(([key,n]) => "<div><dt>"+key+"</dt><dd>"+n+"</dd></div>").join("");
  const page = `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Better Codebase · Shared summary</title>
<style>
body{font:1rem/1.55 system-ui;background:#090d10;color:#f0f5f7;margin:clamp(1rem,6vw,6rem) auto;padding:1rem;max-width:48rem}
strong{color:#62ddf5}h1{letter-spacing:-.04em}dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(12rem,100%),1fr));gap:1rem}
div{background:#10171c;border:1px solid #2e404a;border-radius:1rem;padding:1rem}dt,p{color:#c8d6dc}dd{font:2rem/1.5 monospace;margin:0}
</style><main><strong>Better Codebase</strong><h1>Shared review summary</h1><dl>${cards}</dl>
<p>Derived counts only. This summary omits source and verification evidence. Use the original report to assess coverage or approve a change.</p></main></html>`;
  return {counts, files:[["report.html",page],["report.json",JSON.stringify(summary,null,2)+"\n"]]};
}

function initReportExport() {
  const button = document.getElementById("exportReport");
  const status = document.getElementById("exportStatus");
  // The parser is executing the original bundled script. Capture before adding any
  // controls, graph nodes or user-entered text, including on a reopened export.
  const html = "<!doctype html>\n" + document.documentElement.outerHTML + "\n";
  const json = document.getElementById("data").textContent + "\n";
  let resetFeedback;
  const dialog = document.getElementById("zipDialog");
  const summary = shareableReport(JSON.parse(json));
  const urls = new Map();
  let preparing = false;

  button.addEventListener("click", () => {
    if (preparing) return;
    const counts = document.getElementById("zipCounts");
    counts.replaceChildren();
    for (const [key,n] of Object.entries(summary.counts)) {
      const item = el("div", undefined, counts);
      el("dt", key, item);
      el("dd", String(n), item);
    }
    dialog.showModal();
  });
  document.getElementById("cancelZip").addEventListener("click", () => dialog.close());
  document.getElementById("shareZip").addEventListener("click", () => save(true));
  document.getElementById("fullZip").addEventListener("click", () => save(false));
  async function save(shared) {
    dialog.close();
    if (preparing) return;
    preparing = true;
    clearTimeout(resetFeedback);
    button.dataset.state = "preparing";
    button.setAttribute("aria-busy","true");
    status.textContent = "Preparing report ZIP.";
    try {
      if (!urls.has(shared)) {
        const archive = await buildReportZip(shared ? summary.files : [["report.html",html],["report.json",json]]);
        urls.set(shared, URL.createObjectURL(archive));
      }
      const link = document.createElement("a");
      link.href = urls.get(shared);
      link.download = shared ? "better-codebase-summary.zip" : "better-codebase-report.zip";
      link.hidden = true;
      document.body.append(link);
      link.click();
      link.remove();
      status.textContent = "Download started. The ZIP contains report.html and report.json.";
      button.dataset.state = "sent";
      resetFeedback = setTimeout(() => { delete button.dataset.state; }, 1800);
    } catch (error) {
      button.dataset.state = "error";
      status.textContent = "Could not export the report. " + error.message;
    } finally {
      preparing = false;
      button.removeAttribute("aria-busy");
    }
  }
}

// Two UTF-8 entries in a single-disk ZIP32 archive. A fixed legal DOS date
// (1980-01-01) keeps re-exports independent of the computer's clock.
async function buildReportZip(files) {
  const encoder = new TextEncoder();
  const crcTable = Uint32Array.from({length:256}, (_,value) => {
    for (let bit=0; bit<8; bit++) value = (value >>> 1) ^ (value & 1 ? 0xedb88320 : 0);
    return value;
  });
  const localParts = [], directoryParts = [];
  let offset = 0, directorySize = 0;
  for (const [name,text] of files) {
    const filename = encoder.encode(name);
    const plain = encoder.encode(text);
    let crc = 0xffffffff;
    for (const byte of plain) crc = (crc >>> 8) ^ crcTable[(crc ^ byte) & 0xff];

    let method = 0, payload = new Blob([plain]);
    let compressor;
    if (typeof CompressionStream === "function") {
      try { compressor = new CompressionStream("deflate-raw"); }
      catch (error) { if (!(error instanceof TypeError)) throw error; }
    }
    if (compressor) {
      const compressed = await new Response(payload.stream().pipeThrough(compressor)).blob();
      if (compressed.size < payload.size) { method = 8; payload = compressed; }
    }
    if (plain.length >= 0xffffffff || offset + 30 + filename.length + payload.size >= 0xffffffff) {
      throw new Error("Report exceeds the supported ZIP size.");
    }

    const local = new DataView(new ArrayBuffer(30));
    local.setUint32(0,0x04034b50,true);
    local.setUint16(4,20,true);
    local.setUint16(6,0x0800,true); // UTF-8 names
    local.setUint16(8,method,true);
    local.setUint16(12,0x0021,true);
    local.setUint32(14,~crc,true);
    local.setUint32(18,payload.size,true);
    local.setUint32(22,plain.length,true);
    local.setUint16(26,filename.length,true);
    localParts.push(local.buffer,filename,payload);

    const central = new DataView(new ArrayBuffer(46));
    central.setUint32(0,0x02014b50,true);
    central.setUint16(4,20,true);
    // ZIP central headers share the version-through-extra-length fields with local headers.
    new Uint8Array(central.buffer).set(new Uint8Array(local.buffer,4),6);
    central.setUint32(42,offset,true);
    directoryParts.push(central.buffer,filename);
    offset += local.byteLength + filename.length + payload.size;
    directorySize += central.byteLength + filename.length;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0,0x06054b50,true);
  end.setUint16(8,files.length,true);
  end.setUint16(10,files.length,true);
  end.setUint32(12,directorySize,true);
  end.setUint32(16,offset,true);
  return new Blob([...localParts,...directoryParts,end.buffer],{type:"application/zip"});
}
