"""Use cases for a catalog belonging to one active library session."""

from dataclasses import replace
from typing import Protocol

from makerhub.domain.catalog import CatalogError, Choices, Cursor, Metadata, Page, Product, Query, View
from makerhub.domain.assets import Update
from makerhub.services.attachments import Attachments
from makerhub.services.gallery import Gallery
from makerhub.services.imports import Imports
from makerhub.domain.labels import Preset, identifier
from makerhub.services.production import Production
from makerhub.services.reports import Reports
from makerhub.services.sales import Sales
from makerhub.services.workshop import Workshop


class ProductData(Protocol):
    def choices(self) -> Choices: ...
    def get(self, pid: str) -> Product: ...
    def lookup(self, code: str | int) -> Product: ...
    def label_presets(self) -> tuple[Preset, ...]: ...
    def save_label_preset(self, preset: Preset) -> None: ...
    def save(self, data: Metadata, pid: str | None) -> Product: ...
    def archive(self, pid: str, archived: bool) -> Product: ...
    def page(self, query: Query, view: View, after: Cursor | None) -> Page: ...
    def view(self) -> View: ...
    def remember(self, view: View) -> None: ...


class Catalog:
    def __init__(self, data: ProductData, gallery: Gallery, files: Attachments, workshop: Workshop,
                 imports: Imports, production: Production, sales: Sales, reports: Reports) -> None:
        self.reports = reports
        self.sales = sales
        self.production = production
        self.imports = imports
        self._data = data
        self._gallery = gallery
        self.files = files
        self.workshop = workshop
        self._closed = False

    def close(self) -> None:
        self._closed = True
        self.imports.closed = True
        self.production.close()
        self.reports.close()
        self.sales.close()
        self._gallery.close()
        self.files.close()
        self.workshop.close()

    @property
    def gallery(self) -> Gallery:
        if self._closed:
            raise CatalogError("The previous library is closed.")
        return self._gallery

    @property
    def data(self) -> ProductData:
        if self._closed:
            raise CatalogError("The previous library is closed.")
        return self._data

    def create(self, metadata: Metadata) -> Product:
        return self.data.save(metadata.validated(), None)

    def update(self, pid: str, metadata: Metadata) -> Product:
        return self.data.save(metadata.validated(), pid)

    def duplicate(self, pid: str) -> Product:
        return self.create(self.data.get(pid).metadata.duplicate())

    def favorite(self, pid: str, enabled: bool) -> Product:
        return self.update(pid, replace(self.data.get(pid).metadata, favorite=enabled))

    def archive(self, pid: str, archived: bool) -> Product:
        return self.data.archive(pid, archived)

    def browse(self, query: Query = Query(), view: View = View(), after: Cursor | None = None) -> Page:
        return self.data.page(query, view, after)

    def cover(self, product: Product, update: Update | None = None) -> bytes | None:
        if product.cover:
            return self.gallery.preview(product.cover)
        if product.has_files:
            return self.files.previews.automatic(self.files.list(product.id), update)
        return None

    def preferences(self) -> View:
        return self.data.view()

    def remember(self, view: View) -> None:
        self.data.remember(view)

    def choices(self) -> Choices:
        return self.data.choices()

    def get(self, pid: str) -> Product:
        return self.data.get(pid)

    def lookup(self, text: str) -> Product:
        return self.data.lookup(identifier(text))

    def label_presets(self) -> tuple[Preset, ...]:
        return self.data.label_presets()

    def save_label_preset(self, preset: Preset) -> None:
        preset.validate()
        self.data.save_label_preset(preset)
