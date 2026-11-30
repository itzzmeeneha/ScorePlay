"""Adding written marks (tempo, words, jumps) to a bar."""
from lxml import etree

JUMPS = {"segno": "Segno", "coda": "Coda", "tocoda": "To Coda", "dalsegno": "D.S.", "dacapo": "D.C.", "fine": "Fine"}


def _direction(m, place, after=False):
    d = etree.Element("direction", placement=place)
    notes = m.findall("note")
    if notes and after:
        notes[-1].addnext(d)
    elif notes:
        notes[0].addprevious(d)
    else:
        m.append(d)
    return d


def add_words(m, text, place="below"):
    d = _direction(m, place)
    etree.SubElement(etree.SubElement(d, "direction-type"), "words", {"font-style": "italic"}).text = text
    return d


def set_tempo(m, bpm):
    for d in m.findall("direction"):
        if d.find("direction-type/metronome") is not None:
            m.remove(d)
    d = _direction(m, "above")
    met = etree.SubElement(etree.SubElement(d, "direction-type"), "metronome")
    etree.SubElement(met, "beat-unit").text = "quarter"
    etree.SubElement(met, "per-minute").text = f"{bpm:g}"
    etree.SubElement(d, "sound", tempo=f"{bpm:g}")


def add_jump(m, kind, text=None):
    """D.S., Coda and friends. The sound element is what the performer follows."""
    clear_jump(m, kind)
    d = _direction(m, "above", kind in ("dalsegno", "dacapo", "tocoda", "fine"))
    t = etree.SubElement(d, "direction-type")
    if kind in ("segno", "coda"):
        etree.SubElement(t, kind)
    else:
        etree.SubElement(t, "words").text = text or JUMPS[kind]
    etree.SubElement(d, "sound", {kind: "yes" if kind in ("dacapo", "fine") else "1"})


def clear_jump(m, kind=None):
    for d in m.findall("direction"):
        s = d.find("sound")
        if s is not None and any(k in JUMPS and (kind is None or k == kind) for k in s.attrib):
            m.remove(d)
