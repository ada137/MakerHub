"""Static vector limit checks and real file export without executing any attachment."""

import hashlib
from pathlib import Path
from xml.etree import ElementTree

import pytest

from makerhub.domain.catalog import CatalogError
from makerhub.domain.previews import byte_limit
from makerhub.integrations.svg import static_svg
from makerhub.services.catalog import Catalog

SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
       b'<style type="text/css">.red{fill:#ff0000}</style>'
       b'<circle class="red" cx="16" cy="16" r="13"/></svg>')


@pytest.mark.parametrize("unsafe", [
    b"<svg>", b"<svg onload='x()'/>", b"<svg><script>alert()</script></svg>",
    b'<svg><image href="file:///C:/test.png"/></svg>', b'<svg><animate/></svg>',
    b'<svg><rect fill="url(https://example.invalid/a)"/></svg>',
    b'<svg><style>p{fill:u&#114;l(example)}</style></svg>',
    b'<svg><style>@import "x.css";</style></svg>', b'<svg><foreignObject/></svg>',
    b'<!DOCTYPE svg [<!ENTITY x "x">]><svg>&x;</svg>', b'<?xml-stylesheet href="x"?><svg/>',
    b'<svg><g xml:base="file:///"/></svg>', b'<svg><use href="#part"/></svg>',
    b"<svg>" + b"<g>"*50 + b"</g>"*50 + b"</svg>",
    b"<svg>" + b"<g/>"*25_001 + b"</svg>",
])
def test_static_only(unsafe: bytes) -> None:
    with pytest.raises((ValueError, ElementTree.ParseError)):
        static_svg(unsafe)


def test_svg_preview_and_rejection(tmp_path: Path, catalog: Catalog) -> None:
    with pytest.raises(ValueError):
        static_svg(b" " * (byte_limit("SVG")+1))
    good = tmp_path / "vector.svg"
    bad = tmp_path / "active.svg"
    good.write_bytes(SVG)
    bad.write_bytes(b"<svg><script/></svg>")
    plan = catalog.imports.scan([bad, good], "files")
    image = catalog.imports.thumbnail(plan.groups[1].items[0], lambda *_: True)
    assert image.startswith(b"\x89PNG") and catalog.browse().count == 0
    a, b = catalog.imports.run(plan).results
    assert catalog.cover(b.product) == image and catalog.cover(a.product) is None
    asset, = catalog.files.list(a.product.id)
    with pytest.raises(CatalogError, match="SVG"):
        catalog.files.preview(a.product.id, asset.id)
    assert asset.digest == hashlib.sha256(bad.read_bytes()).digest()


def test_kerf_paths_hashes_and_export(tmp_path: Path, catalog: Catalog) -> None:
    folder = tmp_path / "01_Vajíčka"
    original = {}
    for kerf in ("kerf_0", "kerf_0.15mm"):
        (folder / kerf).mkdir(parents=True)
        for n in range(28):
            path = folder / kerf / f"part_{n}.dxf"
            path.write_bytes(f"{kerf} {n}".encode())
            original[path.relative_to(tmp_path)] = hashlib.sha256(path.read_bytes()).digest()
    plan = catalog.imports.scan([folder], "folder")
    assert len(plan.groups) == 1 and not plan.unresolved
    assert {Path(i.relative) for i in plan.groups[0].items} == original.keys()
    result, = catalog.imports.run(plan).results
    assets = catalog.files.list(result.product.id)
    assert {Path(a.group) / a.name: a.digest for a in assets} == original
    destination = tmp_path / "Output"
    destination.mkdir()
    exports = catalog.files.exports
    mapping = exports.plan(result.product, destination, [a.id for a in assets])
    assert [r.state for r in exports.copy(mapping)] == ["Copied"]*56
    output = destination / mapping.destination.subfolder
    assert {p.relative_to(output): hashlib.sha256(p.read_bytes()).digest() for p in output.rglob("*.dxf")} == original
