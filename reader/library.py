"""Keeps every piece in its own folder inside data/. No database needed."""
import json
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from . import importer
from .performer import Performer

LOCK = threading.RLock()


class Library:
    def __init__(self, base):
        self.base = Path(base)
        self.base.mkdir(exist_ok=True)
        for meta in self.all():
            if meta.get("checking"):
                self.update(meta["id"], checking=False)
        for meta in self.all():            # a scan interrupted by quitting can't continue
            if meta.get("status") in ("waiting", "reading"):
                self.update(meta["id"], status="failed", error="Reading was interrupted. Please add the file again.")

    def folder(self, pid):
        if not re.fullmatch(r"[a-f0-9]{12}", pid or ""):
            raise KeyError(pid)
        return self.base / pid

    def new(self, title, **extra):
        pid = secrets.token_hex(6)
        self.folder(pid).mkdir()
        meta = {"id": pid, "title": title, "composer": "", "added": time.time(), "opened": 0, "status": "ready",
                "minutes": 0, "instruments": {}, "tricky": [], **extra}
        self._write(pid, meta)
        return pid

    def _write(self, pid, meta):
        path = self.folder(pid) / "meta.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, indent=1))
        tmp.replace(path)

    def meta(self, pid):
        path = self.folder(pid) / "meta.json"
        if not path.exists():
            raise KeyError(pid)
        return json.loads(path.read_text())

    def update(self, pid, **changes):
        with LOCK:
            try:
                meta = self.meta(pid)
            except KeyError:
                return
            meta.update(changes)
            self._write(pid, meta)

    def all(self):
        out = []
        for f in self.base.iterdir():
            if (f / "meta.json").exists():
                try:
                    out.append(json.loads((f / "meta.json").read_text()))
                except ValueError:
                    pass
        return sorted(out, key=lambda m: -max(m.get("opened", 0), m.get("added", 0)))

    def delete(self, pid):
        self.meta(pid)
        shutil.rmtree(self.folder(pid))

    def score(self, pid):
        self.meta(pid)
        return (self.folder(pid) / "score.musicxml").read_bytes()

    def exact(self, pid):
        path = self.folder(pid) / "exact.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def save_score(self, pid, root, exact=None):
        (self.folder(pid) / "score.musicxml").write_bytes(importer.dump(root))
        if exact:
            (self.folder(pid) / "exact.json").write_text(json.dumps(exact))
        title, by = importer.titles(root)
        meta = self.meta(pid)
        self.update(pid, title=title or meta["title"], composer=by or meta["composer"],
                    parts=Performer(root).parts)

    # every correction keeps the previous version so it can be undone
    def push_undo(self, pid):
        folder = self.folder(pid) / "undo"
        folder.mkdir(exist_ok=True)
        files = sorted(folder.glob("*.musicxml"))
        for old in files[:-39]:
            old.unlink()
        last = int(files[-1].stem) + 1 if files else 1
        shutil.copy(self.folder(pid) / "score.musicxml", folder / f"{last:06d}.musicxml")
        exact = self.folder(pid) / "exact.json"
        if exact.exists():
            shutil.copy(exact, folder / f"{last:06d}.json")

    def undo(self, pid):
        files = sorted((self.folder(pid) / "undo").glob("*.musicxml"))
        if not files:
            return False
        saved = files[-1].with_suffix(".json")
        shutil.move(files[-1], self.folder(pid) / "score.musicxml")
        if saved.exists():
            shutil.move(saved, self.folder(pid) / "exact.json")
        return True
