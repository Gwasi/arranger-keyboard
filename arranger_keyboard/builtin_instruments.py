"""Built-in instrument catalog: 20 instruments in every voice category.

Instrument types are sourced from the plugins4free.com instrument catalog
(https://plugins4free.com/instruments/ — scraped into
``tools/plugins4free_catalog.json`` with ``tools/scrape_plugins4free.py``).
Each entry is backed by one of two built-in sound sources so the instrument
works out of the box, with no downloads or third-party binaries:

``("dls", program, lsb)``
    A General MIDI instrument from the macOS system sound bank
    (``gs_instruments.dls``), addressed by program number and variation
    (bank LSB) — the same bank the original built-in voices use.  The bank
    carries 226 melodic instruments (GM plus per-program variations); every
    pair below was verified to load with
    ``AVAudioUnitSampler`` at bank MSB 121.

``("syn", recipe)``
    A synthesis recipe from ``synthrecipes.py``, rendered with numpy and
    played through the engine.  Used where the system bank has no equivalent
    (extra electric-piano, organ, bass, brass, wind and piano characters).

Keys are stored in songs and styles, so they must stay stable once shipped.
Legacy keys (``piano``, ``ep``, ``strings``, ...) keep working and are never
reused here.
"""

# Bank MSB that carries the melodic instruments in gs_instruments.dls.
DLS_MELODIC_BANK = 121

