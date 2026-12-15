# Arranger Keyboard — Complete Tutorial

This guide walks through every control in the app. Screenshots are from the current build.

![Main window](assets/docs/01-main-window.png)

## 1. Getting started

### Build and run

```bash
bash build_macos.sh          # builds dist/Arranger Keyboard.app
python desktop_launcher.py   # runs from source
```

Requires Python 3.9+ on macOS, PyInstaller, Pygame, PyObjC and the VST helper packages in `arranger_keyboard/requirements-vst.txt`.

On launch, the app loads user styles, saved songs, added plugins and key bindings from `~/Library/Application Support/Arranger Keyboard/`.

---

## 2. Main screen

The main screen has four areas: the green LCD, the control buttons on the right, the 48-key keybed, and the song library sidebar.

### 2.1 LCD — style and voices

* **STYLE** card (top-left): click to open the style list. Choose a built-in or user style. **IMPORT .STY** in that list imports Yamaha styles.
* **VOICE 1** / **VOICE 2** cards: click either to open a two-level voice menu. Choose a category (PIANO, ELECTRIC PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD, OTHER), then an instrument. Every category ships **20 built-in instruments** (grands and uprights, Rhodes/Wurlitzer/Clavinet electric pianos, Hammond and pipe organs, acoustic and electric guitars, basses, orchestral strings, brass, winds, world instruments, synth leads and pads) — all playable offline with no plugins installed. Scroll the instrument list with the `‹` `›` buttons or the scrollbar on the right. Both voices play together for right-hand notes; VOICE 2 starts muted at 0%.
* A voice card shows its category in small text, its name, a volume slider and a `v` dropdown arrow.
* Plugin voices show a small **UI** button in their card.

### 2.2 LCD — chord, ACMP and Harmony

* The large **CHORD** card shows the recognized chord letter. It always displays the **C family** — transposing changes pitch, not the displayed letter.
* **ACMP** pill: when on, left-hand chords play the style accompaniment.
* **HARMONY** toggle sits beside the ACMP indicator. It adds a fifth above right-hand notes in both voice layers.
* **Chord control** line at the bottom: `MULTI / SINGLE FINGER`. Click it to switch modes.

Chord input:

* **Multi-finger**: two keys in the left-hand C2–D3 zone — root + next key = minor, +4 = major, +7 = 7th, +11 = maj7, +5 = sus4, +9 = 6th. Three or more keys are read as a fingered chord.
* **Single-finger**: root with a black key to its left = minor, a white key = 7th, both = m7.

### 2.3 LCD — tempo, volume and mixer

* **TEMPO**: 50–200 BPM. Click the value to type, drag or scroll to adjust.
* **VOLUME**: 0–200%. Values above 100% use a post-effects gain stage.
* **TRANSPOSE**: −12 to +12 semitones.
* Four mixer fields: **MELODY** (voice 1), **COMP**, **PAD**, **BASS**. Drag or scroll over them; click to type.

### 2.4 Effects and transport

* **REVERB**, **CHORUS**, **SUSTAIN** knobs: drag vertically or scroll. Sustain 0% cuts released notes; 100% lets them ring.
* **ACMP** — toggle accompaniment.
* **SYNC START** — wait for a chord before starting.
* **START / STOP** — start or stop the style.
* **INTRO**, **MAIN A**, **MAIN B**, **FILL**, **ENDING** — section controls. Switching A/B while playing triggers the fill first; ENDING stops after its bars.
* **ALL NOTES OFF** — panic button.

### 2.5 Computer keyboard

* `Z–M` plays chord-zone notes; `Q–P` plays melody notes.
* `Space` starts/stops (default binding); `Esc` quits. Use **KEY SETTINGS** to rebind START/STOP, ACMP, SYNC START, volume up/down and the section buttons.

### 2.6 MIDI controller

The app uses macOS CoreMIDI (through `pygame.midi`) and automatically connects to the **first available MIDI input**.

* Connection status appears at the bottom of the window: `MIDI: none`, `MIDI: <device name>` with a green LED, or `MIDI: disconnected`.
* The device list is rescanned every 2 seconds, so a keyboard or controller can be plugged in after the app has started.
* **Note On / Note Off** from the controller are played with velocity; the split point and chord/melody zones are the same as for the computer keyboard.
* **Sustain pedal (CC64)** behaves like the on-screen Sustain knob: value ≥64 holds notes, <64 releases them.
* **CC120 / CC123** act as All Notes Off.
* Transport CC values (value ≥64): `20` ending, `21` start, `22` sync, `24` fill, `25` main A, `26` main B.

