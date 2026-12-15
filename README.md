# Arranger Keyboard

**[Release Notes](RELEASE_NOTES.md)** | **[Tutorial](TUTORIAL.md)** | **[License](#license)**

A macOS arranger-keyboard workstation built with Python, Pygame and Apple's General MIDI sound bank. Play arranger styles live with chords, or edit every part of a style in a full-screen editor.

![Arranger Keyboard main window](assets/screenshot-app.png)

![Style editor with piano roll](assets/screenshot-editor.png)

**New here?** Read the [complete tutorial with screenshots](TUTORIAL.md).

## Features

### Playing live

* **Arranger styles** with `INTRO`, `MAIN A`, `MAIN B`, `FILL` and `ENDING` sections. Switching A/B plays the fill first; `SYNC START` waits for a chord before starting.
* **Chord detection**: two-key root + quality in the left-hand C2–D3 zone, or single-finger mode with a toggle on the LCD. Three or more held keys are read as a fingered chord. The LCD always shows the **C chord family** (transposing changes pitch, not the displayed chord letter).
* **48-key keybed** (C2–B5). Left hand plays chords; the right hand plays two independent melody layers — **VOICE 1** and **VOICE 2** — at the same time. Each box on the LCD has its own voice selector and volume slider; VOICE 2 starts muted at 0%, so raise its slider to add the second layer. Voices are organized into Yamaha-style categories (PIANO, ELECTRIC PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD, OTHER) in a two-level menu: click VOICE 1 or VOICE 2, choose a category, then choose an instrument. The current category is shown in the voice box. Every category ships **20 built-in instruments** (200 in total — grands, uprights, harpsichords, Rhodes/Wurlitzer/Clavinet electric pianos, Hammond and pipe organs, steel/nylon/electric guitars, slap and synth basses, orchestral strings, choirs, brass sections, winds, world instruments, synth leads and pads). Built-ins are backed by the macOS General MIDI sound bank and a built-in synthesis engine, so they work offline with no plugins installed; the WIND category additionally includes the four saxophones (General MIDI programs 64–67) and any wind/plug-in voices you add. Plugin voices show a small **UI** button in their box. The `HARMONY` toggle sits next to the ACMP indicator in the chord card and adds a fifth above right-hand notes in both layers.
* **Computer keyboard**: `Z–M` for the chord zone, `Q–P` for melody, `Space` to start/stop, `Esc` to quit. Use **KEY SETTINGS** in the top bar to assign your own keys to main volume up/down, ACMP, SYNC START, START/STOP, INTRO, MAIN A, MAIN B, FILL and ENDING. Click a control and press the key you want; bindings are saved in `~/Library/Application Support/Arranger Keyboard/key_bindings.json`.
* **MIDI controller input** (CoreMIDI via `pygame.midi`): the first available external MIDI input is auto-detected at startup and rescanned every 2 seconds, so controllers can be plugged in while the app runs. Note On/Off with velocity, sustain pedal (CC64) and all-notes-off (CC120/123) are supported. CC values ≥64 trigger: `20` ending, `21` start, `22` sync, `24` fill, `25` main A, `26` main B. The bottom status line shows `MIDI: <device name>` with a green LED when connected.
* **Mixer**: master volume **0–200%**, per-voice volumes (inside the VOICE 1 / VOICE 2 boxes), MELODY / COMP / PAD / BASS part levels, TEMPO and TRANSPOSE fields. Drag a voice slider or scroll over it to set the level; click an LCD value to type, and use knobs/fields with drag or wheel.
* **Effects**: REVERB, CHORUS and SUSTAIN knobs. `ALL NOTES OFF` is a panic button.
* **Song library**: save, load, rename and delete complete songs in the right-hand panel. Saved songs include style, tempo, transpose, both voices and their levels, harmony and mixer state.
* **Audio recording**: click the red **record** button beside `REC :` in the LCD's bottom-right corner to arm recording, then press **START** — capture begins as soon as playback starts. Press **STOP** to finish. The full mix (styles, drums, voice layers and effects) is saved as a stereo WAV file to `~/Documents/Arranger Keyboard/Performance YYYY-MM-DD HH-MM-SS.wav`.

### Style editor

Open with **STYLE EDITOR** on the main screen. Every section (`INTRO`, `MAIN A`, `MAIN B`, `FILL`, `ENDING`) has the same tracks.

* **Drum step sequencer**: KICK, SNARE, RIM, HAT, OPEN HAT and CRASH lanes. Click/drag to paint, right-click to erase. Each lane has its own volume slider (drag, click, right-click to mute, mouse wheel to nudge).
* **CHORD COMP** lane with selectable voice and note length.
* **Piano roll** for four note tracks — **BASS**, **MELODY**, **MELODY 2**, **PHRASE** — each with its own instrument voice. Voice selection uses the same category → instrument submenu as the main screen, with a searchable field that finds instruments directly (e.g. type “sax”). The roll covers C2 upward and scrolls with the mouse wheel (one octave) or Shift+wheel (one semitone).
* **Timeline** above the roll: click a step to set the paste anchor. A blue line and `PASTE @ n` label show where copied notes will begin.
* **Tools**: `PENCIL` paints notes (drag a note edge to resize); `SELECT` click-selects notes, Shift/Cmd-click toggles and drag-marquee selects many notes. Drag a selection to move all selected notes in time and pitch. `COPY`, `PASTE` and `DEL` buttons plus `Cmd/Ctrl+C`, `Cmd/Ctrl+X` (cut), `Cmd/Ctrl+V`, `Delete`/`Backspace`.
* **Per-tab knob strip (bottom-left)**: each track tab (`BASS`, `MELODY`, `MELODY 2`, `PHRASE`) gets its own row of **rotary knobs** at the bottom-left of the editor, under the piano roll — drag a knob vertically (Shift = fine) or use the mouse wheel: `GAIN` (track volume; BASS spans 0–200%, the others 0–100%), plus per-track FX: `REVERSE` (0–200% reverse blend — 100% plays the note backwards, above 100% adds a phase-inverted dry layer for a dramatic reverse-phase swell; partial blends fade the reversed layer out towards the note end so it never smears the attack or ends in a hard cut), `ECHO` (0–100% echo send), `TIMES` (1–8 echo repeats), `ROOM` (0–100% reverb amount, with room-size presets), `ATTACK` (0–100% onset softening) and `RELEASE` (0–100% ring-out). The `CLR FX` button above the strip resets the selected tab's FX to defaults in one click (undoable), so a style that carries old echo/room/reverse values can be cleaned without hunting every knob down. Everything is saved with the style. Echo/room/gain/release work on every voice; attack and reverse shape the built-in synth voices (GM-sampled instruments keep their factory envelopes, but their release ring-out still follows the knob).
* **Per-tab 3-band EQ (left of the roll)**: three **vertical sliders** — `HI`, `MID`, `LOW` — sit in the left margin of the piano roll and belong to the selected track tab. Drag a handle up or down (top = +12 dB, middle = 0, bottom = −12 dB) or scroll the wheel over a slider for 1 dB steps; the filled bar shows the boost/cut direction. `LOW` is a low shelf around 120 Hz, `MID` a parametric band around 900 Hz and `HI` a high shelf around 5 kHz, applied through a 3-band EQ in the track's FX chain. Each tab keeps its own curve and everything is saved with the style.
* **Per-note volume**: hover a note in the piano roll and use the mouse wheel to raise/lower that note's level (0–200%); the hover tooltip shows its current percentage. Per-note levels are stored in the note entries, so they are saved with the style and take effect as soon as the style is selected.
* **Navigation aids**: hover crosshair with note/step/volume tooltip, floating `+`/`−` zoom buttons, and a draggable vertical scrollbar.
* **KIT selector** in the top bar beside the style name: 27 percussion kits plus 59 named style drum sets. Each set can mix kit pieces and is saved with the style. A small folder icon beside each drum lane opens a picker: choose **USE KIT DEFAULT**, **LOAD AUDIO FILE...** (WAV/AIFF/MP3/M4A/CAF), or browse **sound categories** (KICK, SNARE, RIM, HAT, OPEN HAT, CRASH, CLAP, TOM 1–3) and pick any kit's version of that sound — so a kick lane can use a snare or tom from another kit if you want. Search works across kit names and sound types. Right-click the icon to reset the piece to the kit sound. Custom samples and borrowed pieces are saved with the style.
* **Editing utilities**: `COPY FROM` another section, `CLEAR`, undo/redo (`Cmd/Ctrl+Z` / `Shift+Cmd/Ctrl+Z`), save, save a copy, delete a user style, and audition controls (`> PLAY`, INTRO/MAIN A/MAIN B/FILL/ENDING triggers).
* Editor shortcuts: `1`–`5` switch sections, `[` / `]` switch note tracks, `Space` play/stop, `Cmd/Ctrl+S` save.

### Styles and import

* Built-in styles: **8Beat Pop, Dance Pop, Rock, Bossa Nova, Waltz, Pop Ballad, Slow Go Go, Country**.
* User styles live in `~/Library/Application Support/Arranger Keyboard/user_styles.json` and load automatically at startup.
* **Yamaha style import**: click **IMPORT .STY** in the STYLE list or drag a `.sty`, `.prs`, `.sst` or `.bcs` file onto the window. SFF1/SFF2 markers and CASM channel maps are converted into editable Main A/Main B, Fill, Intro and Ending patterns. Drum lanes, bass and comp come from their mapped channels; Chord 1/2 pitched lines are preserved as background melodies in MELODY 2 / PHRASE. Imported styles are saved to the user style library and can be edited like built-ins. Re-import a style after an importer update to pick up newly extracted parts. See the [illustrated import guide](TUTORIAL.md#8-importing-yamaha-styles).

### Plugins

Open **PLUGIN MANAGER** to browse installed macOS instruments:

* Discovers **Audio Unit music devices** and **VST3 instruments**.
* **ADD** a plugin and choose its **voice category** (PIANO, E. PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD, OTHER). It then appears in that group in every voice selector, including the piano-roll editor. **REMOVE** detaches a plugin.
* Type in the search field to filter the catalog by name or key; **PREVIEW / EDIT** opens a parameter editor for Audio Units, and **OPEN UI** opens a VST3 plugin's native window in its own helper process.
* Plugin preferences and categories are stored in `~/Library/Application Support/Arranger Keyboard/plugins.json`.
* The manager uses the catalog discovered at startup; it does not rescan while the app is running. Effects and MIDI processors are not exposed.

### Drum kits and licenses

The bundled SF2 kits are compact, drum-only extracts generated by `tools/make_drum_sf2.py`:

* **FluidR3 GM** by Frank Wen — MIT license. Provides Standard, Room, Power, Electronic, Analog 808, Jazz, Brush and Orchestra, plus Standard 1/2, Room 1/2, Power 1/2, Jazz 1 and Brush 1 variations.
* **GeneralUser GS** by S. Christian Collins — GeneralUser GS License v2.0 (free for private/commercial music, software use, modification and redistribution). Provides SFX, CM-64, Room and Electronic kits. Its Standard 2/3, 808/909 and Dance extracts were removed because their samples clipped in the app.
* **ChaosBank** by rKhive — CC0 1.0. Provides the clean 909 and electronic/dance kits, plus SC-88 Standard/Room/Power/Jazz/Brush workstation kits.

Full credits and license texts are in [`arranger_keyboard/drumkits/DRUMKIT_LICENSE.md`](arranger_keyboard/drumkits/DRUMKIT_LICENSE.md). The 59 style presets (Synth-pop, Trap, Afrobeats, Acoustic folk-praise, Modern liturgical music, etc.) map to these kits, borrowing individual drum pieces where useful.

### Fonts

The interface uses **Noto Sans Lisu** as its default font with automatic per-character fallback, so style/song names in Unicode scripts render correctly instead of showing tofu boxes.

## Build and run

Requires Python 3.9+ on macOS, PyInstaller, Pygame, PyObjC and the VST helper dependencies in `arranger_keyboard/requirements-vst.txt`.

```bash
bash build_macos.sh          # builds dist/Arranger Keyboard.app
python desktop_launcher.py   # runs from source
```

The build bundles `assets/`, `arranger_keyboard/samples/` and `arranger_keyboard/drumkits/` and signs the resulting `.app` ad-hoc.

## Project structure

* `arranger_keyboard/core.py` – musical constants, built-in styles, user-style load/save, resource paths
* `arranger_keyboard/engine.py` – playback engine, chord detection, section switching, part volumes
* `arranger_keyboard/pgui.py` – main UI, LCD, song library, plugin manager, style-list overlays
* `arranger_keyboard/style_editor.py` – full-screen style editor, drum lanes, piano roll and tools
* `arranger_keyboard/soundbank.py` – sample playback, drum kits, effects and Audio Unit instruments
* `arranger_keyboard/vsthost.py` – VST3 helper processes and native editor windows
* `arranger_keyboard/yamaha_style.py` – Yamaha SFF1/SFF2 + CASM style importer
* `arranger_keyboard/fontkit.py` – Unicode font fallback
* `arranger_keyboard/keybindings.py` – custom control-key bindings
* `arranger_keyboard/voices.py` – Yamaha-style voice categories
* `arranger_keyboard/builtin_instruments.py` – the 200-instrument built-in catalog (20 per category) and its sound-bank/synth mapping
* `arranger_keyboard/synthrecipes.py` – numpy synthesis recipes backing the built-in voices the GM bank doesn't cover
* `arranger_keyboard/drumsets.py` – drum kit catalog and style presets
* `arranger_keyboard/drumkits/` – bundled SF2 kits and license
* `tools/make_drum_sf2.py` – regenerates the compact SF2 kits from the upstream SoundFonts
* `tools/scrape_plugins4free.py` – scrapes the plugins4free.com instrument catalog (source of the built-in instrument list) into `tools/plugins4free_catalog.json`
* `tools/validate_builtin_registry.py` – validates the built-in catalog (counts, unique bank slots, recipe rendering, DLS load test)
* `tools/validate_dls_variants.py` – dumps and load-tests every instrument in the macOS DLS bank
* `desktop_launcher.py` – application entry point
* `TUTORIAL.md` – step-by-step guide with screenshots
* `assets/` – app icon, README screenshots and tutorial images under `assets/docs/`

## Data locations

* `~/Library/Application Support/Arranger Keyboard/user_styles.json` – user styles
* `~/Library/Application Support/Arranger Keyboard/plugins.json` – added plugins
* `~/Library/Application Support/Arranger Keyboard/vst_state/` – VST3 state/cache

## License

Private prototype. Bundled SoundFonts keep their original MIT / GeneralUser GS licenses (see `arranger_keyboard/drumkits/DRUMKIT_LICENSE.md`).
