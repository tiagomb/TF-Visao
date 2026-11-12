import cv2
import numpy as np
import math
from collections import deque


class Canvas:
    """Superfície de desenho única (traços, linhas, polígonos consolidados e preenchimentos),
    com histórico de desfazer/refazer."""

    def __init__(self, width=1280, height=720, max_undo=20):
        self.canvas = np.zeros((height, width, 3), np.uint8)
        # None = nenhum traço em andamento (evita o bug do sentinela (0,0))
        self.px, self.py = None, None
        self._undo = deque(maxlen=max_undo)
        self._redo = deque(maxlen=max_undo)

    # ---------- histórico ----------
    def push_undo(self):
        """Guarda um snapshot do canvas antes de uma ação destrutiva.
        Uma ação nova invalida o 'futuro': a pilha de refazer é esvaziada."""
        self._undo.append(self.canvas.copy())
        self._redo.clear()

    def undo(self):
        if self._undo:
            self._redo.append(self.canvas.copy())
            self.canvas = self._undo.pop()
            self.reset_cursor()
            return True
        return False

    def redo(self):
        """Reaplica o último estado desfeito (empilha direto em _undo, sem passar por push_undo,
        que apagaria a pilha de refazer)."""
        if self._redo:
            self._undo.append(self.canvas.copy())
            self.canvas = self._redo.pop()
            self.reset_cursor()
            return True
        return False

    # ---------- caneta / borracha ----------
    def draw(self, x, y, color, thickness):
        """Desenha um segmento do último ponto até o atual. O início de um traço gera um snapshot de undo."""
        if self.px is None:
            self.push_undo()
            self.px, self.py = x, y
        cv2.line(self.canvas, (self.px, self.py), (x, y), color, thickness)
        self.px, self.py = x, y

    def reset_cursor(self):
        self.px, self.py = None, None

    # ---------- formas (já na mesma camada dos desenhos) ----------
    def draw_line(self, p1, p2, color, thickness):
        self.push_undo()
        cv2.line(self.canvas, p1, p2, color, thickness)

    def draw_polygon(self, pts, color, thickness):
        """Consolida um polígono no canvas (contorno vazado). A partir daqui o balde respeita suas linhas."""
        if pts is None:
            return
        self.push_undo()
        cv2.polylines(self.canvas, [pts], True, color, thickness)

    def clear(self):
        self.push_undo()
        self.canvas[:] = 0

    # ---------- balde ----------
    def flood_fill(self, x, y, color, tolerance=12):
        """Balde de tinta. Usa FIXED_RANGE (compara com o pixel semente, não com o vizinho),
        evitando 'vazamento' por gradientes."""
        h, w = self.canvas.shape[:2]
        x = int(min(max(x, 0), w - 1))
        y = int(min(max(y, 0), h - 1))

        if tuple(int(c) for c in self.canvas[y, x]) == tuple(color):
            return  # já está dessa cor

        self.push_undo()
        mask = np.zeros((h + 2, w + 2), np.uint8)
        flags = 4 | cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
        cv2.floodFill(self.canvas, mask, (x, y), color,
                      (tolerance,) * 3, (tolerance,) * 3, flags)

    # ---------- geometria ----------
    @staticmethod
    def get_polygon_pts(center_x, center_y, sides, size, rotation=0):
        """Vértices de um polígono regular (apontando para cima com rotation=0)."""
        if sides < 3:
            return None
        pts = []
        for i in range(sides):
            angle = math.radians(rotation + (360 / sides) * i - 90)
            pts.append([int(round(center_x + size * math.cos(angle))),
                        int(round(center_y + size * math.sin(angle)))])
        return np.array(pts, np.int32).reshape((-1, 1, 2))