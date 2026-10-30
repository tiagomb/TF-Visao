import cv2
import numpy as np
import math

class Canvas:
    """Gerencia a superfície de desenho (buffer virtual), as ferramentas de pintura e o estado do traço atual."""
    
    def __init__(self, width=1280, height=720):
        """Inicializa a tela opaca com as dimensões fornecidas e zera as coordenadas do cursor anterior."""
        self.canvas = np.zeros((height, width, 3), np.uint8)
        self.px, self.py = 0, 0

    def draw(self, x, y, color, thickness):
        """Desenha uma linha contínua a partir do último ponto registrado até o ponto atual."""
        # Se for o início de um novo traço, iguala o ponto anterior ao atual para evitar puxar uma linha da origem (0,0)
        if self.px == 0 and self.py == 0:
            self.px, self.py = x, y
        
        cv2.line(self.canvas, (self.px, self.py), (x, y), color, thickness)
        self.px, self.py = x, y

    def reset_cursor(self):
        """Interrompe o traço atual, zerando o cursor para que a próxima linha não se conecte à recém-desenhada."""
        self.px, self.py = 0, 0

    def clear(self):
        """Limpa toda a tela, preenchendo o array com zeros (preto puro)."""
        self.canvas = np.zeros_like(self.canvas)

    def flood_fill(self, x, y, color):
        """Preenche uma área contígua de cores similares com uma nova cor (ferramenta balde de tinta)."""
        h, w = self.canvas.shape[:2]
        # O OpenCV exige que a máscara para a função floodFill seja 2 pixels maior que a imagem em cada dimensão
        mask = np.zeros((h + 2, w + 2), np.uint8)
        cv2.floodFill(self.canvas, mask, (x, y), color, (10, 10, 10), (10, 10, 10), 4)

    def get_polygon_pts(self, center_x, center_y, sides, size, rotation=0):
        """Calcula e retorna os vértices (pontos 2D) de um polígono regular baseado na quantidade de lados e rotação."""
        if sides < 3:
            return None
            
        pts = []
        for i in range(sides):
            # Calcula o ângulo de cada vértice em radianos, aplicando -90 graus no eixo visual para apontar "para cima" por padrão
            angle = math.radians(rotation + (360 / sides) * i - 90)
            x = int(center_x + size * math.cos(angle))
            y = int(center_y + size * math.sin(angle))
            pts.append([x, y])
            
        return np.array(pts, np.int32).reshape((-1, 1, 2))