"""Stock and cost commands are valid for one open library session."""

from typing import Protocol

from makerhub.domain.catalog import CatalogError, clean_name
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement, Stock, whole


class StockData(Protocol):
    def stock(self, pid: str) -> Stock: ...
    def configure(self, pid: str, lid: str, threshold: int | None, *, by_name: bool = False) -> None: ...
    def location(self, name: str) -> str: ...
    def archive_location(self, lid: str) -> None: ...
    def post(self, move: Movement) -> str: ...


class PriceData(Protocol):
    def currency(self) -> tuple[Currency, bool]: ...
    def set_currency(self, unit: Currency) -> None: ...
    def costs(self, pid: str) -> Costs: ...
    def save_costs(self, pid: str, costs: Costs) -> None: ...


class Workshop:
    def __init__(self, ledger: StockData, prices: PriceData) -> None:
        self._ledger, self._prices = ledger, prices
        self._closed = False

    def close(self) -> None:
        self._closed = True

    def _active(self) -> None:
        if self._closed:
            raise CatalogError("The previous library is closed.")

    def stock(self, pid: str) -> Stock:
        self._active()
        return self._ledger.stock(pid)

    def configure(self, pid: str, location: str, threshold: int | None, *, by_name: bool = False) -> None:
        self._active()
        if threshold is not None:
            whole(threshold, "Reorder threshold")
        if by_name:
            location = clean_name(location, "Location")
        self._ledger.configure(pid, location, threshold, by_name=by_name)

    def location(self, name: str) -> str:
        self._active()
        return self._ledger.location(clean_name(name, "Location"))

    def archive_location(self, lid: str) -> None:
        self._active()
        self._ledger.archive_location(lid)

    def post(self, move: Movement) -> str:
        self._active()
        move.validate()
        return self._ledger.post(move)

    def currency(self) -> tuple[Currency, bool]:
        self._active()
        return self._prices.currency()

    def set_currency(self, unit: Currency) -> None:
        self._active()
        self._prices.set_currency(unit)

    def costs(self, pid: str) -> Costs:
        self._active()
        return self._prices.costs(pid)

    def save_costs(self, pid: str, costs: Costs) -> None:
        self._active()
        self._prices.save_costs(pid, costs)