Only one input device is used at a time; the app does not provide MIDI output or MIDI thru.

---

## 3. Key settings

Click **KEY SETTINGS** in the top bar.

![Key settings](assets/docs/03-key-settings.png)

1. Click a control row.
2. Press the physical key you want to assign.
3. `Esc` cancels a capture; **RESET DEFAULTS** restores the original layout.

Bindings are stored in `~/Library/Application Support/Arranger Keyboard/key_bindings.json`. A key can only belong to one control.

---

## 4. Plugin manager

![Plugin manager](assets/docs/04-plugin-manager.png)

Open **PLUGIN MANAGER** to browse Audio Unit music devices and VST3 instruments.

* Type in the search box to filter by name or key.
* **PREVIEW / EDIT** opens the parameter editor for an added or previewed Audio Unit.
* **OPEN UI** opens a VST3 plugin's native window in its helper process.
* **REMOVE** detaches a plugin.
* **ADD** asks you to choose a voice category:

![Choose plugin category](assets/docs/05-plugin-category.png)

Pick PIANO, E. PIANO, ORGAN, GUITAR, BASS, STRINGS, BRASS, WIND, SYNTH / LEAD or OTHER. The plugin then appears in that category in every voice picker, including the piano-roll editor. Preferences and categories are stored in `plugins.json`.

---

## 5. Song library

The right sidebar lists saved songs.

* **SAVE CURRENT SONG** stores the current style, tempo, transpose, both voices and their levels, harmony, mixer and section state.
* Click a song to load it; use the pencil and trash icons to rename or delete.

![Rename dialog](assets/docs/11-rename-dialog.png)

The rename dialog has **CANCEL** and **RENAME / SAVE** buttons centered at the bottom. `Enter` confirms; `Esc` cancels.

---

## 6. Recording a performance

The small red circle beside `REC :` in the LCD's bottom-right corner is the record button.

1. Click the red circle. It flashes to show recording is armed and a message appears.
2. Press **START**. Recording begins at the exact moment playback starts.
3. Play normally — everything you hear is captured: style accompaniment, drums, both voice layers and effects.
4. Press **STOP** to finish. If the style stops naturally, recording also finishes.

The stereo WAV file is saved to:

```text
~/Documents/Arranger Keyboard/Performance YYYY-MM-DD HH-MM-SS.wav
```

A confirmation notification shows the filename. Click the red circle again while armed to cancel before starting.

---

## 7. Style editor

Click **STYLE EDITOR** in the top bar.

![Style editor](assets/docs/02-style-editor.png)

### 6.1 Top bar and sections

* `< BACK` returns to the main screen.
* The style name can be clicked to rename it.
* **KIT: <name> v** opens the drum-kit picker.
* TEMPO, GRID, UNDO/REDO, PLAY, SAVE, SAVE COPY and DELETE are all in the top bar.
* Tabs `1`–`5` switch INTRO, MAIN A, MAIN B, FILL and ENDING. Each section has its own drum, comp and note data.
* `COPY FROM` copies another section's patterns; `CLEAR` empties the current section.

### 6.2 Drum lanes

Six lanes: KICK, SNARE, RIM, HAT, OPEN HAT, CRASH.

* Click or drag on a lane to paint steps; right-click to erase.
* Each lane has a volume readout with `−` / `+` buttons; scroll over them to adjust by 5%. Right-click mutes/restores.
* The small folder icon before a lane opens the **drum sound picker** (see 6.5).

### 6.3 Chord comp

The CHORD COMP lane uses the current comp voice. Use the voice dropdown to change it and `−` / `+` for note length. Steps paint and erase like drum lanes.

### 6.4 Piano roll

Four note tracks: **BASS**, **MELODY**, **MELODY 2**, **PHRASE**.

