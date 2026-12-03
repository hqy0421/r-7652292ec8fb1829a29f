# ScoreEdition

ScoreEdition is a small desktop score editor for producing individual rehearsal parts. The bundled Reed Study is synthetic and includes three voices, changing meters, a repeat with first and second endings, a straight repeat, a correction, and a signed proof using the earlier revision.

## Start

Use Python 3.11 or newer with Tkinter. On Debian or Ubuntu install the matching Tk package, usually `python3-tk`. The desktop needs a display. The core and unit tests use only the standard library.

```sh
python -m scoreedition
python -m scoreedition samples/reed-study.score.json
python -B -m unittest discover -s tests -v
```

The desktop workflow test skips when Tk or a display is unavailable. On a headless Linux host with Tk and Xvfb installed, run `xvfb-run -a python -B -m unittest discover -s tests -v` to include the desktop test.

## Rehearsal and editing

1. In **Working revision**, select a performance occurrence. The score preview points to its written bar or exact performed occurrence, depending on **Performed order**.
2. Select **Edit measure** to change one bar. Use note tokens such as `Bb4:1 A4:1 G4:2` and `R:3/2` for rests. The suffix is a number of quarter beats. Every voice must fill its meter. A label is the unique written reference. The rehearsal mark is optional and the source reference and correction reason are required.
3. Under **Score**, insert a bar after the selected measure or set a repeat from it. An ordinary repeat needs only its last written label and number of passes. For alternate endings enter inclusive label ranges in pass order such as `3:3, 4:4`. They form a contiguous tail following a shared body. Repeat regions are disjoint.
4. Change **Voice**, set **Semitones**, and press Enter to refresh a manually typed shift. Select **Performed order** for a fully unfolded part. Choose **Publish** to give the current revision and part settings a stable name.
5. Open a signed edition from the selector. Its old performance route, notes and rehearsal marks remain available after corrections to the working score. Use **Export MusicXML** for the selected part or **Save print score** for self-contained HTML that opens and prints in a browser. Save the project to preserve release names and revision history.

**Project → New score** starts a short blank manuscript with user-defined voice names. **Project → Open project** loads ScoreEdition JSON. Save As preserves every correction and signed release. The supplied example is opened as an unsaved project so a local editing session can be saved to a separate path.

The baseline supports independent monophonic voice lines, unpitched rests, a treble staff, straight semitone shifts and written or performed single-part export. Voice names identify musical lines. A selected transposition changes the written notes in that part. Print SVG and the desktop canvas use the same measure drawing data.


## Editorial tools

- **Score → Correct title or tempo** edits the shared score settings. **Correct manuscript references** gathers bars across multiple search filters, previews the changes and records them together with one editorial reason.
- **Review → Compare revisions** finds written and performed changes and shows the original and revised voice lines. **Manuscript concordance** searches source references and opens an exact performed occurrence.
- **Review → Inspect performed route** shows repeat transitions, beats and elapsed time. **Ensemble coverage** compares occupied and silent durations and register overlap by passage.
- **Review → Proof selected part** checks register, leaps and unusually long phrases. Choose the working or a signed edition before opening it.
- **Review → Rehearsal guide** selects a performed passage and exports WAV, MIDI and a cue CSV at a chosen fixed speed. Set count-in and accompaniment controls before exporting.
- **Review → Signed edition library** opens prior signed releases and compares them with the working score. **Audit project** checks release references and revision history before delivery. **Bundle signed editions** exports selected MusicXML, HTML, cue CSV and MIDI files together with a manifest. **Inspect rehearsal ZIP** verifies that every listed file matches its manifest and reports missing or unlisted files.

Reports open beside the score and preserve the revision selected when they were opened. Their tables can be exported as CSV.
