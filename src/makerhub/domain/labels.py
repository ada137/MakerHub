"""Versioned, library-local product identification and printable label values."""

import re
from dataclasses import dataclass
from uuid import UUID

from makerhub.domain.assets import identity
from makerhub.domain.catalog import CatalogError, Product, clean_name
from makerhub.domain.costing import Costs

PREFIX = "makerhub:v1:product:"


def identifier(text: str) -> str | int:
    text = text.strip()
    if re.fullmatch(r"MH-[0-9]{6,19}", text, re.IGNORECASE):
        number = int(text[3:])
        if 0 < number < 2**63 and text.upper() == f"MH-{number:06d}":
            return number
    if text.startswith(PREFIX):
        value = text[len(PREFIX):]
        if re.fullmatch("[0-9a-f]{32}", value):
            return value
    elif re.fullmatch(r"(?i)([a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})", text):
        return UUID(text).hex
    raise CatalogError("Scan a MakerHub product code or enter its full UUID or MH number.")


@dataclass(frozen=True)
class Preset:
    name: str
    width_um: int
    height_um: int
    show_price: bool

    def validate(self) -> None:
        if clean_name(self.name, "Preset name") != self.name:
            raise CatalogError("Remove extra spaces around the preset name.")
        if (type(self.width_um) is not int or type(self.height_um) is not int
                or not 25_000 <= self.width_um <= 150_000 or not 20_000 <= self.height_um <= 150_000
                or type(self.show_price) is not bool):
            raise CatalogError("Check the label dimensions and price setting.")


@dataclass(frozen=True)
class Label:
    product: str
    name: str
    display_id: str
    price: str
    width: float
    height: float

    @property
    def code(self) -> str:
        return PREFIX + identity(self.product)

    @classmethod
    def for_product(cls, product: Product, costs: Costs, width: float, height: float, show_price: bool) -> Label:
        if not (25 <= width <= 150 and 20 <= height <= 150):
            raise CatalogError("Set the width to 25–150 mm and the height to 20–150 mm.")
        if show_price and costs.sale is None:
            raise CatalogError("Set a sale price under Costs first.")
        price = costs.currency.display(costs.sale) if show_price else ""
        return cls(product.id, product.metadata.name, product.display_id, price, width, height)
