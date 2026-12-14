"""Color de la variación: verde si gana, rojo si pierde."""

from __future__ import annotations


def heat_rgb(change_pct: float) -> tuple[int, int, int]:
    """Escala hasta ±3 %. Fuera de ese tramo el color se queda en el extremo."""
    flat = (58, 65, 75)
    gain = (36, 150, 96)
    loss = (176, 78, 68)
    amount = max(-1.0, min(1.0, change_pct / 3.0))
    target = gain if amount >= 0 else loss
    blend = abs(amount)
    return tuple(int(flat[index] + (target[index] - flat[index]) * blend) for index in range(3))
