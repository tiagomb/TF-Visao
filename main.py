import cv2
import numpy as np
import time
import math
from collections import deque, Counter

from hand import HandTracker
from canvas import Canvas
from ui import UIManager
from filters import OneEuroFilter


FRAME_W, FRAME_H = 1280, 720
PREFERRED_HAND = "Left"       # mão que controla o cursor (espelhado)
PEN_THICKNESS = 15
ERASER_THICKNESS = 50
OVERLAY_ALPHA = 0.85           # opacidade dos traços sobre a câmera (0..1)

CLICK_RELEASE_GRACE = 2        # frames de tolerância ao soltar a pinça
CURSOR_MIN_CUTOFF = 1.5        # One Euro: menor = mais suave parado
CURSOR_BETA = 0.02             # One Euro: maior = menos atraso em movimento rápido

POLY_CREATE_HOLD = 2.0         # segundos parado para criar o polígono
POLY_HOLD_RADIUS = 30          # tolerância de movimento durante a contagem (px)
POLY_START_SIZE = 60
POLY_MIN_SIZE, POLY_MAX_SIZE = 20, 600
POLY_ENGAGE_RATIO = 0.8        # abertura polegar-indicador em que a edição "engata"
POLY_SCALE_GAIN = 5          # sensibilidade do zoom (expoente)
POLY_SMOOTH = 0.4              # 0..1, quanto maior mais rápido segue o alvo
POLY_GRAB_MARGIN = 20          # folga extra para agarrar o polígono (px)

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def wrap_angle(a):
    """Normaliza um ângulo para [-180, 180)."""
    return (a + 180) % 360 - 180


