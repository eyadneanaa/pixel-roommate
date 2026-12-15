"""Paints character-window content and speech bubbles."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics

DARK = QColor("#2a1f33")
PAPER = QColor("#fffdf5")
TEXT_FLAGS = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter
TRACER = QColor(255, 214, 90)
TRACER_HEAD = QColor(255, 255, 230)
BEAM_RGB =((255, 95, 170), (90, 220, 255), (255, 225, 80), (120, 255, 140), (190, 120, 255))


class Renderer:
    def __init__(self, bank, scale, font_family="Segoe UI"):
        self.bank = bank
        self.S = scale
        self.u = max(2, scale - 1)   # bubble border unit
        self.font = QFont(font_family)
        self.font.setPixelSize(max(11, 4 * scale))
        self.font.setBold(True)
        self.fm = QFontMetrics(self.font)
        self.bubble_maxw = 58 * scale

    # ------------------------------------------------------- character
    def paint_content(self, p, content, paused=False):
        if content is None:
            return
        layers, beams, alpha = content
        S = self.S
        for x0, y0, x1, y1, ci in beams:
            col = QColor(*BEAM_RGB[ci], alpha)
            n = max(abs(x1 - x0), abs(y1 - y0), 1)
            for i in range(n + 1):
                px = x0 + round((x1 - x0) * i / n)
                py = y0 + round((y1 - y0) * i / n)
                p.fillRect(px * S, py * S, S, S, col)
            p.fillRect((x1 - 2) * S, y1 * S, 5 * S, S, col)   # light spot on the floor
        for key, lx, ly in layers:
            if key[0] == "gun":     # placed by its grip, which moves as it rotates
                ax, ay = self.bank.anchor(key)
                lx, ly = lx - ax, ly - ay
            p.drawPixmap(lx * S, ly * S, self.bank.get(key))
        if paused:
            bx, by = 32 * S, 20 * S
            p.fillRect(bx, by, 7 * S, 7 * S, DARK)
            p.fillRect(bx + 2 * S, by + 2 * S, S, 3 * S, PAPER)
            p.fillRect(bx + 4 * S, by + 2 * S, S, 3 * S, PAPER)

    # -------------------------------------------------------- overlay
    def shots_rect(self, shots, ox, oy):
        """Bounding box (window px) of everything paint_shots draws, or None."""
        if not shots:
            return None
        tracers, impacts = shots
        pad = 8 * self.S
        xs, ys = [], []
        for x0, y0, x1, y1 in tracers:
            xs += (x0, x1)
            ys += (y0, y1)
        for x, y, *_ in impacts:
            xs.append(x)
            ys.append(y)
        if not xs:
            return None
        return QRect(min(xs) - ox - pad, min(ys) - oy - pad,
                     max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)

    def paint_shots(self, p, shots, ox, oy):
        """Bullet tracers and cracked-glass impacts, screen px offset by (ox, oy)."""
        if not shots:
            return
        tracers, impacts = shots
        S = self.S
        for x, y, var, flip, a in impacts:
            pm = self.bank.get(("fx", var, flip))
            p.setOpacity(a / 255.0)
            p.drawPixmap(x - ox - pm.width() // 2, y - oy - pm.height() // 2, pm)
        p.setOpacity(1.0)
        for x0, y0, x1, y1 in tracers:
            n = max(abs(x1 - x0), abs(y1 - y0)) // S + 1
            for i in range(n + 1):
                px = x0 + (x1 - x0) * i // n - ox
                py = y0 + (y1 - y0) * i // n - oy
                p.fillRect(px - px % S, py - py % S, S, S, TRACER if i < n - 1 else TRACER_HEAD)

    # ---------------------------------------------------------- bubble
    def bubble_size(self, text):
        """-> (width, height) including the tail below the box."""
        u = self.u
        tr = self.fm.boundingRect(QRect(0, 0, self.bubble_maxw, 400), TEXT_FLAGS, text)
        w = tr.width() + 2 * (4 * u)
        h = tr.height() + 2 * (3 * u) + 2 * u
        return w, h

    def paint_bubble(self, p, text, w, h, tail_x):
        """Pixel-style bubble filling (w, h); the tail tip is at (tail_x, h)."""
        u = self.u
        hb = h - 2 * u
        p.fillRect(u, 0, w - 2 * u, hb, DARK)
        p.fillRect(0, u, w, hb - 2 * u, DARK)
        p.fillRect(u, u, w - 2 * u, hb - 2 * u, PAPER)
        tx = int(min(max(tail_x, 2 * u), w - 4 * u))
        yb = hb - u
        p.fillRect(tx - u, yb, 4 * u, u, DARK)
        p.fillRect(tx, yb, 2 * u, u, PAPER)
        p.fillRect(tx - u, yb + u, 3 * u, u, DARK)
        p.fillRect(tx, yb + u, u, u, PAPER)
        p.fillRect(tx - u, yb + 2 * u, 2 * u, u, DARK)
        p.setFont(self.font)
        p.setPen(DARK)
        p.drawText(QRect(4 * u, 3 * u, w - 8 * u, hb - 6 * u), TEXT_FLAGS, text)
