import cv2

class UIManager:
    """Gerencia a renderização dos componentes visuais e a lógica matemática de colisão dos botões da interface."""
    
    def __init__(self):
        """Mapeia os botões superiores de ferramentas e as opções da paleta lateral de cores com suas respectivas dimensões."""
        self.colors = [
            (255, 0, 0),    # Azul
            (0, 255, 0),    # Verde
            (0, 0, 255),    # Vermelho
            (0, 255, 255),  # Amarelo
            (255, 0, 255)   # Magenta
        ]
        
        # Faixa vertical (eixo Y) designada para os botões do cabeçalho
        self.top_y1 = 15
        self.top_y2 = 85
        
        # Posição X da coluna onde ficam as amostras da paleta de cores
        self.color_cx = 1180

        # Estrutura do menu: (Rótulo do botão, ID interno da ferramenta, x_inicial, x_final, cor_do_fundo)
        self.tools = [
            ("CANETA", "pen", 20, 180, (0, 0, 255)),
            ("BALDE", "bucket", 200, 360, (255, 0, 0)),
            ("POLIG", "polygon", 380, 540, (0, 255, 255)),
            ("BORRACHA", "eraser", 560, 750, (100, 100, 100)),
            ("LINHA", "line", 770, 950, (0, 165, 255)),
            ("LIXEIRA", "trash", 970, 1150, (50, 50, 50))
        ]

    def in_canvas_area(self, cx, cy):
        """True se o ponto está na área livre de desenho (fora do cabeçalho e da paleta)."""
        return cy > self.top_y2 + 20 and cx < self.color_cx - 60

    def draw_ui(self, img, current_tool, current_color):
        """Imprime a barra de navegação no topo e os círculos de cores nas laterais do frame capturado."""
        for label, tool_name, x1, x2, bg_color in self.tools:
            is_active = current_tool == tool_name
            # Se a ferramenta está selecionada, preenche o retângulo com a cor do botão (-1), do contrário, só traça o contorno (2)
            cv2.rectangle(img, (x1, self.top_y1), (x2, self.top_y2), bg_color, -1 if is_active else 2)
            
            font_scale = 0.7 if len(label) > 6 else 0.8
            cv2.putText(img, label, (x1 + 10, self.top_y1 + 45), cv2.FONT_HERSHEY_SIMPLEX, font_scale, 
                        (255, 255, 255) if is_active else bg_color, 2)

        for i, color in enumerate(self.colors):
            cy = 160 + (i * 100)
            # Cria um halo luminoso de destaque se a cor iterada for a cor atual selecionada (ignorando se estiver no modo borracha)
            if color == current_color and current_tool != "eraser":
                cv2.circle(img, (self.color_cx, cy), 45, (255, 255, 255), -1)
            cv2.circle(img, (self.color_cx, cy), 35, color, -1)

        return img

    def draw_hint(self, img, text):
        """Barra de dica no rodapé. (cv2.putText não suporta acentos: use texto ASCII.)"""
        h, w = img.shape[:2]
        cv2.rectangle(img, (0, h - 40), (w, h), (0, 0, 0), -1)
        cv2.putText(img, text, (15, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)

    def check_tool_collision(self, cx, cy):
        """Retorna o ID da ferramenta caso a posição do cursor colida com as bordas virtuais de um dos botões superiores."""
        if self.top_y1 <= cy <= self.top_y2:
            for _, tool_name, x1, x2, _ in self.tools:
                if x1 <= cx <= x2:
                    return tool_name
        return None

    def check_color_collision(self, cx, cy):
        """Retorna o código RGB da cor caso a posição do cursor sobreponha as hitboxes circulares da barra lateral."""
        if cx > self.color_cx - 50:
            for i, color in enumerate(self.colors):
                color_cy = 160 + (i * 100)
                # Verifica a distância no eixo Y para saber se o cursor tocou na área sensível (raio de 50px) do círculo atual
                if abs(cy - color_cy) < 50:
                    return color
        return None