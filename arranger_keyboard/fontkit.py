"""Unicode-aware text rendering for Pygame.

Pygame's default fonts (Arial/Menlo) do not contain glyphs for many scripts,
so ``font.render()`` draws tofu boxes instead.  This module renders each
character with the first installed font that actually has a glyph for it,
while keeping the normal UI font for Latin text.

Glyph coverage is detected by comparing the rendered bitmap of a character
with the font's missing-glyph ("tofu") bitmap.  This works with SDL_ttf on
every platform and needs no extra dependencies.
"""

import pygame

_MISSING = "\uffff"
_WHITE = (255, 255, 255, 255)

# Fonts tried (in order) when the UI font cannot render a character.
# Noto Sans Lisu is the app default; it only contains Lisu glyphs, so Latin
# text falls back to Arial (Menlo for numeric LCD readouts) automatically.
# "lastresort" covers almost every Unicode code point for unusual scripts.
_PREFERRED = (
    "notosanslisu",
    "arial",
    "hiraginosansgb",
    "stheitiMedium",
    "stheitiLight",
    "kohinoor",
    "thaana",
    "applesymbols",
    "lastresort",
)


class UnicodeFonts:
    def __init__(self, ui_font="notosanslisu", mono_font="Menlo"):
        pygame.font.init()
        self.ui_font = ui_font
        self.mono_font = mono_font
        self._fonts = {}
        self._glyphs = {}
        self._names = self._discover_fonts()

    def _discover_fonts(self):
        try:
            names = list(pygame.font.get_fonts())
        except Exception:
            names = []
        lowered = {name.lower(): name for name in names}
        ordered = []
        for pref in _PREFERRED:
            hit = lowered.get(pref.lower())
            if hit is None:
                hit = next((n for n in names if n.lower().startswith(pref.lower())), None)
            if hit is not None and hit not in ordered:
                ordered.append(hit)
        ordered.extend(name for name in names if name not in ordered)
        return ordered

    def font(self, name, size, bold=False):
        key = (name, int(size), bool(bold))
        result = self._fonts.get(key)
        if result is None:
            try:
                result = pygame.font.SysFont(name, int(size), bold=bool(bold))
            except Exception:
                result = pygame.font.Font(None, int(size))
            self._fonts[key] = result
        return result

    def has_glyph(self, font, font_key, char):
        ck = (font_key, ord(char))
        result = self._glyphs.get(ck)
        if result is not None:
            return result
        try:
            missing = bytes(font.render(_MISSING, True, _WHITE).get_buffer())
            drawn = bytes(font.render(char, True, _WHITE).get_buffer())
            result = drawn != missing
        except Exception:
            result = False
        self._glyphs[ck] = result
        return result

    def font_for(self, char, size, bold=False, mono=False):
        default = self.mono_font if mono else self.ui_font
        fkey = (default, int(size), bool(bold))
        if self.has_glyph(self.font(default, size, bold), fkey, char):
            return default
        # Noto Sans Lisu has no digits/Latin.  Keep numeric LCD readouts in
        # Menlo and ordinary UI Latin in Arial when the default cannot draw
        # a character.
        candidates = list(self._names)
        if mono and self.mono_font in candidates:
            candidates.remove(self.mono_font)
            candidates.insert(0, self.mono_font)
        for name in candidates:
            if name == default:
                continue
            key = (name, int(size), bool(bold))
            if self.has_glyph(self.font(name, size, bold), key, char):
                return name
        return default

    def render(self, text, size, color, bold=False, mono=False):
        # Some plugin names contain embedded NULs or other control bytes,
        # which SDL_ttf rejects with "A null character was found in the text".
        text = "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch
                       for ch in str(text))
        if not text:
            return pygame.Surface((0, 0), pygame.SRCALPHA)

        default = self.mono_font if mono else self.ui_font
        runs = []
        current_font = None
        current_text = ""
        for char in text:
            name = self.font_for(char, size, bold, mono)
            if name == current_font:
                current_text += char
            else:
                if current_text:
                    runs.append((current_font, current_text))
                current_font = name
                current_text = char
        if current_text:
            runs.append((current_font, current_text))

        if len(runs) == 1 and runs[0][0] == default:
            return self.font(default, size, bold).render(text, True, color)

        pieces = []
        x = 0
        height = 0
        for name, part in runs:
            surf = self.font(name, size, bold).render(part, True, color)
            pieces.append((surf, x))
            x += surf.get_width()
            height = max(height, surf.get_height())

        out = pygame.Surface((x, height), pygame.SRCALPHA)
        for surf, px in pieces:
            # Align bottoms so mixed-script baselines look consistent.
            out.blit(surf, (px, height - surf.get_height()))
        return out
