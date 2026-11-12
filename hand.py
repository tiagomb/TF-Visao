import math
import os
import time
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

# Modelo oficial do HandLandmarker (baixado automaticamente na primeira execução)
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
DEFAULT_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")

# Topologia dos 21 landmarks da mão (pares de índices ligados por uma linha)
HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),            # polegar
    (0, 5), (5, 6), (6, 7), (7, 8),            # indicador
    (5, 9), (9, 10), (10, 11), (11, 12),       # médio
    (9, 13), (13, 14), (14, 15), (15, 16),     # anelar
    (13, 17), (17, 18), (18, 19), (19, 20),    # mindinho
    (0, 17),                                   # palma
)


def ensure_model(path):
    """Garante que o arquivo do modelo existe; baixa se necessário."""
    if os.path.exists(path):
        return path
    print(f"Baixando modelo do HandLandmarker para {path} ...")
    try:
        urllib.request.urlretrieve(MODEL_URL, path + ".part")
        os.replace(path + ".part", path)
    except Exception as e:
        if os.path.exists(path + ".part"):
            os.remove(path + ".part")
        raise RuntimeError(
            f"Não foi possível baixar o modelo ({e}).\n"
            f"Baixe manualmente em:\n  {MODEL_URL}\n"
            f"e salve como:\n  {path}") from e
    return path


def _dist(a, b):
    return math.hypot(a[1] - b[1], a[2] - b[2])


class HandTracker:
    """Encapsula o MediaPipe Hands: landmarks, contagem de dedos, pinça e ângulo da mão."""

    # Pinça relativa ao tamanho da mão.
    # Liga abaixo de PINCH_ON, só desliga acima de PINCH_OFF (evita "tremer" o clique).
    PINCH_ON = 0.28
    PINCH_OFF = 0.35
    # Peso do indicador no ponto do cursor
    CURSOR_INDEX_WEIGHT = 0.7

    def __init__(self, max_hands=2, detection_con=0.7, track_con=0.6,
                 presence_con=0.5, preferred_hand="Right", model_path=None):
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=ensure_model(model_path or DEFAULT_MODEL_PATH)),
            running_mode=vision.RunningMode.VIDEO,   # rastreia entre frames (mais rápido que IMAGE)
            num_hands=max_hands,
            min_hand_detection_confidence=detection_con,
            min_hand_presence_confidence=presence_con,
            min_tracking_confidence=track_con,
        )
        self.landmarker = vision.HandLandmarker.create_from_options(options)
        self.preferred_hand = preferred_hand
        self.result = None
        self.pinching = False
        self._t0 = time.perf_counter()
        self._last_ts = -1

    def close(self):
        self.landmarker.close()

    def _timestamp_ms(self):
        """O modo VIDEO exige timestamps crescentes."""
        ts = int((time.perf_counter() - self._t0) * 1000)
        if ts <= self._last_ts:
            ts = self._last_ts + 1
        self._last_ts = ts
        return ts

    def find_hands(self, img, draw=True):
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        self.result = self.landmarker.detect_for_video(mp_image, self._timestamp_ms())

        if draw and self.result.hand_landmarks: # Com nova api, o "esqueleto" é feito manualmente
            h, w, _ = img.shape
            for hand in self.result.hand_landmarks:
                pts = [(int(lm.x * w), int(lm.y * h)) for lm in hand]
                for a, b in HAND_CONNECTIONS:
                    cv2.line(img, pts[a], pts[b], (255, 255, 255), 2)
                for p in pts:
                    cv2.circle(img, p, 4, (0, 0, 255), -1)
        return img

    def num_hands(self):
        if self.result and self.result.hand_landmarks:
            return len(self.result.hand_landmarks)
        return 0

    def pick_hand_index(self):
        """Escolhe sempre a mesma mão para o cursor (evita o cursor 'pular' entre as duas mãos)."""
        if self.num_hands() == 0:
            return None
        for i, categories in enumerate(self.result.handedness):
            if categories and categories[0].category_name == self.preferred_hand:
                return i
        return 0

    def get_positions(self, img, hand_no=None):
        """Retorna ([[id, x, y], ...], lateralidade). hand_no=None usa a mão preferida."""
        if hand_no is None:
            hand_no = self.pick_hand_index()
        if hand_no is None or hand_no >= self.num_hands():
            return [], "Right"

        hand_type = "Right"
        if self.result.handedness and self.result.handedness[hand_no]:
            hand_type = self.result.handedness[hand_no][0].category_name

        h, w, _ = img.shape
        my_hand = self.result.hand_landmarks[hand_no]
        lm_list = [[i, int(lm.x * w), int(lm.y * h)] for i, lm in enumerate(my_hand)]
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