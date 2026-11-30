# Scoreplay

A sheet music reader you can listen to. It runs only on your Mac.

## Use it online

https://itzzmeeneha.github.io/ScorePlay/ plays MusicXML and MIDI in any visitor's browser: the Python runs there
too (Pyodide), so there is no server and files are never uploaded. Reading PDFs and photos needs the app below.
Visitors can also play the pieces the owner has published, and add their own MusicXML or MIDI privately.

## Publish a piece (owner only)

1. Start Scoreplay on the Mac and upload the PDF or photo. Once, press **Open my website** there: it adds an
   **Upload a PDF or photo** button to the website in that browser, which opens the app.
2. Check the notes, open **Publish**, write the credit, tick that you may share it, and press **Publish to website**.
3. **Take it off the website** withdraws it.

Publishing uses the owner's own GitHub sign-in and is switched on with `git config scoreplay.publish true`.
To update the website after changing code: `.venv/bin/python -c "from reader import publish; from pathlib import Path; from reader.library import Library; l = Library.__new__(Library); l.base = Path('data'); publish.push(l)"`

## Start it

Double-click `start.command`, or run:

```bash
./start.command
```

Then open http://127.0.0.1:5151. Press Ctrl+C in the Terminal window to stop.

## Use it

| I want to | Do this |
| --- | --- |
| Add music | Drop in a PDF, photo, MusicXML or MIDI file |
| Play or pause | Space |
| Go one note at a time | Left and right arrow keys |
| Hear one note | Click it |
| Change speed | Drag the brass weight |
| Loop a hard bar | Click an empty spot in the bar, then "Loop this bar" |
| Practise one hand | Right / Both / Left |
| Make the music wait for me | "Wait for me", then play the green keys (or a MIDI keyboard in Chrome) |
| Switch between my page and the redrawn copy | My page / Clean copy |
| Hide or change the note bubbles | Note names |
| Show or hide the moving red line | Reading, then "Show the moving line" |
| See only one line at a time | Reading, then "Focus on one line" |
| Fix a wrong note | Fix notes, click the note, use the buttons or A to G and the up/down arrows |
| Rename a piece | Click its title |

## How good is the reading?

- MusicXML and MIDI files are not guessed: the notes come straight from the file.
- PDFs and photos are read by an AI (homr) and can contain mistakes. Compare with your page.
- It reads notes, rhythm, slurs, loudness letters, accents, repeats and endings.
- It also reads tempo numbers, rit., D.S., D.C., To Coda, Coda and Fine when they are printed as words.
- It does not read hairpins (< >), pedal or the segno sign (add those in Fix notes), or octave lines (8va).
- A dashed bubble could not be matched to a printed note, so check it (some are fine). Fix notes lists them.
- Drum pages from pictures are weak (about 3 in 4 hits right in testing). Guitar tab and handwriting are not supported. For those, use MusicXML or MIDI.
- For a scanned guitar, bass or drum page, choose the instrument in Instruments. That also fixes the octave.

## How it works (Python first)

| File | Job |
| --- | --- |
| `app.py` | The web server. Start reading here. |
| `reader/performer.py` | Turns the score into exact times, lengths and loudness |
| `reader/importer.py` | Opens MusicXML and MIDI files |
| `reader/scanner.py` | Runs the AI on PDFs and photos |
| `reader/repair.py` | Mends bars that came out too long |
| `reader/locator.py`, `reader/placer.py` | Find the printed notes and tie bubbles to them |
| `reader/publish.py`, `build_site.py` | Put chosen pieces on the public website |
| `reader/service.py` | Answers the page, in the app and on the website |
| `reader/editor.py`, `reader/marks.py` | Corrections, tempo, jumps |
| `reader/library.py` | Saves your pieces in `data/` |
| `static/` | The page you see (HTML, CSS, JavaScript). The collage look is `collage.css` |
| `make_art.py` | Draws the halftone pictures and torn paper in `static/art/` |

Easy things to try changing: the `LEVEL` numbers (how loud p, mf, f are), `TEMPO_WORDS`
(how fast Allegro is), or the staccato `factor`, all in `reader/performer.py`. Restart to hear it.

## Licence

Copyright (C) 2026 Neha N. Scoreplay is free software under the GNU Affero General Public License v3.0: see `LICENSE`.
You may use, share and change it, but if you share it or run it as a website you must also share your source under
the same licence. It comes with no warranty. Parts made by other people keep their own licences: see `licences/`.
The starter pieces are by long-dead composers or written for this app.

## Ask and check

Open **Ask and check** and type a question about music, a mark, the app or your piece. Facts about the piece and
theory are worked out by rule (`reader/ask.py`, `reader/knowledge.py`); if it doesn't know, it says so. If Apple
Intelligence is switched on, open questions go to the AI built into macOS 26 (free, stays on this Mac) and are
labelled, because that AI can be wrong. **Marks** lets you hear each mark: the same notes without it and with it.

For scanned pieces the checker reads every page three times, lets the readings vote, and applies safe tie and 8va rules.

| File | Job |
| --- | --- |
| `reader/theory.py` | Grade 1-8 theory as rules |
| `reader/tutor.py` | Works out key and harmony for each bar |
| `reader/ask.py`, `reader/knowledge.py` | Answers questions |
| `reader/ondevice.py` | The optional AI built into macOS |
| `reader/examples.py`, `reader/notation.py` | The playable examples in Marks |
| `reader/second.py` | Extra readings and the vote |
| `reader/rules.py` | Safe notation rules |
| `testing/` | The tests. `theory_exam.py` and `final.py` can be rerun |

Results on 15 pieces never used for tuning, each as a PDF and as a simulated phone photo (30 tests,
20,132 notes): wrong plus missing notes fell from 486 to 399. 7 tests improved, 20 stayed the same,
3 got worse. Note accuracy (F1) 98.79% to 99.01%. Nearly all of that came from voting; the rules alone
made no net difference on unseen pieces (486 to 487). A 16th piece, Diabelli Op.149 no.1, was left out because
it is a four-hands duet and the true MIDI plays both players at once; there errors went from 533 to 623.
A small trained model and "copy the matching bar" were tried and rejected: see `testing/rejected/`.
