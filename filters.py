import math
import time


class _LowPass:
    """Filtro passa-baixa exponencial simples."""

    def __init__(self):
        self.y = None

    def __call__(self, x, alpha):
        self.y = x if self.y is None else alpha * x + (1 - alpha) * self.y
        return self.y


class OneEuroFilter:
    """
    Filtro One Euro: suaviza bastante quando a mão está lenta (remove tremor)
    e suaviza pouco quando está rápida (remove o "atraso" da média móvel).

    Calibração:
      - min_cutoff: menor = mais suave parado (mais lag). Típico: 0.8 a 3.0
      - beta: maior = menos lag em movimentos rápidos. Típico: 0.005 a 0.05 (px/s)
      - d_cutoff: suavização da velocidade estimada. Normalmente 1.0
    """

    def __init__(self, min_cutoff=1.5, beta=0.02, d_cutoff=1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.reset()

    def reset(self):
        self._x = _LowPass()
        self._dx = _LowPass()
        self._prev_x = None
        self._prev_t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, t=None):
        t = time.perf_counter() if t is None else t
        if self._prev_t is None:
            self._prev_t, self._prev_x = t, x
            return self._x(x, 1.0)

        dt = max(t - self._prev_t, 1e-3)
        dx = (x - self._prev_x) / dt
        edx = self._dx(dx, self._alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        out = self._x(x, self._alpha(cutoff, dt))

        self._prev_t, self._prev_x = t, x
        return out