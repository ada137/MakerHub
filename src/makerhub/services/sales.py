"""Sales and linked refunds within the active library session."""

from typing import Protocol

from makerhub.domain.catalog import CatalogError
from makerhub.domain.sales import Receipt, Return, Review, Sale


class Records(Protocol):
    def history(self, product: str | None) -> tuple[Receipt, ...]: ...
    def receipt(self, sid: str) -> Receipt: ...
    def preview(self, request: Sale | Return) -> Review: ...
    def post(self, request: Sale | Return, expected: Review | None) -> Receipt: ...


class Sales:
    def __init__(self, data: Records) -> None:
        self._data: Records | None = data

    def close(self) -> None:
        self._data = None

    @property
    def _active(self) -> Records:
        if self._data is None:
            raise CatalogError("The previous library is closed.")
        return self._data

    def history(self, product: str | None = None) -> tuple[Receipt, ...]:
        return self._active.history(product)

    def receipt(self, sid: str) -> Receipt:
        return self._active.receipt(sid)

    def preview(self, request: Sale | Return) -> Review:
        return self._active.preview(request)

    def post(self, request: Sale | Return, *, expected: Review | None = None) -> Receipt:
        return self._active.post(request, expected)