* `PENCIL` paints notes: click to add, drag a note edge to resize, drag a note to move.
* `SELECT` selects notes: click, Shift/Cmd-click to toggle, or marquee-drag a box. Drag a selection to move all selected notes.
* `COPY` / `PASTE` / `DEL` and `Cmd/Ctrl+C`, `Cmd/Ctrl+X`, `Cmd/Ctrl+V`, `Delete` work on selections.
* The **timeline** above the roll shows beats; click a step to set the paste anchor. Pasted notes begin at that step.
* The crosshair highlights the hovered column and row; the tooltip shows note name, step and note volume.
* Floating `+` / `−` buttons zoom rows; the scrollbar on the right scrolls the pitch range. Mouse wheel scrolls octaves; Shift+wheel scrolls semitones.
* Hover a note and scroll the mouse wheel to change **that note's volume** (0–200%). It is stored in the note entry.
* At the **bottom-left**, under the roll, a **per-tab knob row** belongs to the selected track tab: `GAIN` (track volume; BASS 0–200%, others 0–100%) plus `REVERSE` (0–200% reverse blend; 100% = fully reversed), `ECHO`, `TIMES`, `ROOM`, `ATTACK` and `RELEASE`. Drag a knob up/down (Shift for fine control) or scroll over it. `ROOM` sets the reverb amount 0–100% (room-size presets change character at the quartiles); echo and room are tempo-synced per-track sends; `TIMES` sets how many echoes repeat; release scales the note ring-out. All values are saved with the style.
* On the **left side of the roll**, the **per-tab EQ sliders** (`HI`, `MID`, `LOW`) belong to the selected track tab: drag a handle up or down (+12 dB at the top, −12 dB at the bottom, 0 in the middle) or scroll over a slider for 1 dB steps. `LOW` is a low shelf around 120 Hz, `MID` a parametric band around 900 Hz and `HI` a high shelf around 5 kHz. Each tab remembers its own curve, undo/redo works per gesture, and the values are saved with the style.
* The **`CLR FX` button** above the knob row resets the selected tab's FX strip (`REVERSE`, `ECHO`, `TIMES`, `ROOM`, `ATTACK`, `RELEASE`) to defaults in one click — undoable, and other tabs are untouched. Use it when a saved style carries echo/reverb/reverse values you no longer want.

### 6.5 Drum kit and individual sounds

The **KIT** picker has 27 base kits plus 59 named style presets. Kits come from FluidR3 GM (MIT), GeneralUser GS (permissive) and ChaosBank (CC0), including SC-88 workstation kits. Presets such as Trap, EDM, Afrobeat and Acoustic folk-praise mix kit pieces.

![Drum kit picker](assets/docs/08-drum-kit-picker.png)

The folder icon beside a drum lane opens the sound picker:

![Drum sound categories](assets/docs/09-drum-sound-categories.png)

1. **USE KIT DEFAULT** — remove overrides for that piece.
2. **LOAD AUDIO FILE...** — choose your own WAV/AIFF/MP3/M4A/CAF file.
3. A **sound category** — KICK, SNARE, RIM, HAT, OPEN HAT, CRASH, CLAP, TOM 1–3.

Pick a category to see every kit's version of that sound:

![Kit pieces](assets/docs/10-drum-kit-pieces.png)

Selecting one assigns that kit piece to the lane. You can put any sound on any lane. Right-click the folder icon to reset. Custom audio paths and borrowed kit pieces are saved with the style.

### 6.6 Voice pickers in the editor

Every note-track voice dropdown uses the same category → instrument menu as the main screen, with a search field:

![Voice categories](assets/docs/06-voice-categories.png)

Type an instrument name such as `sax` to search across all categories:

![Wind instruments](assets/docs/07-voice-instruments.png)

The WIND category includes the soprano, alto, tenor and baritone saxophones, 14 more built-in winds (flute, clarinet, oboe, bassoon, shakuhachi, bagpipe, harmonica, …) plus any wind plugins you add. Built-in instruments never need installing; search finds them by name across all categories.

### 6.7 Saving and auditioning

* `> PLAY` starts auditioning the edited style; the section trigger buttons audition individual sections.
* **SAVE** writes to the user style library; **SAVE COPY** creates a new named style.
* `Cmd/Ctrl+Z` undo, `Shift+Cmd/Ctrl+Z` redo, `Cmd/Ctrl+S` save.

---

## 8. Importing Yamaha styles

The app can import Yamaha arranger styles and turn them into editable native styles.

