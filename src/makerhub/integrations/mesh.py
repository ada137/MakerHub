"""Worker-only geometry decoding. Use bytes, no resolver, no materials or repair."""

from io import BytesIO
from typing import Any

import numpy as np
from numpy.typing import NDArray
from trimesh.exchange import obj, stl

from makerhub.domain.previews import MAX_FACES


class TooComplex(ValueError):
    pass


def _arrays(groups: list[dict[str, Any]]) -> NDArray[np.float64]:
    chunks = []
    count = 0
    for group in groups:
        vertices = np.asarray(group["vertices"], dtype=np.float64)
        faces = np.asarray(group["faces"])
        if (vertices.ndim != 2 or vertices.shape[1] != 3 or faces.ndim != 2 or faces.shape[1] != 3
                or not faces.size or faces.dtype.kind not in "iu" or faces.min() < 0
                or faces.max() >= len(vertices) or not np.isfinite(vertices).all()):
            raise ValueError("Invalid geometry")
        count += len(faces)
        if count > MAX_FACES:
            raise TooComplex
        chunks.append(vertices[faces])
    return np.concatenate(chunks)


def decode(raw: bytes, kind: str) -> tuple[NDArray[np.float32], NDArray[np.float32]]:
    if kind == "STL":
        count = int.from_bytes(raw[80:84], "little")
        if len(raw) == 84 + 50 * count:
            if count > MAX_FACES:
                raise TooComplex
        elif not raw.lstrip().lower().startswith(b"solid") or b"endsolid" not in raw.lower():
            raise ValueError("Malformed STL")
        points = _arrays([stl.load_stl(BytesIO(raw))])
    elif kind == "OBJ":
        if b"\0" in raw:
            raise ValueError("Invalid OBJ")
        scene = obj.load_obj(BytesIO(raw), resolver=None, skip_materials=True)
        points = _arrays(list(scene["geometry"].values()))
    else:
        raise ValueError("Unsupported mesh")

    with np.errstate(over="raise", invalid="raise", divide="raise"):
        points -= (points.max(axis=(0, 1)) + points.min(axis=(0, 1))) * 0.5
        radius = np.linalg.norm(points, axis=2).max()
        if not np.isfinite(radius) or radius <= 0:
            raise ValueError("Empty mesh")
        points /= radius
        normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        good = lengths > 1e-14
        if not good.any():
            raise ValueError("No triangles")
        return points[good].astype("f"), (normals[good] / lengths[good, None]).astype("f")


def interleaved(points: NDArray[np.float32], normals: NDArray[np.float32]) -> bytes:
    result = np.empty((*points.shape[:2], 6), dtype="<f4")
    result[:, :, :3] = points
    result[:, :, 3:] = normals[:, None]
    return result.tobytes()
