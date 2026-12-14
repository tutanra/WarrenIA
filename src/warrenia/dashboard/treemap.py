"""Mapa de rectángulos: el área sigue el peso de cada valor."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TileRect:
    x: float
    y: float
    width: float
    height: float


def treemap(weights: list[float], width: float, height: float) -> list[TileRect]:
    """Un rectángulo por peso, en el mismo orden. Los pesos no positivos quedan vacíos."""
    result = [TileRect(0.0, 0.0, 0.0, 0.0) for _ in weights]
    if width <= 0 or height <= 0:
        return result
    usable = [(index, weight) for index, weight in enumerate(weights) if weight > 0]
    if not usable:
        return result
    usable.sort(key=lambda item: -item[1])
    total = sum(weight for _, weight in usable)
    scale = width * height / total
    sizes = [weight * scale for _, weight in usable]
    placed = _squarify(sizes, [], 0.0, 0.0, width, height)
    for (index, _), rect in zip(usable, placed):
        result[index] = rect
    return result


def _squarify(
    sizes: list[float],
    row: list[float],
    x: float,
    y: float,
    dx: float,
    dy: float,
) -> list[TileRect]:
    if dx <= 0 or dy <= 0:
        return []
    if not sizes:
        if not row:
            return []
        rects, _x, _y, _dx, _dy = _layout(row, x, y, dx, dy)
        return rects
    short = min(dx, dy)
    if not row or _worst(row, short) >= _worst([*row, sizes[0]], short):
        return _squarify(sizes[1:], [*row, sizes[0]], x, y, dx, dy)
    rects, nx, ny, ndx, ndy = _layout(row, x, y, dx, dy)
    return rects + _squarify(sizes, [], nx, ny, ndx, ndy)


def _worst(row: list[float], side: float) -> float:
    if not row or side <= 0:
        return float("inf")
    total = sum(row)
    if total <= 0:
        return float("inf")
    longest = max(row)
    shortest = min(row)
    if shortest <= 0:
        return float("inf")
    side_sq = side * side
    total_sq = total * total
    return max(side_sq * longest / total_sq, total_sq / (side_sq * shortest))


def _layout(
    sizes: list[float],
    x: float,
    y: float,
    dx: float,
    dy: float,
) -> tuple[list[TileRect], float, float, float, float]:
    if dx >= dy:
        return _layout_row(sizes, x, y, dx, dy)
    return _layout_column(sizes, x, y, dx, dy)


def _layout_row(
    sizes: list[float],
    x: float,
    y: float,
    dx: float,
    dy: float,
) -> tuple[list[TileRect], float, float, float, float]:
    covered = sum(sizes)
    width = covered / dy if dy else 0.0
    rects: list[TileRect] = []
    cursor = y
    for size in sizes:
        height = size / width if width else 0.0
        rects.append(TileRect(x, cursor, width, height))
        cursor += height
    return rects, x + width, y, max(dx - width, 0.0), dy


def _layout_column(
    sizes: list[float],
    x: float,
    y: float,
    dx: float,
    dy: float,
) -> tuple[list[TileRect], float, float, float, float]:
    covered = sum(sizes)
    height = covered / dx if dx else 0.0
    rects: list[TileRect] = []
    cursor = x
    for size in sizes:
        width = size / height if height else 0.0
        rects.append(TileRect(cursor, y, width, height))
        cursor += width
    return rects, x, y + height, dx, max(dy - height, 0.0)
