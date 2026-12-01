# Arranger Keyboard v1.0.0

First public release of the macOS arranger workstation.

## Highlights

* Live arranger styles with Main A/B, Intro, Fill and Ending, single- and multi-finger chord detection, two layered melody voices with Yamaha-style voice categories, harmony, and a 48-key on-screen keybed.
* Full-screen style editor: drum step sequencer, chord comp, four note tracks (Bass, Melody, Melody 2, Phrase), timeline/paste, marquee selection, copy/cut/paste, crosshair, zoom and scrollbar.
* Drums: 27 bundled SF2 kits from FluidR3 GM, GeneralUser GS and ChaosBank, 59 named style presets, per-lane volume, per-piece kit borrowing, custom audio files, and per-note volumes controlled with the mouse wheel.
* Yamaha `.sty/.prs/.sst/.bcs` import including CASM channel maps and background melody extraction.
* Plugin manager for Audio Units and VST3 instruments with category assignment, preview, parameter editing and native VST3 windows.
* MIDI controller input with sustain, transport CC mappings and hot-plug detection.
* Configurable keyboard shortcuts, song library, saved user styles and full Unicode font support.

See `TUTORIAL.md` for a illustrated walkthrough of every feature.

## Requirements

macOS (Apple Silicon build), Python 3.9+ only needed when running from source. The bundled `.app` is self-contained.

## Credits

Bundled SoundFonts: FluidR3 GM (MIT), GeneralUser GS (license v2.0), ChaosBank (CC0). Full details in `arranger_keyboard/drumkits/DRUMKIT_LICENSE.md`.
