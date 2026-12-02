"use strict";

function initReportExport() {
  const button = document.getElementById("exportReport");
  const status = document.getElementById("exportStatus");
  // The parser is executing the original bundled script. Capture before adding any
  // controls, graph nodes or user-entered text, including on a reopened export.
  const html = "<!doctype html>\n" + document.documentElement.outerHTML + "\n";
  const json = document.getElementById("data").textContent + "\n";
  let resetFeedback;
  let objectURL = "";
  let preparing = false;

  button.addEventListener("click", async () => {
    if (preparing) return;
    preparing = true;
    clearTimeout(resetFeedback);
    button.dataset.state = "preparing";
    button.setAttribute("aria-busy","true");
    status.textContent = "Preparing report ZIP.";
    try {
      if (!objectURL) {
        const archive = await buildReportZip([["report.html",html],["report.json",json]]);
        objectURL = URL.createObjectURL(archive);
      }
      const link = document.createElement("a");
      link.href = objectURL;
      link.download = "better-codebase-report.zip";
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
  });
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
