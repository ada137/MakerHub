"""Worker-only static shapes. Qt receives rebuilt markup without any resource loader inputs."""

from io import BytesIO
import re
from xml.etree import ElementTree as ET

from PIL import Image, ImageFilter, ImageStat

from makerhub.domain.previews import EDGE, byte_limit

_NAMESPACE = "{http://www.w3.org/2000/svg}"
# Some design exports carry this fixed declaration. Discard it before XML parsing.
_LEGACY = ('<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.0//EN" '
           '"http://www.w3.org/TR/2001/REC-SVG-20010904/DTD/svg10.dtd">')
_ELEMENTS = {"svg", "g", "path", "line", "circle", "ellipse", "rect", "polyline", "polygon",
             "defs", "style", "title", "desc", "metadata"}
_FIELDS = set(("viewBox width height x y x1 y1 x2 y2 cx cy r rx ry d points transform class "
               "preserveAspectRatio color fill fill-opacity fill-rule stroke stroke-width stroke-linecap "
               "stroke-linejoin stroke-opacity stroke-dasharray stroke-dashoffset stroke-miterlimit "
               "opacity display visibility style vector-effect").split())
_SAFE = re.compile(r"[\w\s.,:;#%+(){}\-]*", re.ASCII)
_RESOURCE = re.compile(r"url\s*\(|expression\s*\(|javascript\s*:|data\s*:|@|\\|/", re.I)


def _literal(value: str) -> str:
    if _RESOURCE.search(value) or not _SAFE.fullmatch(value):
        raise ValueError("Unsupported SVG value")
    return value


def _shape(node: ET.Element, depth: int) -> ET.Element:
    name = node.tag.removeprefix(_NAMESPACE)
    if name not in _ELEMENTS or depth > 48 or (name == "svg" and depth):
        raise ValueError("Unsupported element")
    output = ET.Element(name)
    for k, v in node.attrib.items():
        if name == "style" and k == "type" and v == "text/css":
            continue
        local = k.rsplit("}", 1)[-1].lower()
        if local.startswith("on") or local in ("base", "href", "src") or _RESOURCE.search(v):
            raise ValueError("Resource or event")
        if k in _FIELDS:
            output.set(k, _literal(v))
    if name == "style":
        if len(node) or len(node.text or "") > 65_536:
            raise ValueError("Unsupported style")
        output.text = _literal(node.text or "")
    for child in node:
        output.append(_shape(child, depth + 1))
    return output


def static_svg(raw: bytes) -> bytes:
    if not 0 < len(raw) <= byte_limit("SVG"):
        raise ValueError("Input size")
    xml = raw.decode("utf-8-sig").replace(_LEGACY, "", 1)
    xml = re.sub(r"^\s*<\?xml\s+[^?]*\?>", "", xml, count=1)
    if "\0" in xml or "<!" in xml.replace("<!--", "").replace("<![CDATA[", "") or "<?" in xml:
        raise ValueError("Unsafe XML")
    root = ET.fromstring(xml)
    if root.tag not in ("svg", _NAMESPACE + "svg") or sum(1 for _ in root.iter()) > 25_000:
        raise ValueError("Invalid SVG or too many elements")
    shape = _shape(root, 0)
    shape.set("xmlns", "http://www.w3.org/2000/svg")
    return ET.tostring(shape, encoding="utf-8")


def render_svg(raw: bytes) -> bytes:
    safe = static_svg(raw)
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer, QtSvg

    app = QGuiApplication.instance() or QGuiApplication(["MakerHub", "-platform", "offscreen"])
    renderer = QSvgRenderer()
    renderer.setOptions(QtSvg.Option.DisableAnimations)
    if not renderer.load(QByteArray(safe)) or renderer.animated():
        raise ValueError("Invalid SVG")
    renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    img = QImage(EDGE, EDGE, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    with QPainter(img) as painter:
        renderer.render(painter)
    picture = Image.frombytes("RGBA", (EDGE, EDGE), bytes(img.bits()))
    if picture.getbbox() is None:
        raise ValueError("No visible shapes")
    # Hairline paths can cover less than a tenth of a pixel after fitting a full sheet.
    # Increase visibility only in this disposable preview, keeping the design bytes intact.
    alpha = picture.getchannel("A")
    luminance = ImageStat.Stat(picture.convert("L"), alpha).mean[0]
    if ImageStat.Stat(alpha, alpha).mean[0] < 64:
        picture.putalpha(alpha.point(lambda v: min(v * 10, 255)))
        picture = picture.filter(ImageFilter.MaxFilter(3))
    paper = "#f8fafc" if luminance < 150 else "#20252d"
    picture = Image.alpha_composite(Image.new("RGBA", picture.size, paper), picture)
    buf = BytesIO()
    picture.save(buf, "PNG")
    return buf.getvalue()
