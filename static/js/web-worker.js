// Runs Scoreplay's Python in the visitor's browser (Pyodide). Only used on the public website.
const VERSION = "0.29.0", CDN = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
let handle, needs, put, py, ready = null, queue = Promise.resolve();

const save = (load = false) => new Promise(r => py.FS.syncfs(load, () => r()));

async function boot() {
  postMessage({ stage: "Downloading Python" });
  const { loadPyodide } = await import(CDN + "pyodide.mjs");
  py = await loadPyodide({ indexURL: CDN });
  postMessage({ stage: "Preparing the music reader" });
  await py.loadPackage(["lxml"], { messageCallback: () => {} });
  const r = await fetch(new URL("../../py/scoreplay.zip", import.meta.url));
  if (!r.ok) throw new Error("The reader could not be downloaded.");
  py.unpackArchive(await r.arrayBuffer(), "zip", { extractDir: "/app" });
  py.FS.mkdirTree("/library");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/library");      // the visitor's own pieces, kept in this browser
  await save(true);
  handle = py.runPython(`
import sys, json
sys.path.insert(0, "/app")
from reader.library import Library
from reader.service import Service
service = Service(Library("/library"))
service.add_samples("/app/samples")
def sync(text):
    service.sync_public(json.loads(text))
def handle(method, path, body, name, data):
    status, reply = service.web(method, path, json.loads(body) if body else None, name, data.to_bytes() if data is not None else None)
    return json.dumps([status, json.dumps(reply)])
handle
`);
  try {                                                      // the owner's published pieces
    const list = await fetch(new URL("../../shelf/index.json", import.meta.url), { cache: "no-cache" });
    if (list.ok) py.globals.get("sync")(await list.text());
  } catch (e) { console.warn("no public shelf", e); }
  needs = py.runPython("service.needs_score");
  put = py.runPython("lambda pid, xml, exact: service.put_score(pid, xml.to_bytes(), exact)");
  await save();
  postMessage({ stage: "" });
}

onmessage = ({ data: m }) => {
  ready ||= boot();
  queue = queue.then(async () => {
    try {
      await ready;
      const pid = /\/api\/pieces\/([a-f0-9]{12})/.exec(m.path)?.[1] || (m.json && JSON.parse(m.json).piece);
      if (pid && needs(pid)) {
        const at = f => fetch(new URL(`../../shelf/${pid}/${f}`, import.meta.url));
        const [xml, exact] = await Promise.all([at("score.xml"), at("exact.json")]);
        if (xml.ok && exact.ok) put(pid, new Uint8Array(await xml.arrayBuffer()), await exact.text());
      }
      const [status, reply] = JSON.parse(handle(m.method, m.path, m.json ?? undefined, m.name ?? undefined, m.bytes ? new Uint8Array(m.bytes) : undefined));
      if (m.method !== "GET" || m.path.includes("?open")) await save();
      postMessage({ id: m.id, status, reply });
    } catch (e) {
      console.error(e);
      postMessage({ id: m.id, fatal: "Scoreplay could not start in this browser. Try reloading, or a newer browser." });
    }
  });
};
