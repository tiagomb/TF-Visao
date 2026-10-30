import cv2
import mediapipe as mp
import math

class HandTracker:
    """Encapsula o motor de rastreamento do MediaPipe para extrair marcos (landmarks) das mãos e identificar gestos."""
    
    def __init__(self, static_mode=False, max_hands=2, detection_con=0.8, track_con=0.5):
        """Inicializa e configura os limiares de confiança da inteligência artificial de detecção de mãos."""
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=static_mode, 
            max_num_hands=max_hands, 
            min_detection_confidence=detection_con, 
            min_tracking_confidence=track_con
        )
        self.mp_draw = mp.solutions.drawing_utils
        
        # Índices dos landmarks correspondentes exclusivamente às pontas dos 5 dedos
        self.tip_ids = [4, 8, 12, 16, 20]

    def find_hands(self, img, draw=True):
        """Processa a imagem para encontrar as mãos e, opcionalmente, desenha o esqueleto anatômico sobre a imagem."""
        # O MediaPipe requer imagens com canais no formato RGB, enquanto o OpenCV lê em BGR nativamente
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        self.results = self.hands.process(img_rgb)
        
        if self.results.multi_hand_landmarks and draw:
            for hand_lms in self.results.multi_hand_landmarks:
                self.mp_draw.draw_landmarks(img, hand_lms, self.mp_hands.HAND_CONNECTIONS)
                
        return img

    def get_positions(self, img, hand_no=0):
        """Extrai os marcos de uma mão específica e converte suas posições normalizadas para coordenadas absolutas de tela."""
        lm_list = []
        hand_type = "Right"
        
        if self.results.multi_hand_landmarks and len(self.results.multi_hand_landmarks) > hand_no:
            my_hand = self.results.multi_hand_landmarks[hand_no]
            
            if self.results.multi_handedness:
                hand_type = self.results.multi_handedness[hand_no].classification[0].label
                
            h, w, c = img.shape
            for id, lm in enumerate(my_hand.landmark):
                # Converte as coordenadas relativas (0.0 a 1.0) para coordenadas exatas em pixels usando as dimensões da câmera
                cx, cy = int(lm.x * w), int(lm.y * h)
                lm_list.append([id, cx, cy])
                
        return lm_list, hand_type

    def count_fingers(self, lm_list, hand_type):
        """Retorna o número de dedos estendidos analisando a posição geométrica de suas pontas em relação às articulações."""
        if not lm_list: return 0
        fingers = []
        
        # O polegar dobra no eixo X, então sua lógica depende da lateralidade da mão (esquerda vs direita)
        if hand_type == "Left": 
            fingers.append(1 if lm_list[self.tip_ids[0]][1] > lm_list[self.tip_ids[0] - 1][1] else 0)
        else: 
            fingers.append(1 if lm_list[self.tip_ids[0]][1] < lm_list[self.tip_ids[0] - 1][1] else 0)

        # Para os 4 dedos restantes, verifica-se no eixo Y: o dedo está levantado se a ponta estiver mais alta (valor Y menor) que a articulação
        for id in range(1, 5):
            fingers.append(1 if lm_list[self.tip_ids[id]][2] < lm_list[self.tip_ids[id] - 2][2] else 0)
                
        return fingers.count(1)

    def is_clicking(self, lm_list, threshold=60):
        """Avalia se há um gesto de pinça (clique) calculando a distância euclidiana entre as pontas do polegar e do indicador."""
        if not lm_list:
            return False, (0, 0), 0, 0
        
        # Extrai coordenadas do polegar (índice 4) e do indicador (índice 8)
        x1, y1 = lm_list[4][1], lm_list[4][2]
        x2, y2 = lm_list[8][1], lm_list[8][2]
        
        # Calcula um ponto focal (cursor)
        cx, cy = int(x1 * 0.3 + x2 * 0.7), int(y1 * 0.3 + y2 * 0.7)
        length = math.hypot(x2 - x1, y2 - y1)
        angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
        
        return length < threshold, (cx, cy), length, angle