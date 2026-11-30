"""The optional language model built into macOS. Free, private and offline, but the user must switch it on."""
import json
import platform
import subprocess
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
TOOL = HERE.parent / "data" / ".ondevice"
_state = {"value": None, "at": 0.0}
_lock = threading.Lock()

SYSTEM = ("You answer questions about music for a piano student. Use at most five short sentences in plain words. "
          "For anything about the student's piece, use only the FACTS given. If the facts don't say, say you don't know. "
          "Never invent bar numbers, notes, dates or quotations. If you are not sure, say so. Politely decline anything that is not about music.")


def prepare():
    """Build the small helper once. Harmless if this Mac can't."""
    if platform.system() != "Darwin" or int(platform.mac_ver()[0].split(".")[0] or 0) < 26:
        return False
    src = HERE / "ondevice.swift"
    if TOOL.exists() and TOOL.stat().st_mtime > src.stat().st_mtime:
        return True
    TOOL.parent.mkdir(exist_ok=True)
    try:
        done = subprocess.run(["/usr/bin/xcrun", "swiftc", "-parse-as-library", "-O", str(src), "-o", str(TOOL)], capture_output=True, timeout=180)
        return done.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def state():
    """ready, off, downloading or unsupported"""
    with _lock:
        if _state["value"] and time.time() - _state["at"] < 30:
            return _state["value"]
        value = "unsupported"
        if prepare():
            try:
                value = subprocess.run([str(TOOL), "status"], capture_output=True, timeout=20, text=True).stdout.strip() or "unsupported"
            except (OSError, subprocess.TimeoutExpired):
                pass
        _state.update(value=value, at=time.time())
        return value


def hint(value):
    return {"off": "Turn on Apple Intelligence in System Settings (free, stays on this Mac) and I can try open questions like this.",
            "downloading": "Apple's on-device AI is still downloading. Try again later."}.get(value, "")


def ask(question, facts, history=()):
    prompt = "FACTS\n" + "\n".join("- " + f for f in facts or ["No piece is open."])
    for h in list(history)[-3:]:
        prompt += f"\n\nEarlier question: {str(h.get('q'))[:200]}\nEarlier answer: {str(h.get('a'))[:300]}"
    prompt += "\n\nQUESTION\n" + question
    try:
        done = subprocess.run([str(TOOL)], input=json.dumps({"system": SYSTEM, "prompt": prompt}), capture_output=True, timeout=60, text=True)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip()[:1500] or None if done.returncode == 0 else None
