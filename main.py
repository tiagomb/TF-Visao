import cv2
import numpy as np
import time
import math
from collections import deque
from hand import HandTracker
from canvas import Canvas
from ui import UIManager

class AirCanvasApp:
    def __init__(self):
        """Inicializa a aplicação, configurando câmera, rastreador, tela e variáveis de estado internas."""
        self.cap = cv2.VideoCapture(0)
        self.cap.set(3, 1280)
        self.cap.set(4, 720)
        
        self.tracker = HandTracker(max_hands=2, detection_con=0.8)
        self.canvas = Canvas(1280, 720)
        self.ui = UIManager()
        
        self.current_tool = "pen"
        self.current_color = (255, 0, 0)
        self.thickness = 15
        
        self.click_debounce = 0
        self.was_clicking = False
        
        self.polygons = []
        self.selected_poly_idx = -1
        
        self.timer_start = 0
        self.timer_pos = None
        self.timer_duration = 2.0
        
        self.line_start_pt = None
        
        # Histórico mantido para estabilizar o movimento do cursor
        self.cursor_history = deque(maxlen=5)

    def run(self):
        """Loop principal da aplicação que captura o vídeo, processa a interação e renderiza a interface."""
        while True:
            success, img = self.cap.read()
            if not success: break
            
            # Espelha a imagem para parecer um espelho
            img = cv2.flip(img, 1)
            img = self.tracker.find_hands(img)
            
            self._process_drawing(img)
            img = self._merge_and_render(img)
            
            cv2.imshow("Air Canvas", img)
            if self._handle_keyboard():
                break

        self.cap.release()
        cv2.destroyAllWindows()

    def _get_total_fingers(self, img):
        """Calcula e retorna a quantidade total de dedos levantados em todas as mãos detectadas na tela."""
        total = 0
        if self.tracker.results.multi_hand_landmarks:
            for i in range(len(self.tracker.results.multi_hand_landmarks)):
                lm, h_type = self.tracker.get_positions(img, hand_no=i)
                total += self.tracker.count_fingers(lm, h_type)
        return total

    def _get_polygon_at(self, cx, cy):
        """Verifica se as coordenadas (cx, cy) estão dentro de algum polígono e retorna seu índice."""
        # A iteração reversa (de trás para frente) garante que o polígono mais acima (maior z-index) seja selecionado primeiro
        for i in range(len(self.polygons)-1, -1, -1):
            poly = self.polygons[i]
            if math.hypot(cx - poly['cx'], cy - poly['cy']) <= poly['size']:
                return i
        return -1

    def _process_drawing(self, img):
        """Processa as posições da mão e coordena os estados de clique, seleção e colisão com a UI."""
        lm_list, _ = self.tracker.get_positions(img, hand_no=0)
        
        if len(lm_list) != 0:
            raw_clicking, (raw_cx, raw_cy), pinch_dist, angle = self.tracker.is_clicking(lm_list)
            
            hand_angle = 0
            if len(lm_list) > 9:
                x0, y0 = lm_list[0][1], lm_list[0][2]
                x9, y9 = lm_list[9][1], lm_list[9][2]
                hand_angle = math.degrees(math.atan2(y9 - y0, x9 - x0))
            
            # Aplica um pequeno delay (debounce) para evitar falsos negativos quando a mão pisca ou perde o tracking temporariamente
            if raw_clicking:
                self.click_debounce = 3
                is_clicking = True
            else:
                if self.click_debounce > 0:
                    self.click_debounce -= 1
                    is_clicking = True
                else:
                    is_clicking = False
                    
            just_clicked = is_clicking and not self.was_clicking
            
            self.cursor_history.append((raw_cx, raw_cy))
            # Suaviza a posição do cursor no eixo tirando a média das últimas posições registradas
            cx = int(np.mean([pt[0] for pt in self.cursor_history]))
            cy = int(np.mean([pt[1] for pt in self.cursor_history]))
            
            if just_clicked and self.current_tool == "polygon":
                self.selected_poly_idx = self._get_polygon_at(cx, cy)
            
            if is_clicking:
                tool_hit = self.ui.check_tool_collision(cx, cy)
                color_hit = self.ui.check_color_collision(cx, cy)
                
                if tool_hit:
                    if tool_hit == "trash":
                        self.canvas.clear()
                        self.polygons.clear()
                        self.selected_poly_idx = -1
                    else:
                        self.current_tool = tool_hit
                        self.selected_poly_idx = -1
                    self.canvas.reset_cursor()
                elif color_hit:
                    self.current_color = color_hit
                    if self.current_tool == "eraser":
                        self.current_tool = "pen"
                    self.canvas.reset_cursor()
                elif cy > self.ui.top_y2 + 20 and cx < self.ui.color_cx - 60:
                    self._execute_tool(cx, cy, pinch_dist, is_clicking, img, hand_angle) 
            else:
                self._execute_tool(cx, cy, pinch_dist, False, img, hand_angle) 
                self.canvas.reset_cursor()
                
            self.was_clicking = is_clicking
            self._draw_cursor(img, cx, cy, is_clicking)
        else:
            self.cursor_history.clear()
            self.canvas.reset_cursor()
            self.was_clicking = False
            self.timer_pos = None

    def _execute_tool(self, cx, cy, pinch_dist, is_clicking, img, hand_angle=0):
        """Roteia e executa a lógica específica de desenho baseada na ferramenta selecionada atualmente."""
        color_to_use = (0, 0, 0) if self.current_tool == "eraser" else self.current_color
        
        if self.current_tool in ["pen", "eraser"]:
            if is_clicking:
                # A borracha utiliza um raio de ação fixamente maior para facilitar o apagamento das linhas
                current_thickness = self.thickness if self.current_tool != "eraser" else 50
                self.canvas.draw(cx, cy, color_to_use, current_thickness)
                
        elif self.current_tool == "bucket":
            if is_clicking:
                self.canvas.flood_fill(cx, cy, color_to_use)
                self.canvas.reset_cursor()
                
        elif self.current_tool == "polygon":
            self._handle_polygon_tool(cx, cy, pinch_dist, is_clicking, img, hand_angle)
                
        elif self.current_tool == "line":
            if is_clicking:
                if self.line_start_pt is None:
                    self.line_start_pt = (cx, cy)
                else:
                    cv2.line(img, self.line_start_pt, (cx, cy), color_to_use, self.thickness)
            else:
                if self.line_start_pt is not None:
                    cv2.line(self.canvas.canvas, self.line_start_pt, (cx, cy), color_to_use, self.thickness)
                    self.line_start_pt = None

    def _handle_polygon_tool(self, cx, cy, pinch_dist, is_clicking, img, hand_angle):
        """Gerencia o ciclo de vida (criação e edição contínua) das formas geométricas (polígonos)."""
        if self.selected_poly_idx != -1 and self.selected_poly_idx < len(self.polygons):
            poly = self.polygons[self.selected_poly_idx]
            poly['size'] = max(10, min(pinch_dist * 1.5, 800))
            
            # O ângulo é incrementado em +90 graus para atuar como fator de correção do eixo do pulso em relação ao campo visual (fazer o apontamento "para cima" zerar a rotação)
            poly['rotation'] = hand_angle + 90
            self.timer_pos = None
        else:
            if not is_clicking:
                if self.timer_pos is None:
                    self.timer_pos = (cx, cy)
                    self.timer_start = time.time()
                else:
                    # Trava o centro da contagem com uma margem de raio 30; caso o cursor saia dessa área, o timer zera
                    if math.hypot(cx - self.timer_pos[0], cy - self.timer_pos[1]) < 30:
                        elapsed = time.time() - self.timer_start
                        progress = min(360, int((elapsed / self.timer_duration) * 360))
                        
                        sides = max(3, self._get_total_fingers(img))
                        preview_pts = self.canvas.get_polygon_pts(cx, cy, sides, 60, 0)
                        if preview_pts is not None:
                            cv2.polylines(img, [preview_pts], True, self.current_color, self.thickness)
                        
                        # Desenha um anel de carregamento em volta da prévia geométrica para dar feedback de progresso da criação
                        cv2.ellipse(img, (cx, cy), (80, 80), -90, 0, progress, self.current_color, 4)
                        
                        if elapsed >= self.timer_duration:
                            self.polygons.append({
                                'cx': cx, 'cy': cy, 'sides': sides, 'size': 60,
                                'color': self.current_color, 'rotation': 0, 'thickness': self.thickness
                            })
                            self.timer_pos = None
                    else:
                        self.timer_pos = (cx, cy)
                        self.timer_start = time.time()
            else:
                self.timer_pos = None

    def _draw_cursor(self, img, cx, cy, is_clicking):
        """Renderiza o cursor e o estado do clique na tela visual, respeitando as fronteiras de interface."""
        if cx < self.ui.color_cx - 60 and cy > self.ui.top_y2 + 20:
            radius = self.thickness if self.current_tool != "eraser" else 50
            cursor_color = (150, 150, 150) if self.current_tool == "eraser" else self.current_color
            if not is_clicking:
                cv2.circle(img, (cx, cy), radius, cursor_color, 2)
                cv2.circle(img, (cx, cy), 2, cursor_color, -1)
            else:
                cv2.circle(img, (cx, cy), radius, cursor_color, -1)

    def _merge_and_render(self, img):
        """Mescla o buffer virtual com o feed da câmera da webcam, sobrepondo os polígonos dinâmicos por cima."""
        temp_canvas = self.canvas.canvas.copy()
        
        for poly in self.polygons:
            pts = self.canvas.get_polygon_pts(poly['cx'], poly['cy'], poly['sides'], poly['size'], poly['rotation'])
            if pts is not None:
                # O uso de polylines com parâmetro isClosed=True garante o contorno vazado (ausência de preenchimento interior)
                cv2.polylines(temp_canvas, [pts], True, poly['color'], poly.get('thickness', self.thickness))

        # Uma máscara em tons de cinza identifica os traços presentes no canvas opaco para recortá-los e combiná-los sobre a webcam
        mask = cv2.cvtColor(temp_canvas, cv2.COLOR_BGR2GRAY)
        _, mask = cv2.threshold(mask, 1, 255, cv2.THRESH_BINARY)
        
        blended = cv2.addWeighted(img, 0.4, temp_canvas, 0.8, 0)
        img[mask > 0] = blended[mask > 0]
        
        for i, poly in enumerate(self.polygons):
            if i == self.selected_poly_idx:
                pts = self.canvas.get_polygon_pts(poly['cx'], poly['cy'], poly['sides'], poly['size'], poly['rotation'])
                if pts is not None:
                    # Renderiza um fundo branco por trás do polígono selecionado para mostrar a seleção
                    cv2.polylines(img, [pts], True, (255, 255, 255), poly.get('thickness', self.thickness) + 4)
                    cv2.polylines(img, [pts], True, poly['color'], poly.get('thickness', self.thickness))
        
        return self.ui.draw_ui(img, self.current_tool, self.current_color)

    def _handle_keyboard(self):
        """Interpreta as teclas pressionadas, permitindo encerrar o programa ou salvar a tela atual do canvas."""
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            return True
        elif key == ord('s'):
            save_img = self.canvas.canvas.copy()
            for poly in self.polygons:
                pts = self.canvas.get_polygon_pts(poly['cx'], poly['cy'], poly['sides'], poly['size'], poly['rotation'])
                if pts is not None:
                    cv2.polylines(save_img, [pts], True, poly['color'], poly.get('thickness', self.thickness))
            
            gray = cv2.cvtColor(save_img, cv2.COLOR_BGR2GRAY)
            _, alpha = cv2.threshold(gray, 1, 255, cv2.THRESH_BINARY)
            
            b, g, r = cv2.split(save_img)
            transparent_img = cv2.merge((b, g, r, alpha))
            
            cv2.imwrite("canvas.png", transparent_img)
            print("Salvo em canvas.png")
        return False

if __name__ == "__main__":
    app = AirCanvasApp()
    app.run()