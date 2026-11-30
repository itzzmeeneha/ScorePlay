"""
Scoreplay: a sheet music reader you can listen to.
Start it with:  ./start.command      then open http://127.0.0.1:5151
"""
import re
import threading
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from PIL import Image

from reader import editor, examples, importer, ondevice, publish
from reader.library import Library
from reader.scanner import Worker
from reader.service import Service

HERE = Path(__file__).parent
app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024
library = Library(HERE / "data")
service = Service(library)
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
    r.headers["X-Frame-Options"] = "DENY"              # no other site may wrap this page and trick a click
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
    return jsonify(service.pieces())


@app.post("/api/pieces")
def add_piece():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="No file arrived."), 400
    ext, data = Path(f.filename).suffix.lower(), f.read()
    if ext not in SCANS:
        return jsonify(service.add_music(f.filename, data))
    title = re.sub(r"[_\-]+", " ", Path(f.filename).stem).strip()[:80] or "Untitled"
    pid = library.new(title, status="waiting", scanned=True)
    (library.folder(pid) / f"source{ext}").write_bytes(data)
    worker.add(pid)
    return jsonify(library.meta(pid))


def page_sizes(pid, count):
    out = []
    for i in range(count):
        with Image.open(library.folder(pid) / f"page-{i + 1}.png") as im:
            out.append(im.size)
    return out


@app.get("/api/pieces/<pid>")
def piece(pid):
    return jsonify(service.piece(pid, bool(request.args.get("open")), page_sizes))


@app.patch("/api/pieces/<pid>")
def change_piece(pid):
    return jsonify(service.change(pid, request.get_json()))


@app.delete("/api/pieces/<pid>")
def delete_piece(pid):
    was = library.meta(pid).get("published")
    library.delete(pid)
    if was and publish.allowed():
        publish.start(library)
    return jsonify(ok=True)


@app.post("/api/pieces/<pid>/edit")
def edit(pid):
    return jsonify(service.edit(pid, request.get_json()))


@app.post("/api/pieces/<pid>/undo")
def undo(pid):
    return jsonify(service.undo(pid))


@app.post("/api/pieces/<pid>/looksright")
def looks_right(pid):
    return jsonify(service.looks_right(pid, request.get_json()))


@app.post("/api/pieces/<pid>/check")
def check(pid):
    meta = library.meta(pid)
    if not meta.get("scanned") or meta["status"] != "ready":
        return jsonify(error="Only pieces read from a PDF or photo need checking."), 400
    if not meta.get("checking"):
        library.update(pid, checking=True, page=0)
        worker.add(pid)
    return jsonify(ok=True)


@app.get("/api/pieces/<pid>/page/<int:n>")
def page_image(pid, n):
    return send_from_directory(library.folder(pid).resolve(), f"page-{n}.png")


@app.get("/api/pieces/<pid>/download")
def download(pid):
    name, xml = service.download(pid)
    return Response(xml, mimetype="application/vnd.recordare.musicxml+xml",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/publish")
def publish_state():
    return jsonify(allowed=publish.allowed(), **{k: publish.state[k] for k in ("busy", "error", "done")})


@app.post("/api/pieces/<pid>/publish")
def publish_piece(pid):
    if not publish.allowed():
        return jsonify(error="Publishing is not switched on here."), 403
    body, meta = request.get_json(), library.meta(pid)
    if body.get("on"):
        if meta["status"] != "ready":
            return jsonify(error="This piece isn't ready yet."), 400
        if body.get("may_share") is not True:
            return jsonify(error="Please confirm that you are allowed to share this piece."), 400
        library.update(pid, published=time.time(), credit=str(body.get("credit", ""))[:200].strip())
    else:
        library.update(pid, published=None)
    publish.start(library)
    return jsonify(library.meta(pid))


@app.get("/api/examples")
def all_examples():
    return jsonify(service.all_examples())


@app.get("/api/examples/<name>")
def one_example(name):
    found = examples.example(name)
    return jsonify(found) if found else (jsonify(error="There is no example for that."), 404)


@app.get("/api/ask")
def ask_state():
    return jsonify(state=ondevice.state())


@app.post("/api/ask")
def ask_question():
    return jsonify(service.question(request.get_json()))


if __name__ == "__main__":
    from waitress import serve
    service.add_samples(HERE / "samples")
    worker.add_upgrades()
    threading.Thread(target=ondevice.state, daemon=True).start()      # build the optional helper once
    print("\n  Scoreplay is running. Open  http://127.0.0.1:5151  (press Ctrl+C here to stop)\n")
    serve(app, host="127.0.0.1", port=5151, threads=8)
