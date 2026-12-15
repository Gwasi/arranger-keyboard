# Arranger Keyboard v1.2.0

Expands the built-in voice catalog to 20 instruments in every voice category.

## What's new in v1.2.0

* **200 built-in instruments** — 20 in every Yamaha-style category (PIANO, ELECTRIC PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD, OTHER). They appear in every voice selector: the VOICE 1 / VOICE 2 menus, the style editor's track voice pickers and the chord-comp voice, with the existing search and category navigation.
* **Two built-in sound sources, no downloads required**:
  * 147 instruments are real samples from the macOS General MIDI sound bank (`gs_instruments.dls`), addressed by program and per-program variation (e.g. detuned grand pianos, 60s electric piano, church organ variations, funk guitars, synth brass stacks).
  * 53 instruments are rendered by a new built-in synthesis engine (`synthrecipes.py`) covering characters the GM bank lacks: upright/digital/lo-fi/house pianos, Rhodes, Wurlitzer and Clavinet electric pianos, Hammond B3 with Leslie, Farfisa and transistor organs, precision/Moog/Reese/acid basses, cornet and brass ensembles, melodica, didgeridoo, kazoo and more.
* Instrument list sourced from the [plugins4free.com](https://plugins4free.com/instruments/) free-instrument catalog (scraped into `tools/plugins4free_catalog.json`); the plugins themselves are **not** redistributed — every voice is synthesized or sampled by the app's own built-in engines, so nothing extra has to be installed and no third-party binaries are bundled.
* **Per-tab knob strip at the bottom-left**: each track tab (`BASS`, `MELODY`, `MELODY 2`, `PHRASE`) now owns a row of rotary knobs under the piano roll (drag vertically or wheel; Shift = fine) with `GAIN` (track volume; BASS 0–200%, others 0–100%), `REVERSE` (0–200% reverse blend), `ECHO`, `TIMES` (echo repeats), `ROOM` (0–100% reverb amount), `ATTACK` and `RELEASE`. Echo/room are per-track tempo-synced sends, release scales ring-out, attack/reverse shape the built-in synth voices. Everything is saved with the style.
* **Per-tab Hi/Mid/Low EQ**: three vertical sliders (`HI`, `MID`, `LOW`, ±12 dB) on the left side of the piano roll shape the selected track tab — a low shelf around 120 Hz, a parametric mid around 900 Hz and a high shelf around 5 kHz. Drag the handles or wheel over a slider for 1 dB steps; each gesture is undoable, tabs keep independent curves and the values are saved with the style. The EQ lives in a 3-band `AVAudioUnitEQ` inside each track's FX chain, and affected voices are automatically routed through it.
* **Recording hardening**: the output tap now adapts to the audio device's sample rate (44.1/48/96 kHz) and sanitizes invalid buffers — NaN or uninitialized samples from a broken audio-daemon state are replaced with silence rather than written to disk as noise, so a take always produces a usable file.
* **Chord-sync part re-strike**: changing chords while a style plays now re-voices sustaining parts instantly *and* re-strikes each part's most recent note — bass, comp, melody, melody 2 and phrase all get a short grace re-hit (0.25–0.3 s) on the new chord, so fast chord switches are followed by every part immediately instead of waiting for the next composed grid note (which in sparse styles like half-bar comps could be half a bar).
* **Permanent chord-follow windows**: the re-strike eligibility window is now tempo-scaled, part-aware *and* pattern-aware — a phrase-driven note track stays eligible for one bar, chord-driven bass/comp for two bars (clamped for extreme tempos), and each part's window is widened to at least its own longest note gap in the current section (capped at 12 s). Audited across all built-in and saved styles: slow-tempo endings and sparse phrase/melody lines (e.g. 4.5 s phrase rests, 7.4 s ending bass rests) now follow chord changes like dense styles do, while silence longer than a part's pattern cycle still stays silent instead of ghosting.
* **Softer partial reverse + Clear FX**: partial `REVERSE` blends weight the reversed layer down towards the note end, so it no longer slams shut as a hard-cut swell that read as an echo "delay" after every note (this affected saved styles carrying reverse values); the forward note keeps its natural decay. A new `CLR FX` button above the strip resets the selected tab's FX knobs to defaults in one undoable click, so styles carrying old echo/room/reverse values can be cleaned instantly.
* Catalog validation tooling: `tools/validate_builtin_registry.py` checks the 20-per-category layout, bank-slot uniqueness and that every voice loads and renders; `tools/validate_dls_variants.py` load-tests all 226 melodic instruments in the system bank.
* Saved songs and styles are unaffected: existing voice keys keep working, and new voice keys can be stored in songs and user styles like any other voice.

## Included from v1.1.0

* **Audio recording**: record the full mix (styles, drums, voice layers and effects) as a stereo WAV from the LCD's record button.

## Included from v1.0.0

* Live arranger styles with Main A/B, Intro, Fill and Ending, single- and multi-finger chord detection, two layered melody voices with Yamaha-style voice categories, harmony, and a 48-key on-screen keybed.
* Full-screen style editor: drum step sequencer, chord comp, four note tracks (Bass, Melody, Melody 2, Phrase), timeline/paste, marquee selection, copy/cut/paste, crosshair, zoom and scrollbar.
* Drums: 27 bundled SF2 kits, 59 named style presets, per-lane volume, per-piece kit borrowing, custom audio files, and per-note volumes controlled with the mouse wheel.
* Yamaha `.sty/.prs/.sst/.bcs` import including CASM channel maps and background melody extraction.
* Plugin manager for Audio Units and VST3 instruments with category assignment, preview, parameter editing and native VST3 windows.
* MIDI controller input with sustain, transport CC mappings and hot-plug detection.
* Configurable keyboard shortcuts, song library, saved user styles and full Unicode font support.

See `TUTORIAL.md` for an illustrated walkthrough of every feature.

## Requirements

macOS (Apple Silicon build), Python 3.9+ only needed when running from source. The bundled `.app` is self-contained.

## Credits

Bundled SoundFonts: FluidR3 GM (MIT), GeneralUser GS (license v2.0), ChaosBank (CC0). Full details in `arranger_keyboard/drumkits/DRUMKIT_LICENSE.md`. Built-in instrument catalog: instrument types sourced from the plugins4free.com directory (no plugin binaries are bundled); sounds come from the macOS system General MIDI bank and the app's built-in synthesis engine.
