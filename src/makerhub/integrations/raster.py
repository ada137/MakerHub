"""Orthographic thumbnails with a depth buffer, independent of Qt and the GPU."""

from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from makerhub.domain.previews import EDGE, PITCH, YAW
from makerhub.integrations.mesh import TooComplex

_SIZE = EDGE * 3 // 2


def _rotation() -> NDArray[np.float32]:
    pitch, yaw = np.radians([PITCH, YAW])
    a, b = np.cos(pitch), np.sin(pitch)
    c, d = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -d, 0], [a*d, a*c, -b], [b*d, b*c, a]], dtype="f")


def _visible(triangles: NDArray[np.float32]) -> NDArray[np.int32]:
    """Rasterize in bounded groups. Resolve overlapping pixels by depth, then face ID."""
    low = np.ceil(triangles[:, :, :2].min(axis=1)).astype(np.int32)
    high = np.floor(triangles[:, :, :2].max(axis=1)).astype(np.int32)
    sizes = np.maximum(0, high - low + 1)
    ends = np.cumsum(sizes[:, 0] * sizes[:, 1], dtype=np.int64)
    if ends[-1] > 45_000_000:
        raise TooComplex
    depth = np.full(_SIZE**2, -np.inf, dtype="f")
    output = np.full(_SIZE**2, -1, dtype=np.int32)
    for start in range(0, int(ends[-1]), 200_000):
        offsets = np.arange(start, min(start + 200_000, ends[-1]))
        face = np.searchsorted(ends, offsets, side="right")
        offset = offsets - ends[face] + sizes[face, 0] * sizes[face, 1]
        x = low[face, 0] + offset % sizes[face, 0]
        y = low[face, 1] + offset // sizes[face, 0]
        origin = triangles[face, 0]
        ax, ay, az = (triangles[face, 1] - origin).T
        bx, by, bz = (triangles[face, 2] - origin).T
        px, py = x - origin[:, 0], y - origin[:, 1]
        denom = ax * by - ay * bx
        with np.errstate(divide="ignore", invalid="ignore"):
            u = (px * by - py * bx) / denom
            v = (ax * py - ay * px) / denom
            inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        pixel = (y * _SIZE + x)[inside]
        z = (origin[inside, 2] + u[inside] * az[inside] + v[inside] * bz[inside]).astype("f")
        np.maximum.at(depth, pixel, z)
        visible = depth[pixel] == z
        output[pixel[visible]] = face[inside][visible]
    return output.reshape((_SIZE, _SIZE))


def render(points: NDArray[np.float32], normals: NDArray[np.float32]) -> bytes:
    rotation = _rotation()
    triangles = points @ rotation.T
    xy = triangles[:, :, :2]
    low, high = xy.min(axis=(0, 1)), xy.max(axis=(0, 1))
    xy -= (low + high) / 2
    xy *= (_SIZE * 0.86 / (high - low).max()) * np.array([1, -1])
    xy += _SIZE / 2
    indices = _visible(triangles)
    mask = indices >= 0
    if not mask.any():
        raise ValueError("No visible surface")
    faces = normals @ rotation.T
    faces[faces[:, 2] < 0] *= -1
    light = np.clip(faces @ [-0.45, 0.65, 0.61], 0, 1)
    colors = [25, 82, 110] + light[:, None] * [82, 133, 129]
    pixels = np.zeros((_SIZE, _SIZE, 4), dtype=np.uint8)
    pixels[mask, :3] = colors[indices[mask]]
    pixels[mask, 3] = 255
    output = BytesIO()
    image = Image.fromarray(pixels).resize((EDGE, EDGE), Image.Resampling.LANCZOS)
    image.save(output, "PNG")
    return output.getvalue()
