"""
Corrections that follow from the rules of notation and are safe to make without asking.

Each rule earned its place: testing/ measures how many mistakes it repairs and how many
right notes it spoils. A rule that spoils more than a handful does not belong here.
"""
from lxml import etree


def pitch_of(n):
    p = n.find("pitch")
    if p is None:
        return None
    return p.findtext("step"), int(float(p.findtext("alter") or 0)), int(p.findtext("octave"))


def tied(n, kind):
    return any(t.get("type") == kind for t in n.findall("tie"))


def add_tie(n, kind):
    if tied(n, kind):
        return False
    t = etree.Element("tie", type=kind)
    spots = n.findall("tie") or [n.find("duration")]
    if spots[-1] is None:
        return False
    if kind == "stop" and n.findall("tie"):
        spots[0].addprevious(t)
    else:
        spots[-1].addnext(t)
    nt = n.find("notations")
    if nt is None:
        nt = etree.Element("notations")
        for after in ("beam", "staff", "notehead", "stem", "accidental", "dot", "type", "voice", "duration"):
            found = n.findall(after)
            if found:
                found[-1].addnext(nt)
                break
    etree.SubElement(nt, "tied", type=kind)
    return True


def events(part):
    """Every chord in a part: [bar number, start, length, staff, voice, [notes]] on the whole-piece timeline."""
    out, base, div = [], 0.0, 1.0
    for mi, m in enumerate(part.findall("measure")):
        pos = far = 0.0
        for el in m:
            if el.tag == "attributes":
                div = float(el.findtext("divisions") or div)
            elif el.tag in ("backup", "forward"):
                pos += float(el.findtext("duration")) / div * (1 if el.tag == "forward" else -1)
            elif el.tag == "note":
                if el.find("chord") is not None and out:
                    out[-1][5].append(el)
                    continue
                grace = el.find("grace") is not None
                d = 0 if grace else float(el.findtext("duration") or 0) / div
                out.append([mi, base + pos, d, el.findtext("staff") or "1", el.findtext("voice") or "1", [el]])
                pos += d
            far = max(far, pos)
        base += far
    return out


def hold_whole_chords(root):
    """When one note of a chord is tied into the next chord, its common notes are held too."""
    done = []
    for part in root.findall("part"):
        starts = {}
        all_events = [e for e in events(part) if e[2] > 0 and pitch_of(e[5][0])]
        for e in all_events:
            starts.setdefault((e[3], round(e[1], 3)), []).append(e)
        for e in all_events:
            mine = {pitch_of(n): n for n in e[5]}
            lead = [p for p, n in mine.items() if tied(n, "start")]
            if not lead or len(mine) < 2:
                continue
            for nxt in starts.get((e[3], round(e[1] + e[2], 3)), []):
                theirs = {pitch_of(n): n for n in nxt[5]}
                if not any(p in theirs and tied(theirs[p], "stop") for p in lead):
                    continue
                for p, n in mine.items():
                    if p in theirs and not tied(n, "start"):
                        add_tie(n, "start")
                        add_tie(theirs[p], "stop")
                        done.append((theirs[p], "tie"))
    return done


def join_loose_ties(root):
    """A note marked as the end of a tie, whose beginning was not marked, belongs to the same note before it."""
    done = []
    for part in root.findall("part"):
        ends, all_events = {}, [e for e in events(part) if e[2] > 0]
        for e in all_events:
            for n in e[5]:
                if pitch_of(n):
                    ends.setdefault((e[3], pitch_of(n), round(e[1] + e[2], 3)), []).append(n)
        for e in all_events:
            for n in e[5]:
                if pitch_of(n) and tied(n, "stop"):
                    before = ends.get((e[3], pitch_of(n), round(e[1], 3)), [])
                    if before and not any(tied(b, "start") for b in before):
                        add_tie(before[0], "start")
                        done.append((n, "tie"))
    return done


def close_tied_gaps(root):
    """A tie joins neighbours. If the first note stops too early, it was read too short: let it last."""
    from .repair import set_length
    done = []
    for part in root.findall("part"):
        div = 1.0
        divs = {}
        for mi, m in enumerate(part.findall("measure")):
            for a in m.findall("attributes/divisions"):
                div = float(a.text)
            divs[mi] = div
        all_events = [e for e in events(part) if e[2] > 0 and pitch_of(e[5][0])]
        for e in all_events:
            stops = [pitch_of(n) for n in e[5] if tied(n, "stop")]
            if not stops:
                continue
            for b in all_events:
                end = b[1] + b[2]
                if b[0] != e[0] or b[3] != e[3] or not .05 < e[1] - end <= 1.01:
                    continue
                if not any(pitch_of(n) in stops and tied(n, "start") for n in b[5]):
                    continue
                # only if the gap really is empty in that voice
                inside = [x for x in all_events if x[3] == b[3] and x[4] == b[4] and x is not b and end - .01 <= x[1] < e[1] - .01]
                after = b[5][-1].getnext()
                gap = e[1] - end
                if inside or after is None or after.tag != "forward":
                    continue
                have = float(after.findtext("duration")) / divs[b[0]]
                if have < gap - .01:
                    continue
                for n in b[5]:
                    set_length(n, b[2] + gap, divs[b[0]])
                if have - gap < .01:
                    after.getparent().remove(after)
                else:
                    after.find("duration").text = str(int(round((have - gap) * divs[b[0]])))
                done.append((b[5][0], "length"))
                b[2] += gap
                break
    return done


def apply(root):
    """Run every safe rule. Returns [(note, what)] for what changed, and marks the notes."""
    done = close_tied_gaps(root) + join_loose_ties(root) + hold_whole_chords(root)
    for n, what in done:
        n.set("ai", what)
    return done
