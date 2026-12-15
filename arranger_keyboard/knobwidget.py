"""Shared rotary knob widget (used by the main screen and the style editor)."""

import math

import pygame


class Knob:
    """A rotary control driven by vertical dragging or the mouse wheel."""

    def __init__(self, app, center, label, lo, hi, value, command,
                 fmt=None):
        self.app = app
        self.cx, self.cy = center
        self.label = label
        self.lo, self.hi = lo, hi
        self.value = int(round(value))
        self.command = command
        self.fmt = fmt or (lambda v: str(int(v)))
        self.rect = pygame.Rect(self.cx - 30, self.cy - 20, 60, 58)
        self.hover = False
        self.dragging = False
        self.start_y = 0
        self.start_value = self.value

    def set_value(self, value, notify=False):
        value = max(self.lo, min(self.hi, int(round(value))))
        changed = value != self.value
        self.value = value
        if notify and changed:
            self.command(value)
        return changed

    def begin_drag(self, pos):
        self.dragging = True
        self.start_y = pos[1]
        self.start_value = self.value

    def drag_to(self, pos):
        span = self.hi - self.lo
        delta = (self.start_y - pos[1]) / 170.0 * span
        if pygame.key.get_mods() & pygame.KMOD_SHIFT:
            delta *= 0.25
        self.set_value(self.start_value + delta, notify=True)

    def nudge(self, direction):
        step = max(1, int(round((self.hi - self.lo) / 40.0)))
        self.set_value(self.value + direction * step, notify=True)

    def draw(self, sc):
        t = (self.value - self.lo) / float(self.hi - self.lo)
        active = self.hover or self.dragging
        cx, cy = self.cx, self.cy
        ticks = 13
        for i in range(ticks):
            f = i / float(ticks - 1)
            ang = math.radians(135.0 + 270.0 * f)
            inner = 20.0
            outer = 24.0 if f <= t + 0.001 else 22.0
            x1 = cx + math.cos(ang) * inner
            y1 = cy + math.sin(ang) * inner
            x2 = cx + math.cos(ang) * outer
            y2 = cy + math.sin(ang) * outer
            color = ("#7fe4ff" if f <= t + 0.001 else "#2b3a48")
            if active and f > t:
                color = "#3b4d5f"
            pygame.draw.line(sc, color, (x1, y1), (x2, y2), 2)

        # Drop shadow under rotary knob
        pygame.draw.circle(sc, "#080b0f", (cx + 1, cy + 4), 19)
        pygame.draw.circle(sc, "#0a0e14", (cx, cy), 19)
        pygame.draw.circle(sc, "#6a778c" if active else "#434d5d",
                           (cx, cy), 18, 1)
        pygame.draw.circle(sc, "#343d4b", (cx, cy), 17)
        pygame.draw.circle(sc, "#242b36", (cx, cy), 15)
        pygame.draw.circle(sc, "#1b212b", (cx, cy), 12)
        pygame.draw.arc(sc, "#6e7b90" if active else "#4f596b",
                        (cx - 16, cy - 16, 32, 32), math.radians(25),
                        math.radians(155), 1)
        pygame.draw.circle(sc, "#343d4b", (cx, cy), 10, 1)

        ang = math.radians(135.0 + 270.0 * t)
        x1 = cx + math.cos(ang) * 4
        y1 = cy + math.sin(ang) * 4
        x2 = cx + math.cos(ang) * 14
        y2 = cy + math.sin(ang) * 14
        pygame.draw.line(sc, "#8be9ff", (x1, y1), (x2, y2), 3)
        pygame.draw.circle(sc, "#dff9ff", (int(x2), int(y2)), 2)

        label_color = "#8fb8ca" if active else "#5f8fa5"
        value_color = "#8be9ff" if active else "#6fc9e6"
        self.app.text(self.label, 8, label_color, True, (cx, cy + 22),
                      center=True)
        self.app.text(self.fmt(self.value), 10, value_color, True,
                      (cx, cy + 34), center=True)
