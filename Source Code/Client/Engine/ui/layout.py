"""Where a menu's buttons go: a grid anchored on the window, sized for a 1080-tall window."""

from dataclasses import dataclass

import pygame


@dataclass
class ButtonLayout:
    x: float = 0.5          # horizontal centre of the grid, as a fraction of the window width
    y: float = 0.45         # top of the grid, as a fraction of the window height
    width: int = 520        # button size and gap, in pixels at 1080 tall (scaled with the window)
    height: int = 96
    gap: int = 28
    columns: int = 1        # buttons fill left to right, then down; a short last row is centred

    def rects(self, count, window_width, window_height):
        s = window_height / 1080.0
        w, h, gap = int(self.width * s), int(self.height * s), int(self.gap * s)
        columns = max(1, min(self.columns, count))
        left = int(self.x * window_width) - (columns * w + (columns - 1) * gap) // 2
        top = int(self.y * window_height)
        last_row = (count - 1) // columns
        in_last_row = count - last_row * columns
        rects = []
        for i in range(count):
            row = i // columns
            shift = 0
            if row == last_row:
                shift = (columns - in_last_row) * (w + gap) // 2
            rects.append(pygame.Rect(left + shift + (i % columns) * (w + gap), top + row * (h + gap), w, h))
        return rects
