// Talks to the Python. On your own computer that is the Flask app; on the public website the same
// Python runs inside this browser, in a background worker, and nothing is sent anywhere.
export const WEB = document.documentElement.dataset.web === "1";

let worker, next = 1, stage = () => {};
const waiting = new Map();
export const onStage = fn => { stage = fn; };

function start() {
  if (worker) return;
  worker = new Worker(new URL("web-worker.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.stage) return stage(data.stage);
    const w = waiting.get(data.id);
    waiting.delete(data.id);
    if (w) data.fatal ? w.fail(new Error(data.fatal)) : w.done(data);
  };
  worker.onerror = () => { for (const w of waiting.values()) w.fail(new Error("Scoreplay could not start in this browser. Try reloading, or a newer browser.")); waiting.clear(); };
}

export async function call(path, { method = "GET", json, file, keepalive } = {}) {
  if (!WEB) {
    const opt = { method, keepalive };
    if (json) { opt.body = JSON.stringify(json); opt.headers = { "Content-Type": "application/json" }; }
    if (file) { opt.body = new FormData(); opt.body.append("file", file); }
    const r = await fetch(path, opt);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || "Something went wrong. Is the app still running?");
    return data;
  }
  start();
  const bytes = file ? await file.arrayBuffer() : null;
  const id = next++;
  const r = await new Promise((done, fail) => { waiting.set(id, { done, fail }); worker.postMessage({ id, method, path: "/" + path, json: json ? JSON.stringify(json) : null, name: file?.name ?? null, bytes }, bytes ? [bytes] : []); });
  const data = JSON.parse(r.reply);
  if (r.status >= 400) throw new Error(data.error || "Something went wrong.");
  return data;
}

// The sounds are large: keep them in the browser so they are fetched once.
export async function bigFile(url) {
  try {
    const shelf = await caches.open("scoreplay-sounds-1");
    const kept = await shelf.match(url);
    if (kept) return kept.arrayBuffer();
    const r = await fetch(url);
    if (!r.ok) throw 0;
    await shelf.put(url, r.clone());
    return r.arrayBuffer();
  } catch {
    const r = await fetch(url);
    if (!r.ok) throw new Error("The instruments could not be downloaded.");
    return r.arrayBuffer();
  }
}
