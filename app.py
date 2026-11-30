"""
Scoreplay: a sheet music reader you can listen to.
Start it with:  ./start.command      then open http://127.0.0.1:5151
"""
import json
import re
import threading
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from reader import ask, editor, examples, importer, ondevice, tutor
from reader.library import LOCK, Library
from reader.performer import perform
from reader.scanner import Worker

HERE = Path(__file__).parent
app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024
library = Library(HERE / "data")
worker = Worker(library)
SCANS = {".pdf", ".png", ".jpg", ".jpeg", ".heic", ".heif", ".webp", ".bmp", ".tif", ".tiff"}


@app.before_request
def only_this_computer():
    """Other websites must not be able to talk to the reader through your browser."""
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    origin = request.headers.get("Origin")
    if request.method != "GET" and origin and origin.split("//")[-1] != request.host:
        abort(403)


@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    if not request.path.startswith(("/static/sounds", "/static/vendor", "/static/fonts")):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.errorhandler(KeyError)
def missing(_):
    return jsonify(error="That piece isn't in your library."), 404


@app.errorhandler(importer.ImportError_)
@app.errorhandler(editor.EditError)
def explained(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(413)
def too_big(_):
    return jsonify(error="That file is larger than 60 MB."), 413


@app.get("/")
def home():
    return send_from_directory(HERE / "static", "index.html")


@app.get("/api/pieces")
def pieces():
    return jsonify(library.all())


@app.post("/api/pieces")
def add_piece():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="No file arrived."), 400
    ext = Path(f.filename).suffix.lower()
    title = re.sub(r"[_\-]+", " ", Path(f.filename).stem).strip()[:80] or "Untitled"
    data = f.read()
    if ext in SCANS:
        pid = library.new(title, status="waiting", scanned=True)
        (library.folder(pid) / f"source{ext}").write_bytes(data)
        worker.add(pid)
    else:
        root, exact = importer.load(f.filename, data)
        perform(importer.dump(root), None, exact)        # make sure it plays before keeping it
        pid = library.new(title)
        library.save_score(pid, root, exact)
    return jsonify(library.meta(pid))


@app.get("/api/pieces/<pid>")
def piece(pid):
    meta = library.meta(pid)
    if meta["status"] != "ready":
        return jsonify(meta=meta)
    xml, pages = library.score(pid), len([x for x in library.folder(pid).glob("page-*.png") if ".view-" not in x.name])
    show = perform(xml, meta["instruments"], library.exact(pid), meta.get("scanned", False))
    if request.args.get("open"):
        library.update(pid, opened=time.time())
    root = importer.parse(xml)
    layout = importer.layout(root)
    if layout:
        layout["pages"] = page_sizes(pid, pages)
    notes = {n.get("id"): (n.get("ai"), n.get("hint")) for n in root.iter("note") if n.get("ai") or n.get("hint")}
    return jsonify(theory=tutor.explain(root, meta["instruments"], meta.get("scanned", False)), marks=notes, meta=meta, xml=importer.plain(root).decode(), show=show, pages=pages, layout=layout,
                   can_undo=any((library.folder(pid) / "undo").glob("*.musicxml")))


def page_sizes(pid, count):
    from PIL import Image
    out = []
    for i in range(count):
        with Image.open(library.folder(pid) / f"page-{i + 1}.png") as im:
            out.append(im.size)
    return out


@app.patch("/api/pieces/<pid>")
def change_piece(pid):
    body, meta, new = request.get_json(), library.meta(pid), {}
    if isinstance(body.get("title"), str) and body["title"].strip():
        new["title"] = body["title"].strip()[:120]
    if isinstance(body.get("composer"), str):
        new["composer"] = body["composer"].strip()[:80]
    if isinstance(body.get("tricky"), list):
        new["tricky"] = sorted({int(x) for x in body["tricky"]})[:500]
    if isinstance(body.get("instruments"), dict):
        new["instruments"] = {str(k): max(-1, min(127, int(v))) for k, v in body["instruments"].items()}
    if body.get("add_minutes"):
        new["minutes"] = round(meta.get("minutes", 0) + min(30, max(0, float(body["add_minutes"]))), 2)
    library.update(pid, **new)
    return jsonify(library.meta(pid))


@app.delete("/api/pieces/<pid>")
def delete_piece(pid):
    library.delete(pid)
    return jsonify(ok=True)


