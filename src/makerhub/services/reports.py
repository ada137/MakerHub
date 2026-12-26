"""Read reports for one active library. A result owns no open database resources."""

from collections.abc import Callable
from typing import Protocol

from makerhub.domain.catalog import CatalogError
from makerhub.domain.reports import Dashboard, Report, Request


class Records(Protocol):
    def dashboard(self, stop: Callable[[], bool]) -> Dashboard: ...
    def report(self, request: Request, stop: Callable[[], bool]) -> Report: ...


class Reports:
    def __init__(self, data: Records) -> None:
        self._data: Records | None = data

    def close(self) -> None:
        self._data = None

    @property
    def _active(self) -> Records:
        if self._data is None:
            raise CatalogError("The previous library is closed.")
        return self._data

    def dashboard(self, stop: Callable[[], bool] = lambda: False) -> Dashboard:
        return self._active.dashboard(stop)

    def run(self, request: Request, stop: Callable[[], bool] = lambda: False) -> Report:
        request.validate()
        return self._active.report(request, stop)