# (key, label, category, source)
BUILTIN_INSTRUMENTS = (
    # ---- PIANO -------------------------------------------------------
    ("piano_concert", "Concert Grand", "piano", ("dls", 2, 0)),
    ("piano_bright", "Bright Grand", "piano", ("dls", 1, 0)),
    ("piano_ensemble", "Grand Ensemble", "piano", ("dls", 1, 8)),
    ("piano_soft", "Soft Grand", "piano", ("dls", 0, 8)),
    ("piano_mellow", "Mellow Grand", "piano", ("dls", 2, 8)),
    ("piano_detuned", "Detuned Grand", "piano", ("dls", 0, 16)),
    ("piano_honky", "Honky-Tonk", "piano", ("dls", 3, 0)),
    ("piano_saloon", "Saloon Piano", "piano", ("dls", 3, 8)),
    ("piano_harpsichord", "Harpsichord", "piano", ("dls", 6, 0)),
    ("piano_harpsichord_coupled", "Coupled Harpsichord", "piano",
     ("dls", 6, 8)),
    ("piano_harpsichord_light", "Harpsichord Light", "piano", ("dls", 6, 16)),
    ("piano_harpsichord_octave", "Harpsichord Octave", "piano",
     ("dls", 6, 24)),
    ("piano_celesta", "Celesta", "piano", ("dls", 8, 0)),
    ("piano_musicbox", "Music Box", "piano", ("dls", 10, 0)),
    ("piano_upright", "Upright Piano", "piano", ("syn", "upright")),
    ("piano_digital", "Digital Piano", "piano", ("syn", "digital")),
    ("piano_lofi", "Lo-Fi Piano", "piano", ("syn", "lofi")),
    ("piano_house", "House Piano", "piano", ("syn", "house")),
    ("piano_prepared", "Prepared Piano", "piano", ("syn", "prepared")),
    ("piano_dissonant", "Dissonant Piano", "piano", ("syn", "dissonant")),

    # ---- ELECTRIC PIANO ----------------------------------------------
    ("ep_detuned", "Detuned Tine EP", "epiano", ("dls", 4, 8)),
    ("ep_vintage", "Vintage Tine EP", "epiano", ("dls", 4, 16)),
    ("ep_60s", "60s Electric Piano", "epiano", ("dls", 4, 24)),
    ("ep_chorus", "Chorus EP", "epiano", ("dls", 5, 0)),
    ("ep_detuned2", "Detuned EP II", "epiano", ("dls", 5, 8)),
    ("ep_vibrato", "Vibrato EP", "epiano", ("dls", 5, 16)),
    ("ep_clavinet", "Clavinet", "epiano", ("dls", 7, 0)),
    ("ep_rhodes", "Rhodes Electric", "epiano", ("syn", "rhodes")),
    ("ep_rhodes_punch", "Punch Rhodes", "epiano", ("syn", "rhodes_punch")),
    ("ep_wurlitzer", "Wurlitzer Electric", "epiano", ("syn", "wurlitzer")),
    ("ep_wurlitzer_bass", "Wurlitzer Bass", "epiano",
     ("syn", "wurlitzer_bass")),
    ("ep_clav_d6", "Clavinet D6", "epiano", ("syn", "clav_d6")),
    ("ep_clav_funk", "Clavinet Funk", "epiano", ("syn", "clav_funk")),
    ("ep_electra", "Electra EP", "epiano", ("syn", "electra")),
    ("ep_fm_bell", "FM Bell EP", "epiano", ("syn", "fm_bell")),
    ("ep_crystal", "Crystal EP", "epiano", ("syn", "crystal_ep")),
    ("ep_tremolo", "Tremolo EP", "epiano", ("syn", "tremolo_ep")),
    ("ep_octave", "Octave EP", "epiano", ("syn", "octave_ep")),
    ("ep_keys70s", "70s Keys", "epiano", ("syn", "keys70s")),
    ("ep_warm", "Warm Electric Piano", "epiano", ("syn", "warm_ep")),

    # ---- ORGAN ---------------------------------------------------------
    ("organ_detuned_drawbar", "Detuned Drawbar", "organ", ("dls", 16, 8)),
    ("organ_vintage_drawbar", "Vintage Drawbar", "organ", ("dls", 16, 16)),
    ("organ_ensemble", "Organ Ensemble", "organ", ("dls", 16, 32)),
    ("organ_percussive", "Percussive Organ", "organ", ("dls", 17, 0)),
    ("organ_detuned_perc", "Detuned Percussive", "organ", ("dls", 17, 8)),
    ("organ_bright", "Bright Organ", "organ", ("dls", 17, 32)),
    ("organ_rock", "Rock Organ", "organ", ("dls", 18, 0)),
    ("organ_church", "Church Organ", "organ", ("dls", 19, 0)),
    ("organ_church2", "Church Organ II", "organ", ("dls", 19, 8)),
    ("organ_pipe", "Pipe Organ", "organ", ("dls", 19, 16)),
    ("organ_reed", "Reed Organ", "organ", ("dls", 20, 0)),
    ("organ_hammond", "Hammond B3", "organ", ("syn", "hammond")),
    ("organ_leslie", "B3 with Leslie", "organ", ("syn", "leslie")),
    ("organ_jazz", "Jazz Organ", "organ", ("syn", "jazz_organ")),
    ("organ_gospel", "Gospel Organ", "organ", ("syn", "gospel_organ")),
    ("organ_farfisa", "Farfisa Combo", "organ", ("syn", "farfisa")),
    ("organ_transistor", "Transistor Organ", "organ", ("syn", "transistor")),
    ("organ_pop", "Pop Organ", "organ", ("syn", "pop_organ")),
    ("organ_chord", "Chord Organ", "organ", ("syn", "chord_organ")),
    ("organ_home", "Home Organ", "organ", ("syn", "home_organ")),

    # ---- GUITAR ---------------------------------------------------------
    ("gtr_ukulele", "Ukulele", "guitar", ("dls", 24, 8)),
    ("gtr_nylon_concert", "Concert Nylon", "guitar", ("dls", 24, 16)),
    ("gtr_nylon2", "Nylon Guitar II", "guitar", ("dls", 24, 32)),
    ("gtr_steel_string", "Steel-String Acoustic", "guitar", ("dls", 25, 0)),
    ("gtr_12string", "12-String Acoustic", "guitar", ("dls", 25, 8)),
    ("gtr_mandolin", "Mandolin", "guitar", ("dls", 25, 16)),
    ("gtr_jazz", "Jazz Guitar", "guitar", ("dls", 26, 0)),
    ("gtr_hawaiian", "Hawaiian Steel", "guitar", ("dls", 26, 8)),
    ("gtr_clean", "Clean Electric", "guitar", ("dls", 27, 0)),
    ("gtr_chorus", "Chorus Electric", "guitar", ("dls", 27, 8)),
    ("gtr_funk", "Funk Guitar", "guitar", ("dls", 28, 8)),
    ("gtr_funk2", "Funk Guitar II", "guitar", ("dls", 28, 16)),
    ("gtr_feedback", "Feedback Guitar", "guitar", ("dls", 30, 8)),
    ("gtr_harmonics", "Guitar Harmonics", "guitar", ("dls", 31, 0)),
    ("gtr_sustain", "Sustained Feedback", "guitar", ("dls", 31, 8)),
    ("gtr_strat", "Strat Electric", "guitar", ("syn", "strat")),
    ("gtr_rhythm", "Electric Rhythm", "guitar", ("syn", "rhythm_elec")),
    ("gtr_strum", "Acoustic Strum", "guitar", ("syn", "strum")),
    ("gtr_nylon_acoustic", "Nylon Acoustic", "guitar",
     ("syn", "nylon_acoustic")),
    ("gtr_tremolo_elec", "Tremolo Electric", "guitar",
     ("syn", "tremolo_elec")),

    # ---- BASS -----------------------------------------------------------
    ("bass_acoustic", "Acoustic Bass", "bass", ("dls", 32, 0)),
    ("bass_picked", "Picked Bass", "bass", ("dls", 34, 0)),
    ("bass_fretless", "Fretless Bass", "bass", ("dls", 35, 0)),
    ("bass_slap", "Slap Bass", "bass", ("dls", 36, 0)),
    ("bass_slap2", "Slap Bass II", "bass", ("dls", 37, 0)),
    ("bass_synth_round", "Round Synth Bass", "bass", ("dls", 38, 0)),
    ("bass_synth_acid", "Acid Synth Bass", "bass", ("dls", 38, 1)),
    ("bass_synth3", "Synth Bass III", "bass", ("dls", 38, 8)),
    ("bass_synth4", "Synth Bass IV", "bass", ("dls", 39, 0)),
    ("bass_synth5", "Synth Bass V", "bass", ("dls", 39, 8)),
    ("bass_rubber", "Rubber Bass", "bass", ("dls", 39, 16)),
    ("bass_precision", "Precision Bass", "bass", ("syn", "precision")),
    ("bass_electric", "Electric Bass", "bass", ("syn", "electric_bass")),
    ("bass_fingered_synth", "Fingered Synth Bass", "bass",
     ("syn", "fingered_synth")),
    ("bass_sub", "Sub Bass", "bass", ("syn", "sub_bass")),
    ("bass_moog", "Moog Bass", "bass", ("syn", "moog_bass")),
    ("bass_reese", "Reese Bass", "bass", ("syn", "reese_bass")),
    ("bass_acid", "Acid Bass", "bass", ("syn", "acid_bass")),
    ("bass_violin", "Violin Bass", "bass", ("syn", "violin_bass")),
    ("bass_washtub", "Washtub Bass", "bass", ("syn", "washtub")),

    # ---- STRINGS ---------------------------------------------------------
    ("str_violin", "Violin", "strings", ("dls", 40, 0)),
    ("str_violin_slow", "Slow Violin", "strings", ("dls", 40, 8)),
    ("str_viola", "Viola", "strings", ("dls", 41, 0)),
    ("str_cello", "Cello", "strings", ("dls", 42, 0)),
    ("str_double_bass", "Double Bass", "strings", ("dls", 43, 0)),
    ("str_tremolo", "Tremolo Strings", "strings", ("dls", 44, 0)),
    ("str_pizzicato", "Pizzicato Strings", "strings", ("dls", 45, 0)),
    ("str_harp", "Harp", "strings", ("dls", 46, 0)),
    ("str_orchestra", "Orchestra", "strings", ("dls", 48, 8)),
    ("str_slow", "Slow Strings", "strings", ("dls", 49, 0)),
    ("str_synth", "Synth Strings", "strings", ("dls", 50, 0)),
    ("str_synth3", "Synth Strings III", "strings", ("dls", 50, 8)),
    ("str_synth_warm", "Warm Synth Strings", "strings", ("dls", 51, 0)),
    ("str_choir", "Choir Aahs", "strings", ("dls", 52, 0)),
    ("str_choir2", "Choir II", "strings", ("dls", 52, 32)),
    ("str_oohs", "Voice Oohs", "strings", ("dls", 53, 0)),
    ("str_synthvox", "Synth Vox", "strings", ("dls", 54, 0)),
    ("str_timpani", "Timpani", "strings", ("dls", 47, 0)),
    ("str_fiddle", "Fiddle", "strings", ("dls", 110, 0)),
    ("str_mellotron", "Mellotron Strings", "strings",
     ("syn", "mellotron")),

    # ---- BRASS -----------------------------------------------------------
    ("brass_trumpet", "Trumpet", "brass", ("dls", 56, 0)),
    ("brass_trombone", "Trombone", "brass", ("dls", 57, 0)),
    ("brass_trombone2", "Trombone II", "brass", ("dls", 57, 1)),
    ("brass_tuba", "Tuba", "brass", ("dls", 58, 0)),
    ("brass_muted_trumpet", "Muted Trumpet", "brass", ("dls", 59, 0)),
    ("brass_french_horn", "French Horn", "brass", ("dls", 60, 0)),
    ("brass_french_horn2", "French Horn II", "brass", ("dls", 60, 1)),
    ("brass_section", "Brass Section", "brass", ("dls", 61, 0)),
    ("brass_section2", "Brass Section II", "brass", ("dls", 61, 8)),
    ("brass_synth", "Synth Brass", "brass", ("dls", 62, 0)),
    ("brass_synth3", "Synth Brass III", "brass", ("dls", 62, 8)),
    ("brass_analog", "Analog Brass", "brass", ("dls", 62, 16)),
    ("brass_synth2", "Synth Brass II", "brass", ("dls", 63, 0)),
    ("brass_synth4", "Synth Brass IV", "brass", ("dls", 63, 8)),
    ("brass_analog2", "Analog Brass II", "brass", ("dls", 63, 16)),
    ("brass_orch_hit", "Orchestra Hit", "brass", ("dls", 55, 0)),
    ("brass_cornet", "Cornet", "brass", ("syn", "cornet")),
    ("brass_bass_trombone", "Bass Trombone", "brass",
     ("syn", "bass_trombone")),
    ("brass_ensemble", "Brass Ensemble", "brass", ("syn", "brass_ensemble")),
    ("brass_stack", "Brass Synth Stack", "brass", ("syn", "brass_stack")),

    # ---- WIND --------------------------------------------------------------
    ("wind_oboe", "Oboe", "wind", ("dls", 68, 0)),
    ("wind_english_horn", "English Horn", "wind", ("dls", 69, 0)),
    ("wind_bassoon", "Bassoon", "wind", ("dls", 70, 0)),
    ("wind_clarinet", "Clarinet", "wind", ("dls", 71, 0)),
    ("wind_piccolo", "Piccolo", "wind", ("dls", 72, 0)),
    ("wind_flute", "Flute", "wind", ("dls", 73, 0)),
    ("wind_recorder", "Recorder", "wind", ("dls", 74, 0)),
    ("wind_pan_flute", "Pan Flute", "wind", ("dls", 75, 0)),
    ("wind_shakuhachi", "Shakuhachi", "wind", ("dls", 77, 0)),
    ("wind_whistle", "Whistle", "wind", ("dls", 78, 0)),
    ("wind_ocarina", "Ocarina", "wind", ("dls", 79, 0)),
    ("wind_bagpipe", "Bagpipe", "wind", ("dls", 109, 0)),
    ("wind_shanai", "Shanai", "wind", ("dls", 111, 0)),
    ("wind_harmonica", "Harmonica", "wind", ("dls", 22, 0)),
    ("wind_melodica", "Melodica", "wind", ("syn", "melodica")),
    ("wind_bass_flute", "Bass Flute", "wind", ("syn", "bass_flute")),
    ("wind_alto_flute", "Alto Flute", "wind", ("syn", "alto_flute")),
    ("wind_chinese_flute", "Chinese Flute", "wind", ("syn", "dizi")),
    ("wind_didgeridoo", "Didgeridoo", "wind", ("syn", "didgeridoo")),
    ("wind_kazoo", "Kazoo", "wind", ("syn", "kazoo")),

    # ---- SYNTH / LEAD --------------------------------------------------------
    ("synth_square", "Square Lead", "synth", ("dls", 80, 0)),
    ("synth_pulse", "Pulse Lead", "synth", ("dls", 80, 1)),
    ("synth_sine", "Sine Lead", "synth", ("dls", 80, 8)),
    ("synth_saw", "Saw Lead", "synth", ("dls", 81, 1)),
    ("synth_mono", "Mono Lead", "synth", ("dls", 81, 8)),
    ("synth_calliope", "Calliope Lead", "synth", ("dls", 82, 0)),
    ("synth_chiffer", "Chiffer Lead", "synth", ("dls", 83, 0)),
    ("synth_charang", "Charang Lead", "synth", ("dls", 84, 0)),
    ("synth_vocal", "Vocal Lead", "synth", ("dls", 85, 0)),
    ("synth_fifth_saw", "Fifth Saw Lead", "synth", ("dls", 86, 0)),
    ("synth_bass_lead", "Bass & Lead", "synth", ("dls", 87, 0)),
    ("synth_fantasia", "Fantasia", "synth", ("dls", 88, 0)),
    ("synth_warm_pad", "Warm Pad", "synth", ("dls", 89, 0)),
    ("synth_polysynth", "Polysynth", "synth", ("dls", 90, 0)),
    ("synth_space", "Space Voice", "synth", ("dls", 91, 0)),
    ("synth_bowed_glass", "Bowed Glass", "synth", ("dls", 92, 0)),
    ("synth_metal_pad", "Metal Pad", "synth", ("dls", 93, 0)),
    ("synth_halo_pad", "Halo Pad", "synth", ("dls", 94, 0)),
    ("synth_sweep_pad", "Sweep Pad", "synth", ("dls", 95, 0)),
    ("synth_crystal", "Crystal Lead", "synth", ("dls", 98, 0)),

    # ---- OTHER ----------------------------------------------------------------
    ("other_santur", "Santur", "other", ("dls", 15, 0)),
    ("other_xylophone", "Xylophone", "other", ("dls", 13, 0)),
    ("other_glockenspiel", "Glockenspiel", "other", ("dls", 9, 0)),
    ("other_vibes", "Vibraphone", "other", ("dls", 11, 0)),
    ("other_vibes_soft", "Vibraphone Soft", "other", ("dls", 11, 8)),
    ("other_marimba", "Marimba", "other", ("dls", 12, 0)),
    ("other_marimba_soft", "Marimba Soft", "other", ("dls", 12, 8)),
    ("other_tubular", "Tubular Bells", "other", ("dls", 14, 0)),
    ("other_church_bells", "Church Bells", "other", ("dls", 14, 8)),
    ("other_carillon", "Carillon", "other", ("dls", 14, 9)),
    ("other_accordion_fr", "Accordion (French)", "other", ("dls", 21, 0)),
    ("other_accordion_it", "Accordion (Italian)", "other", ("dls", 21, 8)),
    ("other_bandoneon", "Bandoneon", "other", ("dls", 23, 0)),
    ("other_sitar", "Sitar", "other", ("dls", 104, 0)),
    ("other_sitar2", "Sitar II", "other", ("dls", 104, 1)),
    ("other_banjo", "Banjo", "other", ("dls", 105, 0)),
    ("other_shamisen", "Shamisen", "other", ("dls", 106, 0)),
    ("other_koto", "Koto", "other", ("dls", 107, 0)),
    ("other_koto_taisho", "Taisho Koto", "other", ("dls", 107, 8)),
    ("other_kalimba", "Kalimba", "other", ("dls", 108, 0)),
)

