"""Resolution-independent line icons for the foundation shell."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


class Icon(QWidget):
    def __init__(self, symbol: str, size: int = 20, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.symbol = symbol
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(self.width() / 24, self.height() / 24)
            accent = self.palette().color(QPalette.ColorRole.Accent)
            color = accent if self.symbol in ("new", "open", "arrow") else self.palette().windowText().color()
            pen = QPen(color, 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                       Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            self._draw(painter, accent)

    def _draw(self, p: QPainter, accent: QColor) -> None:
        def line(*points: tuple[float, float]) -> None:
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

        match self.symbol:
            case "logo":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
                p.setPen(QPen(self.palette().highlightedText().color(), 1.55,
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                line((4.8, 8.6), (12, 4.7), (19.2, 8.6), (12, 12.5), (4.8, 8.6))
                for y in (12, 15.4):
                    line((4.8, y), (12, y + 3.9), (19.2, y))
            case "materials":
                for y in (8, 12, 16):
                    line((3, y), (12, y+5), (21, y))
                line((3, 8), (12, 3), (21, 8))
            case "machines":
                p.drawRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
                line((4, 9), (20, 9))
                line((9, 9), (9, 12), (12, 15), (15, 12), (15, 9))
                line((7, 17), (17, 17))
            case "production":
                line((3, 20), (3, 9), (9, 13), (9, 9), (15, 13), (17, 4), (20, 4), (21, 20), (3, 20))
                line((7, 16), (8, 16))
                line((12, 16), (13, 16))
            case "dashboard":
                for x, y, h in ((3, 3, 8), (3, 15, 6), (14, 3, 6), (14, 13, 8)):
                    p.drawRoundedRect(QRectF(x, y, 7, h), 1.4, 1.4)
            case "reports":
                line((3, 3), (3, 21), (21, 21))
                for x, y in ((8, 12), (13, 6), (18, 9)):
                    line((x, y), (x, 17))
            case "sales":
                line((5, 3), (19, 3), (19, 21), (15, 18), (12, 21), (9, 18), (5, 21), (5, 3))
                line((9, 8), (15, 8))
                line((9, 12), (13, 12))
            case "inventory":
                line((3, 7), (12, 3), (21, 7), (12, 11), (3, 7), (3, 17), (12, 21), (21, 17), (21, 7))
                line((12, 11), (12, 21))
                line((8, 5), (17, 9), (17, 13))
            case "library":
                p.drawRoundedRect(QRectF(3, 4, 5, 16), 1, 1)
                line((11, 4), (11, 20))
                line((14, 5), (18, 4), (21.5, 19), (17.5, 20), (14, 5))
            case "settings":
                for y, x in [(6, 9), (12, 16), (18, 8)]:
                    line((3, y), (x - 2, y))
                    p.drawEllipse(QPointF(x, y), 2, 2)
                    line((x + 2, y), (21, y))
            case "open" | "new":
                line((2.5, 18), (2.5, 5), (9, 5), (11.5, 7.5), (20, 7.5), (20, 9))
                if self.symbol == "open":
                    line((2.5, 19), (5.5, 11), (22, 11), (19, 19), (2.5, 19))
                else:
                    line((2.5, 18), (2.5, 19), (12, 19))
                    line((18, 12), (18, 20))
                    line((14, 16), (22, 16))
            case "arrow":
                line((4, 12), (20, 12))
                line((14, 6), (20, 12), (14, 18))
            case "pc":
                p.drawRoundedRect(QRectF(2, 4, 20, 13), 2, 2)
                line((12, 17), (12, 21))
                line((8, 21), (16, 21))
            case "info":
                p.drawEllipse(QPointF(12, 12), 9, 9)
                line((12, 11), (12, 16))
                p.drawPoint(QPointF(12, 7.6))
