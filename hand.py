import cv2
import mediapipe as mp
import math


def _dist(a, b):
    return math.hypot(a[1] - b[1], a[2] - b[2])


class HandTracker:
    """Encapsula o MediaPipe Hands: landmarks, contagem de dedos, pinça e ângulo da mão."""

    # Pinça relativa ao tamanho da mão.
    # Liga abaixo de PINCH_ON, só desliga acima de PINCH_OFF (evita "tremer" o clique).
    PINCH_ON = 0.28
    PINCH_OFF = 0.35
    # Peso do indicador no ponto do cursor
    CURSOR_INDEX_WEIGHT = 0.85

    def __init__(self, static_mode=False, max_hands=2, detection_con=0.7, track_con=0.6,
                 model_complexity=1, preferred_hand="Right"):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=static_mode,
            max_num_hands=max_hands,
            model_complexity=model_complexity,
            min_detection_confidence=detection_con,
            min_tracking_confidence=track_con,
        )
        self.mp_draw = mp.solutions.drawing_utils
        self.preferred_hand = preferred_hand
        self.results = None
        self.pinching = False

    def find_hands(self, img, draw=True):
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        img_rgb.flags.writeable = False  # pequeno ganho de desempenho
        self.results = self.hands.process(img_rgb)

        if draw and self.results.multi_hand_landmarks:
            for hand_lms in self.results.multi_hand_landmarks:
                self.mp_draw.draw_landmarks(img, hand_lms, self.mp_hands.HAND_CONNECTIONS)
        return img

    def num_hands(self):
        if self.results and self.results.multi_hand_landmarks:
            return len(self.results.multi_hand_landmarks)
        return 0

    def pick_hand_index(self):
        """Escolhe sempre a mesma mão para o cursor (evita o cursor 'pular' entre as duas mãos)."""
        if self.num_hands() == 0:
            return None
        if self.results.multi_handedness:
            for i, h in enumerate(self.results.multi_handedness):
                if h.classification[0].label == self.preferred_hand:
                    return i
        return 0

    def get_positions(self, img, hand_no=None):
        """Retorna ([[id, x, y], ...], lateralidade). hand_no=None usa a mão preferida."""
        if hand_no is None:
            hand_no = self.pick_hand_index()
        if hand_no is None or hand_no >= self.num_hands():
            return [], "Right"

        hand_type = "Right"
        if self.results.multi_handedness:
            hand_type = self.results.multi_handedness[hand_no].classification[0].label

        h, w, _ = img.shape
        my_hand = self.results.multi_hand_landmarks[hand_no]
        lm_list = [[i, int(lm.x * w), int(lm.y * h)] for i, lm in enumerate(my_hand.landmark)]
        return lm_list, hand_type

    def count_fingers(self, lm_list):
        """Dedos estendidos. Usa distâncias (e não eixos X/Y), então funciona com a mão rotacionada
        e dispensa a lateralidade."""
        if not lm_list:
            return 0
        count = 0
        # Polegar: ponta mais longe da base do mindinho que a articulação IP
        if _dist(lm_list[4], lm_list[17]) > _dist(lm_list[3], lm_list[17]):
            count += 1
        # Demais dedos: ponta mais longe do punho que a articulação PIP
        for tip in (8, 12, 16, 20):
            if _dist(lm_list[tip], lm_list[0]) > _dist(lm_list[tip - 2], lm_list[0]):
                count += 1
        return count

    def get_pinch(self, lm_list):
        """Retorna (pinçando, (cx, cy), razão_pinça, tamanho_da_mão).
        A razão é independente da distância da mão à câmera."""
        if not lm_list:
            self.pinching = False
            return False, (0, 0), 0.0, 0.0

        hand_size = max(_dist(lm_list[0], lm_list[9]), 1.0)
        x1, y1 = lm_list[4][1], lm_list[4][2]
        x2, y2 = lm_list[8][1], lm_list[8][2]
        ratio = math.hypot(x2 - x1, y2 - y1) / hand_size

        if self.pinching:
            self.pinching = ratio < self.PINCH_OFF
        else:
            self.pinching = ratio < self.PINCH_ON

        w = self.CURSOR_INDEX_WEIGHT
        cx, cy = int(x1 * (1 - w) + x2 * w), int(y1 * (1 - w) + y2 * w)
        return self.pinching, (cx, cy), ratio, hand_size

    @staticmethod
    def get_hand_angle(lm_list):
        """Ângulo (graus) do vetor punho -> base do dedo médio."""
        if len(lm_list) <= 9:
            return 0.0
        return math.degrees(math.atan2(lm_list[9][2] - lm_list[0][2],
                                       lm_list[9][1] - lm_list[0][1]))