BUILTIN_BY_KEY = {entry[0]: entry for entry in BUILTIN_INSTRUMENTS}
BUILTIN_CHOICES = [(entry[0], entry[1]) for entry in BUILTIN_INSTRUMENTS]
BUILTIN_CATEGORY_MAP = {entry[0]: entry[2] for entry in BUILTIN_INSTRUMENTS}

# Fallback recipe per category when the numpy fallback engine (synth.py) has
# to stand in for a DLS-backed built-in.
FALLBACK_RECIPE = {
    "piano": "piano", "epiano": "ep", "organ": "organ", "guitar": "guitar",
    "bass": "bass", "strings": "strings", "brass": "lead", "wind": "strings",
    "synth": "lead", "other": "strings",
}

# Rough release time per category (seconds) for DLS-backed built-ins, in the
# spirit of soundbank.RELEASE for the legacy voices.
BUILTIN_RELEASE = {
    "piano": 0.25, "epiano": 0.20, "organ": 0.08, "guitar": 0.15,
    "bass": 0.12, "strings": 0.30, "brass": 0.15, "wind": 0.18,
    "synth": 0.20, "other": 0.20,
}


def fallback_recipe(voice):
    """Closest legacy synth.py recipe for a built-in voice (fallback use)."""
    entry = BUILTIN_BY_KEY.get(voice)
    if entry is None:
        return None
    if entry[3][0] == "syn":
        return entry[3][1]
    return FALLBACK_RECIPE.get(entry[2], "strings")


def dls_spec(voice):
    """Return ``(program, lsb)`` when a built-in is DLS-backed, else None."""
    entry = BUILTIN_BY_KEY.get(voice)
    if entry is not None and entry[3][0] == "dls":
        program, lsb = entry[3][1], entry[3][2]
        # Programs must stay inside 0-127: the audio stack traps on anything
        # else.
        if 0 <= program <= 127 and 0 <= lsb <= 255:
            return program, lsb
    return None