@app.post("/api/pieces/<pid>/edit")
def edit(pid):
    op = request.get_json()
    with LOCK:
        root = importer.parse(library.score(pid))
        target = op.get("id")
        for n in root.iter("note"):
            n.set("was", n.get("id") or "")
        hit = root.xpath("//note[@id=$i]", i=str(target)) if target else []
        bar = hit[0].getparent() if hit else None
        editor.apply(root, op)
        if bar is not None:
            importer.autobeam(root, bar)
            importer.accidentals(root, bar)
        importer.normalise(root)
        names = {n.attrib.pop("was", ""): n.get("id") for n in root.iter("note")}
        exact = library.exact(pid)
        if exact:                                   # notes were renumbered: follow them
            drums = {names[k]: v for k, v in exact.pop("drums", {}).items() if k in names and k != target}
            exact = {names[k]: v for k, v in exact.items() if k in names and k != target} | {"drums": drums}
        library.push_undo(pid)
        (library.folder(pid) / "score.musicxml").write_bytes(importer.dump(root))
        if exact:
            (library.folder(pid) / "exact.json").write_text(json.dumps(exact))
    return jsonify(ok=True, id=names.get(target))


@app.get("/api/examples")
def all_examples():
    return jsonify([{"name": k, "sign": v[0], "text": v[1]} for k, v in examples.E.items()])


@app.get("/api/examples/<name>")
def one_example(name):
    found = examples.example(name)
    return jsonify(found) if found else (jsonify(error="There is no example for that."), 404)


@app.get("/api/ask")
def ask_state():
    return jsonify(state=ondevice.state())


@app.post("/api/ask")
def ask_question():
    body = request.get_json()
    root = meta = None
    if body.get("piece"):
        meta = library.meta(body["piece"])
        root = importer.parse(library.score(body["piece"]))
    bar = body.get("bar") if isinstance(body.get("bar"), int) else 0
    history = [h for h in body.get("history", []) if isinstance(h, dict)][-3:]
    return jsonify(ask.answer(str(body.get("q", "")), root, meta, max(0, bar), history))


@app.post("/api/pieces/<pid>/check")
def check(pid):
    meta = library.meta(pid)
    if not meta.get("scanned") or meta["status"] != "ready":
        return jsonify(error="Only pieces read from a PDF or photo need checking."), 400
    if not meta.get("checking"):
        library.update(pid, checking=True, page=0)
        worker.add(pid)
    return jsonify(ok=True)


@app.post("/api/pieces/<pid>/looksright")
def looks_right(pid):
    """The player has compared a note or bar with the page and it is right: stop flagging it."""
    op = request.get_json()
    with LOCK:
        root = importer.parse(library.score(pid))
        for part in root.findall("part"):
            for i, m in enumerate(part.findall("measure")):
                for n in m.findall("note"):
                    if n.get("id") == op.get("id") or i == op.get("m"):
                        n.attrib.pop("doubt", None)
                        n.attrib.pop("hint", None)
        (library.folder(pid) / "score.musicxml").write_bytes(importer.dump(root))
    return jsonify(ok=True)


@app.post("/api/pieces/<pid>/undo")
def undo(pid):
    with LOCK:
        return jsonify(ok=library.undo(pid))


@app.get("/api/pieces/<pid>/page/<int:n>")
def page_image(pid, n):
    return send_from_directory(library.folder(pid).resolve(), f"page-{n}.png")


@app.get("/api/pieces/<pid>/download")
def download(pid):
    name = re.sub(r"[^A-Za-z0-9 ]+", "", library.meta(pid)["title"]).strip() or "score"
    return Response(importer.plain(importer.parse(library.score(pid))), mimetype="application/vnd.recordare.musicxml+xml",
                    headers={"Content-Disposition": f'attachment; filename="{name}.musicxml"'})


def add_samples():
    """First start: put a few pieces on the shelf so there is something to play."""
    if (HERE / "data" / ".samples").exists():
        return
    for f in sorted((HERE / "samples").glob("*.musicxml")):
        root, exact = importer.load(f.name, f.read_bytes())
        pid = library.new(f.stem, sample=True)
        library.save_score(pid, root, exact)
    (HERE / "data" / ".samples").touch()


if __name__ == "__main__":
    from waitress import serve
    add_samples()
    worker.add_upgrades()
    threading.Thread(target=ondevice.state, daemon=True).start()      # build the optional helper once
    print("\n  Scoreplay is running. Open  http://127.0.0.1:5151  (press Ctrl+C here to stop)\n")
    serve(app, host="127.0.0.1", port=5151, threads=8)
