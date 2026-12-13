# Arranger Keyboard v1.2.0

Expands the built-in voice catalog to 20 instruments in every voice category.

## What's new in v1.2.0

* **200 built-in instruments** — 20 in every Yamaha-style category (PIANO, ELECTRIC PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD, OTHER). They appear in every voice selector: the VOICE 1 / VOICE 2 menus, the style editor's track voice pickers and the chord-comp voice, with the existing search and category navigation.
* **Two built-in sound sources, no downloads required**:
  * 147 instruments are real samples from the macOS General MIDI sound bank (`gs_instruments.dls`), addressed by program and per-program variation (e.g. detuned grand pianos, 60s electric piano, church organ variations, funk guitars, synth brass stacks).
  * 53 instruments are rendered by a new built-in synthesis engine (`synthrecipes.py`) covering characters the GM bank lacks: upright/digital/lo-fi/house pianos, Rhodes, Wurlitzer and Clavinet electric pianos, Hammond B3 with Leslie, Farfisa and transistor organs, precision/Moog/Reese/acid basses, cornet and brass ensembles, melodica, didgeridoo, kazoo and more.
* Instrument list sourced from the [plugins4free.com](https://plugins4free.com/instruments/) free-instrument catalog (scraped into `tools/plugins4free_catalog.json`); the plugins themselves are **not** redistributed — every voice is synthesized or sampled by the app's own built-in engines, so nothing extra has to be installed and no third-party binaries are bundled.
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
