"""A small language for writing short pieces of music as text.

Each bar is a short string:  "c5:8 d5:8 r:4"  means C5 eighth, D5 eighth, quarter rest.
[c4,e4,g4] is a chord. After the length come marks:  . staccato  > accent  - tenuto
( slur starts  ) slur ends  ^ fermata  ~ trill  ? mordent
"{mf}" sets loudness, "{<}" "{>}" "{!}" open and close hairpins, "{ped}" "{*}" pedal,
"{w:rit.}" writes words. More marks: ! staccatissimo, A strong accent, % mordent, $ turn, @ rolled chord, t and T tie.
"""
LEN = {"1": (16, "whole"), "2": (8, "half"), "4": (4, "quarter"), "8": (2, "eighth"), "16": (1, "16th")}


def direction(tok, staff):
    st = f"<staff>{staff}</staff>"
    if tok == "<" or tok == ">":
        body = f'<wedge type="{"crescendo" if tok == "<" else "diminuendo"}"/>'
    elif tok == "!":
        body = '<wedge type="stop"/>'
    elif tok == "ped":
        body = '<pedal type="start" line="no" sign="yes"/>'
    elif tok == "*":
        body = '<pedal type="stop" line="no" sign="yes"/>'
    elif tok.startswith("w:"):
        return f'<direction placement="above"><direction-type><words font-style="italic">{tok[2:]}</words></direction-type>{st}</direction>'
    else:
        body = f"<dynamics><{tok}/></dynamics>"
    return f'<direction placement="below"><direction-type>{body}</direction-type>{st}</direction>'


def bar(text, staff, voice, drums):
    out, total = "", 0
    for tok in text.split():
        if tok.startswith("{"):
            out += direction(tok[1:-1].replace("_", " "), staff)
            continue
        head, rest = tok.split(":")
        grace = head.startswith("'")
        head = head.lstrip("'")
        digits = "".join(ch for ch in rest if ch.isdigit())
        marks = rest[len(digits):]
        dur, name = LEN[digits]
        dot = "d" in marks
        dur = dur * 3 // 2 if dot else dur
        for i, p in enumerate(head.strip("[]").split(",")):
            out += "<note>" + ("<grace/>" if grace else "") + ("<chord/>" if i else "")
            if p == "r":
                out += "<rest/>"
            else:
                x = p.endswith("x")
                p = p.rstrip("x")
                step, alter, octv = p[0].upper(), p.count("#") - p.count("b", 1), p[-1]
                tag = ("unpitched", "display-step", "display-octave") if drums else ("pitch", "step", "octave")
                out += f"<{tag[0]}><{tag[1]}>{step}</{tag[1]}>" + (f"<alter>{alter}</alter>" if alter else "")
                out += f"<{tag[2]}>{octv}</{tag[2]}></{tag[0]}>"
            out += "" if grace else f"<duration>{dur}</duration>"
            out += ('<tie type="stop"/>' if "T" in marks else "") + ('<tie type="start"/>' if "t" in marks else "")
            out += f"<voice>{voice}</voice><type>{name}</type>" + ("<dot/>" if dot else "")
            if p != "r" and drums:
                out += "<stem>up</stem>" + ("<notehead>x</notehead>" if x else "")
            out += f"<staff>{staff}</staff>"
            art = "".join(f"<{t}/>" for c, t in {".": "staccato", ">": "accent", "-": "tenuto", "!": "staccatissimo", "A": "strong-accent"}.items() if c in marks)
            orn = "".join(f"<{t}/>" for c, t in {"~": "trill-mark", "?": "inverted-mordent", "%": "mordent", "$": "turn"}.items() if c in marks)
            if i == 0 or "@" in marks or "t" in marks or "T" in marks:
                body = ('<tied type="stop"/>' if "T" in marks else "") + ('<tied type="start"/>' if "t" in marks else "") + ('<slur type="stop"/>' if ")" in marks else "") + ('<slur type="start"/>' if "(" in marks else "")
                body += f"<ornaments>{orn}</ornaments>" if orn else ""
                body += f"<articulations>{art}</articulations>" if art else ""
                body += "<fermata/>" if "^" in marks else ""
                body += "<arpeggiate/>" if "@" in marks else ""
                out += f"<notations>{body}</notations>" if body else ""
            out += "</note>"
        total += 0 if grace else dur
    return out, total


def score(title, composer, parts, tempo, word, key=0, time=(4, 4), barlines=None, pickup=False):
    barlines = barlines or {}
    x = f'<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"><work><work-title>{title}</work-title></work>'
    x += f'<identification><creator type="composer">{composer}</creator></identification><part-list>'
    for i, p in enumerate(parts):
        ch = 10 if p.get("drums") else i + 1
        x += f'<score-part id="P{i+1}"><part-name>{p["name"]}</part-name><score-instrument id="P{i+1}-I"><instrument-name>{p["name"]}</instrument-name></score-instrument>'
        x += f'<midi-instrument id="P{i+1}-I"><midi-channel>{ch}</midi-channel><midi-program>{p["program"]}</midi-program></midi-instrument></score-part>'
    x += "</part-list>"
    for i, p in enumerate(parts):
        x += f'<part id="P{i+1}">'
        for b in range(len(p["staves"][0])):
            number = b if pickup else b + 1
            x += f'<measure number="{number}"' + (' implicit="yes"' if pickup and b == 0 else "") + ">"
            left = barlines.get((b, "left"))
            x += f'<barline location="left">{left}</barline>' if left else ""
            if b == 0:
                x += f'<attributes><divisions>4</divisions><key><fifths>{key}</fifths></key><time><beats>{time[0]}</beats><beat-type>{time[1]}</beat-type></time><staves>{len(p["staves"])}</staves>'
                for ci, c in enumerate(p["clefs"]):
                    sign, line = c[:-1], c[-1]
                    octv = ""
                    if c == "G8":
                        sign, line, octv = "G", "2", "<clef-octave-change>-1</clef-octave-change>"
                    x += f'<clef number="{ci+1}"><sign>{sign}</sign><line>{line}</line>{octv}</clef>'
                x += "</attributes>"
                if i == 0:
                    x += f'<direction placement="above"><direction-type><words font-weight="bold">{word}</words></direction-type><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{tempo}</per-minute></metronome></direction-type><sound tempo="{tempo}"/></direction>'
            for s, staff in enumerate(p["staves"]):
                body, total = bar(staff[b], s + 1, 1 + s * 4, p.get("drums"))
                want = 16 * time[0] // time[1]
                assert total == want or b in (0, len(p["staves"][0]) - 1) or barlines.get((b, "right")), (title, b, s, total)
                x += (f"<backup><duration>{total}</duration></backup>" if s else "") + body
            right = barlines.get((b, "right"))
            if right or b == len(p["staves"][0]) - 1:
                x += f'<barline location="right">{right or "<bar-style>light-heavy</bar-style>"}</barline>'
            x += "</measure>"
        x += "</part>"
    return x + "</score-partwise>"


