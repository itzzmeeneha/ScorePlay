"""Builds the public website into site/ (run it, then publish that folder). No server is needed:
visitors' browsers run the Python themselves.   .venv/bin/python build_site.py"""
import importlib.metadata
import shutil
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "site"
SOURCE = "https://github.com/itzzmeeneha/ScorePlay"
DESKTOP_ONLY = {"scanner.py", "locator.py", "placer.py", "second.py", "publish.py"}      # these need the AI, so not on the website
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' https://cdn.jsdelivr.net; worker-src 'self' blob:; "
       "connect-src 'self' data: blob: https://cdn.jsdelivr.net; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
       "font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'")


def package(z, name):
    """Copy an installed pure-Python package, with its licence, into the zip."""
    for f in importlib.metadata.files(name):
        if f.suffix in (".py", ".typed") or ".dist-info" in str(f) and f.name != "RECORD":
            if "__pycache__" not in str(f) and ".." not in f.parts:
                z.write(f.locate(), str(f))


def build(library=None):
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    shutil.copytree(HERE / "static", OUT / "static", ignore=shutil.ignore_patterns(".DS_Store"))
    (OUT / "static" / "index.html").unlink()
    shutil.copytree(HERE / "licences", OUT / "licences")
    shutil.copy(HERE / "LICENSE", OUT / "LICENSE.txt")
    (OUT / ".nojekyll").touch()
    (OUT / "py").mkdir()
    with zipfile.ZipFile(OUT / "py" / "scoreplay.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((HERE / "reader").glob("*.py")):
            if f.name not in DESKTOP_ONLY:
                z.write(f, f"reader/{f.name}")
        for f in sorted((HERE / "samples").glob("*.musicxml")):
            z.write(f, f"samples/{f.name}")
        package(z, "mido")
        package(z, "packaging")
    if library is None:
        from reader.library import Library
        library = Library.__new__(Library)                 # only looking: never touch a scan that is running
        library.base = HERE / "data"
        library.base.mkdir(exist_ok=True)
    from reader import publish
    shared = publish.export(library, OUT / "shelf")
    page = (HERE / "static" / "index.html").read_text()
    for a, b in (
        ('<html lang="en">', '<html lang="en" data-web="1">'),
        ('<title>Scoreplay</title>', f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n<meta name="description" content="Hear your sheet music: note names, a moving line, any speed. Free, and your files stay in your browser.">\n<title>Scoreplay</title>'),
        ("PDF, phone photo, MusicXML or MIDI. Files stay on this Mac.", "MusicXML or MIDI. Your files stay in this browser."),
        ('    <button class="main" id="choose">Choose a file</button>', f'    <button class="main" id="choose">Open MusicXML or MIDI</button>\n    <a class="main" id="getapp" href="{SOURCE}#start-it">Download the app for PDFs and photos</a>'),
        ("MusicXML or MIDI. Your files stay in this browser.", "Play the pieces on the shelf, or open your own MusicXML or MIDI. Only you can see what you open."),
        ('    <img class="art" id="accordion"', f'''    <div class="about">
      <p><b>Have a PDF or a photo?</b> Reading pictures needs the <a href="{SOURCE}#start-it">free downloadable app</a>. MuseScore can export MusicXML.</p>
      <p>Your pieces are kept only in this browser. Clearing its data removes them, so use Fix notes, then Save a copy, to keep one.</p>
      <p><a href="{SOURCE}">Source code</a> (AGPL-3.0) &nbsp; <a href="{SOURCE}/tree/main/licences">Credits</a></p>
    </div>
    <img class="art" id="accordion"'''),
    ):
        assert a in page, a
        page = page.replace(a, b, 1)
    (OUT / "index.html").write_text(page)
    print(f"published pieces: {[p['title'] for p in shared]}")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"site/ is ready: {sum(1 for f in OUT.rglob('*') if f.is_file())} files, {size / 1e6:.0f} MB")


if __name__ == "__main__":
    build()