![Style list with IMPORT .STY](assets/docs/12-style-import-list.png)

### 7.1 Supported files

* `.sty` — Yamaha style
* `.prs` — Yamaha registration/style
* `.sst` — Yamaha style
* `.bcs` — Bach/arranger style

Both **SFF1** and **SFF2** styles are supported. The importer needs `mido`, which is bundled with the app.

### 7.2 How to import

1. On the main screen, click the **STYLE** card to open the style list.
2. Click **IMPORT .STY** at the top-left of the list. A native macOS file picker opens.
3. Choose a style file and open it.
   * You can also **drag a style file onto the app window** — it imports directly.
4. The style is added to the user style library and selected automatically.

### 7.3 What gets converted

| Yamaha data | App destination |
|---|---|
| `Main A`, `Main B`, `Main C/D` | Main A / Main B sections |
| `Fill In AA/BB/CC/DD/BA` | Fill section |
| `Intro A/B/C`, `SInt` | Intro section |
| `Ending A/B/C` | Ending section |
| Rhythm channels | KICK / SNARE / RIM / HAT / OPEN HAT / CRASH lanes |
| Bass channel | Bass piano roll |
| Chord 1/2 channels | Comp rhythm **and** background melody notes |
| Phrase / Melody / Melody 2 channels | PHRASE / MELODY / MELODY 2 piano-roll tracks |
| CASM channel map | Routes each MIDI channel to the correct part |

The importer deliberately keeps the pitched notes from Yamaha's Chord 1/2 parts as **background melodies**, folded into MELODY 2 or PHRASE instead of discarding them. Notes are written in the app's C-relative format so they follow the chord you play.

### 7.4 Using an imported style

Imported styles behave exactly like built-in styles:

* They appear in the STYLE list and load immediately.
* Click **STYLE EDITOR** to inspect and edit every section, drum lane and note track.

![Imported style in the editor](assets/docs/13-imported-style-editor.png)

* You can rename, save a copy, change kit, voices, volumes and per-note levels, then save back to the user style library.
* They are stored in `~/Library/Application Support/Arranger Keyboard/user_styles.json`.

### 7.5 Re-importing

The saved style is a snapshot taken at import time. If the importer is improved later, already-imported styles do **not** change automatically. Re-import the original `.sty`/`.prs` file to pick up new features such as background melody extraction.

If the original file is no longer available, the existing saved style keeps working — it just won't gain the newly extracted parts.

### 7.6 Troubleshooting

* **No melody tracks**: some styles have no CASM map or keep all pitched material on comp channels. The importer does its best with the available channel map; you can still add melody notes manually in the editor.
* **File not accepted**: confirm the extension is one of the four supported types and that the file is a real Yamaha style file, not a ZIP with a renamed extension.
* **Duplicate name**: the imported style is saved under its detected name; use RENAME in the style editor if you want a different one.

---

## 9. Data files and credits

| File | Contents |
|---|---|
| `user_styles.json` | User and imported styles, including per-note volumes and drum overrides |
| `songs` file | Saved songs |
| `plugins.json` | Added plugins and their voice categories |
| `key_bindings.json` | Custom control keys |
| `vst_state/` | VST3 state/cache |

Bundled SF2 kits are from FluidR3 GM (MIT), GeneralUser GS (GeneralUser GS License v2.0) and ChaosBank (CC0). Full credits are in `arranger_keyboard/drumkits/DRUMKIT_LICENSE.md`. The UI uses Noto Sans Lisu with per-character Unicode fallback.

---

## 10. Keyboard shortcut reference

| Key | Action (default) |
|---|---|
| `Space` | Start / stop |
| `Esc` | Quit main screen / close dialog / go back in menus |
| `Z–M` | Chord-zone notes |
| `Q–P` | Melody notes |
| `1–5` | Style-editor sections |
| `[` / `]` | Previous / next note track |
| `Cmd/Ctrl+C`, `X`, `V` | Copy, cut, paste in editor |
| `Delete` / `Backspace` | Delete selected notes |
| `Cmd/Ctrl+Z` / `Shift+Cmd/Ctrl+Z` | Undo / redo |
| `Cmd/Ctrl+S` | Save style |

All control keys except the note keys can be reassigned in **KEY SETTINGS**.
