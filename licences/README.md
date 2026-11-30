# Parts made by other people

| Part | Where | Licence |
| --- | --- | --- |
| Verovio 6.4.1 (RISM Digital Center), draws the score. Source: https://github.com/rism-digital/verovio | `static/vendor/verovio-toolkit-wasm.js`, unmodified | LGPL-3.0 |
| SpessaSynth 4.4 (with stb-vorbis). Source: https://github.com/spessasus | `static/vendor/spessasynth*.js`, bundled | Apache-2.0 |
| fflate, inside the SpessaSynth bundle | same | MIT |
| GeneralUser GS 2.0.3 by S. Christian Collins | `static/sounds/GeneralUser-GS.sf2`, unmodified | Its own licence, see the file |
| Bodoni Moda, Atkinson Hyperlegible Next | `static/fonts/` | SIL OFL 1.1 |
| homr, reads pictures of music. Source: https://github.com/liebharc/homr | Not included; installed by `requirements.txt` | AGPL-3.0 |
| Pyodide 0.29.0 (Python in the browser) and lxml | Website only, loaded from jsDelivr | MPL-2.0, BSD-3-Clause |
| mido, packaging | Website only, inside `py/scoreplay.zip` with their licences | MIT, Apache-2.0 or BSD |

Flask, waitress, lxml, mido and homr's own helpers are also installed separately under their own licences.
