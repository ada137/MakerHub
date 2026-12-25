"""Database boundary for one product's files, optional images and metadata."""

from collections.abc import Iterator
from pathlib import Path
import shutil

from makerhub.domain.assets import Batch
from makerhub.domain.catalog import CatalogError, Photo, Product, key
from makerhub.domain.imports import Plan, Proposal, annotate
from makerhub.storage.assets import AssetRecords
from makerhub.storage.catalog import Products, _one
from makerhub.storage.database import transaction
from makerhub.storage.photos import PhotoRecords


def _chunks[T](values: set[T]) -> Iterator[tuple[str, tuple[T, ...]]]:
    items = list(values)
    for start in range(0, len(items), 400):
        args = tuple(items[start:start+400])
        yield ",".join("?" for _ in args), args


class ImportRecords:
    def __init__(self, products: Products, files: AssetRecords, images: PhotoRecords) -> None:
        self.products, self.files, self.images = products, files, images
        self.db: Path = products.db

    def available(self) -> int:
        return shutil.disk_usage(self.db.parent).free

    def inspect(self, plan: Plan) -> Plan:
        names: dict[str, str] = {}
        hashes: dict[bytes, str] = {}
        with transaction(self.db) as db:
            for marks, args in _chunks({key(g.metadata.name) for g in plan.active if not g.target}):
                for name, number in db.exec_driver_sql(
                    f"SELECT name_key,min(number) FROM product WHERE name_key IN ({marks}) GROUP BY name_key", args
                ):
                    names[name] = f"MH-{number:06d}"
            for marks, args in _chunks({i.source.digest for g in plan.groups for i in g.items}):
                # Include older revisions, archived records and links, as in direct file review.
                for digest, number in db.exec_driver_sql(f"""
                    SELECT matches.digest,min(p.number) FROM (
                        SELECT sha256 AS digest, product_id FROM product_image WHERE sha256 IN ({marks})
                        UNION ALL SELECT observed_sha256, product_id FROM asset WHERE observed_sha256 IN ({marks})
                        UNION ALL SELECT r.sha256, a.product_id FROM asset_revision r
                        JOIN asset a ON a.id=r.asset_id WHERE r.sha256 IN ({marks})
                    ) matches JOIN product p ON p.id=matches.product_id GROUP BY matches.digest
                """, args * 3):
                    hashes[digest] = f"MH-{number:06d}"
            for group in plan.active:
                if group.target:
                    current = _one(db, group.target.id)
                    if current.archived_at is not None:
                        raise CatalogError("The target is archived. Choose an active product.")
        return annotate(plan, names, hashes)

    def completed(self, token: str) -> Product | None:
        with transaction(self.db) as db:
            row = db.exec_driver_sql("SELECT product_id FROM asset WHERE commit_id=? LIMIT 1", (token,)).first()
            return _one(db, row[0]) if row else None

    def commit(self, group: Proposal, batch: Batch, image_op: str, photos: tuple[Photo, ...]) -> Product:
        with transaction(self.db, write=True) as db:
            if not group.target:
                self.products.save_in(db, group.metadata.validated(), None, new_id=batch.product)
            self.files.commit_in(db, batch, tuple(i.source for i in group.active), tuple(i.role for i in group.active))
            if photos:
                self.images.commit_in(db, image_op, batch.product, photos)
            return _one(db, batch.product)