class AirCanvasApp:
    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # menos latência (nem todo driver respeita)

        self.tracker = HandTracker(max_hands=2, preferred_hand=PREFERRED_HAND)
        self.canvas = Canvas(FRAME_W, FRAME_H)
        self.ui = UIManager()

        self.current_tool = "pen"
        self.current_color = (255, 0, 0)
        self.thickness = PEN_THICKNESS

        self.click_debounce = 0
        self.was_clicking = False
        self.show_skeleton = True

        # Polígono ativo (editável). None = nenhum. Ao confirmar, vai para o canvas.
        self.active_poly = None
        self.grab_offset = None   # (dx, dy) entre o centro do polígono e o cursor ao agarrar
        self.edit_ref = None      

        self.timer_start = 0
        self.timer_pos = None
        self.sides_history = deque(maxlen=10)

        self.line_start_pt = None

        self.fx = OneEuroFilter(CURSOR_MIN_CUTOFF, CURSOR_BETA)
        self.fy = OneEuroFilter(CURSOR_MIN_CUTOFF, CURSOR_BETA)

    def run(self):
        while True:
            success, img = self.cap.read()
            if not success:
                break

            img = cv2.flip(img, 1)
            if img.shape[1] != FRAME_W or img.shape[0] != FRAME_H:
                img = cv2.resize(img, (FRAME_W, FRAME_H))  # a câmera pode ignorar a resolução pedida

            img = self.tracker.find_hands(img, draw=self.show_skeleton)
            self.process_drawing(img)
            img = self.merge_and_render(img)

            cv2.imshow("Air Canvas", img)
            if self.handle_keyboard():
                break

        self.cap.release()
        self.tracker.close()
        cv2.destroyAllWindows()

    def get_total_fingers(self, img):
        total = 0
        for i in range(self.tracker.num_hands()):
            lm, _ = self.tracker.get_positions(img, hand_no=i)
            total += self.tracker.count_fingers(lm)
        return total

    def on_hand_lost(self):
        self.fx.reset()
        self.fy.reset()
        self.canvas.reset_cursor()
        self.was_clicking = False
        self.click_debounce = 0
        self.timer_pos = None
        self.grab_offset = None
        self.edit_ref = None
        self.line_start_pt = None

    def process_drawing(self, img):
        lm_list, _ = self.tracker.get_positions(img)
        if not lm_list:
            self.on_hand_lost()
            return

        raw_click, (raw_cx, raw_cy), ratio, _ = self.tracker.get_pinch(lm_list)
        hand_angle = self.tracker.get_hand_angle(lm_list)

        # Pequena tolerância ao soltar (tracking pode falhar por 1-2 frames)
        if raw_click:
            self.click_debounce = CLICK_RELEASE_GRACE
            is_clicking = True
        elif self.click_debounce > 0:
            self.click_debounce -= 1
            is_clicking = True
        else:
            is_clicking = False
        just_clicked = is_clicking and not self.was_clicking

        # Suavização adaptativa + limites da tela (evita índices fora da imagem)
        t = time.perf_counter()
        cx = int(clamp(self.fx(raw_cx, t), 0, FRAME_W - 1))
        cy = int(clamp(self.fy(raw_cy, t), 0, FRAME_H - 1))
        in_canvas = self.ui.in_canvas_area(cx, cy)

        # Botões só ativam no "toque" (início da pinça), não ao arrastar por cima deles
        if not (just_clicked and self.handle_ui_click(cx, cy)):
            self.execute_tool(cx, cy, ratio, is_clicking, just_clicked, in_canvas, img, hand_angle)

        self.was_clicking = is_clicking
        self.draw_cursor(img, cx, cy, is_clicking, in_canvas)

    def handle_ui_click(self, cx, cy):
        """Trata clique em botões/paleta. Retorna True se o clique foi consumido pela UI."""
        tool_hit = self.ui.check_tool_collision(cx, cy)
        color_hit = self.ui.check_color_collision(cx, cy)

        if tool_hit:
            if tool_hit == "trash":
                self.active_poly = None
                self.canvas.clear()
            else:
                self.commit_polygon()  # trocar de ferramenta (ou clicar em POLIG de novo) confirma
                self.current_tool = tool_hit
            self.line_start_pt = None
            self.canvas.reset_cursor()
            return True

        if color_hit:
            self.current_color = color_hit
            if self.current_tool == "eraser":
                self.current_tool = "pen"
            if self.active_poly:
                self.active_poly['color'] = color_hit  # recolore o polígono em edição
            self.canvas.reset_cursor()
            return True

        return False

    def execute_tool(self, cx, cy, ratio, is_clicking, just_clicked, in_canvas, img, hand_angle):
        tool = self.current_tool

        if tool in ("pen", "eraser"):
            if is_clicking and in_canvas:
                color = (0, 0, 0) if tool == "eraser" else self.current_color
                thick = ERASER_THICKNESS if tool == "eraser" else self.thickness
                self.canvas.draw(cx, cy, color, thick)
            else:
                self.canvas.reset_cursor()  # sair da área ou soltar encerra o traço

        elif tool == "bucket":
            if just_clicked and in_canvas:
                self.canvas.flood_fill(cx, cy, self.current_color)

        elif tool == "line":
            if is_clicking:
                if self.line_start_pt is None and in_canvas:
                    self.line_start_pt = (cx, cy)
                elif self.line_start_pt is not None:
                    cv2.line(img, self.line_start_pt, (cx, cy), self.current_color, self.thickness)
            elif self.line_start_pt is not None:
                self.canvas.draw_line(self.line_start_pt, (cx, cy), self.current_color, self.thickness)
                self.line_start_pt = None

        elif tool == "polygon":
            self.handle_polygon_tool(cx, cy, ratio, is_clicking, just_clicked, in_canvas, img, hand_angle)

    def hit_poly(self, poly, cx, cy):
        radius = max(poly['size'], 50) + POLY_GRAB_MARGIN
        return math.hypot(cx - poly['cx'], cy - poly['cy']) <= radius

    def commit_polygon(self):
        """Consolida o polígono ativo na mesma camada dos desenhos."""
        p = self.active_poly
        if p is None:
            return
        pts = self.canvas.get_polygon_pts(p['cx'], p['cy'], p['sides'], p['size'], p['rotation'])
        self.canvas.draw_polygon(pts, p['color'], p['thickness'])
        self.active_poly = None
        self.grab_offset = None
        self.edit_ref = None

    def edit_scale_rotation(self, poly, ratio, hand_angle):
        """Mão aberta (sem pinça): abertura polegar-indicador escala; giro do pulso rotaciona.
        Fechar abaixo disso reduz; abrir acima aumenta."""
        if ratio < HandTracker.PINCH_OFF:
            self.edit_ref = None
            return
        if self.edit_ref is None:
            if ratio >= POLY_ENGAGE_RATIO:
                self.edit_ref = {'ratio': ratio, 'angle': hand_angle,
                                 'size': poly['size'], 'rot': poly['rotation']}
            return

        ref = self.edit_ref
        target_size = clamp(ref['size'] * (ratio / ref['ratio']) ** POLY_SCALE_GAIN,
                            POLY_MIN_SIZE, POLY_MAX_SIZE)
        target_rot = ref['rot'] + wrap_angle(hand_angle - ref['angle'])

        poly['size'] += (target_size - poly['size']) * POLY_SMOOTH
        poly['rotation'] += wrap_angle(target_rot - poly['rotation']) * POLY_SMOOTH

    def handle_polygon_tool(self, cx, cy, ratio, is_clicking, just_clicked, in_canvas, img, hand_angle):
        poly = self.active_poly

        # ---- Polígono em edição ----
        if poly is not None:
            self.timer_pos = None

            if just_clicked:
                if self.hit_poly(poly, cx, cy):
                    self.grab_offset = (poly['cx'] - cx, poly['cy'] - cy)  # agarrou: vai mover
                else:
                    self.commit_polygon()  # pinça fora = confirma
                    return

            if is_clicking:
                self.edit_ref = None
                if self.grab_offset is not None:
                    poly['cx'] = clamp(cx + self.grab_offset[0], 0, FRAME_W - 1)
                    poly['cy'] = clamp(cy + self.grab_offset[1], 0, FRAME_H - 1)
            else:
                self.grab_offset = None
                self.edit_scale_rotation(poly, ratio, hand_angle)
            return

        # ---- Sem polígono: segurar parado com a mão aberta cria um ----
        if is_clicking or not in_canvas:
            self.timer_pos = None
            return

        if self.timer_pos is None or math.hypot(cx - self.timer_pos[0], cy - self.timer_pos[1]) >= POLY_HOLD_RADIUS:
            self.timer_pos = (cx, cy)
            self.timer_start = time.time()
            self.sides_history.clear()
            return

        elapsed = time.time() - self.timer_start
        progress = min(360, int(elapsed / POLY_CREATE_HOLD * 360))

        # Lados = moda dos últimos frames (a contagem de dedos oscila)
        self.sides_history.append(max(3, self.get_total_fingers(img)))
        sides = Counter(self.sides_history).most_common(1)[0][0]

        px, py = self.timer_pos
        preview = self.canvas.get_polygon_pts(px, py, sides, POLY_START_SIZE, 0)
        if preview is not None:
            cv2.polylines(img, [preview], True, self.current_color, self.thickness)
        cv2.ellipse(img, (px, py), (80, 80), -90, 0, progress, self.current_color, 4)

        if elapsed >= POLY_CREATE_HOLD:
            self.active_poly = {'cx': px, 'cy': py, 'sides': sides, 'size': float(POLY_START_SIZE),
                                'rotation': 0.0, 'color': self.current_color, 'thickness': self.thickness}
            self.timer_pos = None
            self.edit_ref = None
            self.grab_offset = None

    def draw_cursor(self, img, cx, cy, is_clicking, in_canvas):
        if in_canvas and self.current_tool in ("pen", "eraser"):
            # Raio = metade da espessura real do traço
            radius = (ERASER_THICKNESS if self.current_tool == "eraser" else self.thickness) // 2
            color = (150, 150, 150) if self.current_tool == "eraser" else self.current_color
            if is_clicking:
                cv2.circle(img, (cx, cy), radius, color, -1)
            else:
                cv2.circle(img, (cx, cy), radius, color, 2)
                cv2.circle(img, (cx, cy), 2, color, -1)
        else:
            # Cursor genérico (também visível sobre os botões)
            color = (255, 255, 255)
            cv2.circle(img, (cx, cy), 10, color, -1 if is_clicking else 2)

    def merge_and_render(self, img):
        layer = self.canvas.canvas
        mask = np.any(layer > 0, axis=2)  # qualquer canal > 0 (a conversão p/ cinza perdia tons escuros)

        # Pesos somam 1.0 (antes somavam 1.2 e estouravam o brilho)
        blended = cv2.addWeighted(img, 1 - OVERLAY_ALPHA, layer, OVERLAY_ALPHA, 0)
        img[mask] = blended[mask]

        hint = None
        p = self.active_poly
        if p is not None:
            pts = self.canvas.get_polygon_pts(p['cx'], p['cy'], p['sides'], p['size'], p['rotation'])
            cv2.polylines(img, [pts], True, (255, 255, 255), p['thickness'] + 4)
            cv2.polylines(img, [pts], True, p['color'], p['thickness'])
            cv2.circle(img, (int(p['cx']), int(p['cy'])), 5, (255, 255, 255), -1)
            hint = "Pinca dentro: MOVER | Mao aberta: abrir/fechar dedos = tamanho, girar pulso = rotacao | Pinca fora/ENTER: confirmar"
        elif self.current_tool == "polygon":
            hint = "Mao aberta parada 2s: cria poligono (n. de dedos = n. de lados)"

        img = self.ui.draw_ui(img, self.current_tool, self.current_color)
        if hint:
            self.ui.draw_hint(img, hint)
        return img

    def handle_keyboard(self):
        key = cv2.waitKey(1) & 0xFF
        if ord('A') <= key <= ord('Z'):
            key += 32  # Caps Lock: trata maiúscula como minúscula
        if key == ord('q'):
            return True
        elif key == ord('s'):
            self.commit_polygon()
            layer = self.canvas.canvas
            alpha = (np.any(layer > 0, axis=2) * 255).astype(np.uint8)
            b, g, r = cv2.split(layer)
            cv2.imwrite("canvas.png", cv2.merge((b, g, r, alpha)))
            print("Salvo em canvas.png")
        elif key == ord('z'):
            self.canvas.undo()
        elif key == ord('y'):
            self.canvas.redo()
        elif key == 13:   # ENTER confirma o polígono
            self.commit_polygon()
        elif key == 27:   # ESC descarta o polígono em edição
            self.active_poly = None
            self.grab_offset = None
            self.edit_ref = None
        elif key == ord('h'):
            self.show_skeleton = not self.show_skeleton
        return False


if __name__ == "__main__":
    AirCanvasApp().run()