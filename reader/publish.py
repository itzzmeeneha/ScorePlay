"""
Publishing: puts chosen pieces on the public website. Only works where the owner has switched it on with
    git config scoreplay.publish true
because it needs that person's own GitHub sign-in. Everything not published stays in data/ on this computer.
"""
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image

from . import importer

HERE = Path(__file__).parent.parent
BRANCH = "gh-pages"
KEEP = ("id", "title", "composer", "parts", "instruments", "scanned", "placed", "credit")
state = {"busy": False, "error": "", "done": 0.0}
_lock = threading.Lock()


def git(*args, **env):
    done = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, timeout=600,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **env})
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-300:] or "git failed")
    return done.stdout.strip()


def setting(name, default=""):
    try:
        return git("config", "--local", "--get", name) or default
    except (RuntimeError, OSError):
        return default


def allowed():
    return (HERE / ".git").exists() and setting("scoreplay.publish") == "true"


def export(library, out):
    """Write every published piece into the website folder, leaving private details out."""
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for meta in library.all():
        if not meta.get("published") or meta["status"] != "ready":
            continue
        folder, dest = library.folder(meta["id"]), out / meta["id"]
        dest.mkdir()
        root = importer.parse(library.score(meta["id"]))
        (dest / "score.xml").write_bytes(importer.dump(root))
        exact = library.exact(meta["id"])
        (dest / "exact.json").write_text(json.dumps(exact))
        public = {k: meta[k] for k in KEEP if k in meta}
        public.update(status="ready", public=True, version=int(meta["published"]), added=meta["published"], page_sizes=[])
        pages = sorted((p for p in folder.glob("page-*.png") if ".view-" not in p.name), key=lambda p: int(p.stem.split("-")[1]))
        if importer.layout(root):
            for i, p in enumerate(pages):
                with Image.open(p) as im:
                    public["page_sizes"].append(im.size)
                    small = im.convert("RGB")
                    small.thumbnail((1800, 2600))
                    small.save(dest / f"page-{i + 1}.webp", quality=82)
        index.append(public)
    (out / "index.json").write_text(json.dumps(index))
    return index


def push(library):
    """Build the website and replace the published branch with it (one commit, so old pieces don't pile up)."""
    import build_site
    build_site.build(library)
    remote = setting("scoreplay.remote", "origin")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("--work-tree=" + str(HERE / "site"), "add", "-A", "-f", ".", **env)
        tree = git("write-tree", **env)
    commit = git("commit-tree", tree, "-m", "Website")
    git("push", "--force", remote, f"{commit}:refs/heads/{BRANCH}")


def start(library):
    """Update the website in the background."""
    with _lock:
        if state["busy"]:
            state["again"] = True
            return
        state.update(busy=True, error="", again=False)

    def work():
        try:
            while True:
                push(library)
                with _lock:
                    if not state.get("again"):
                        break
                    state["again"] = False
            state["done"] = time.time()
        except Exception as e:
            print("publish failed:", repr(e))
            state["error"] = "The website could not be updated. Check your internet connection and GitHub sign-in, then try again."
        finally:
            state["busy"] = False
    threading.Thread(target=work, daemon=True).start()
