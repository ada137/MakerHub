"""Cross-check the receipt, original stock posting and every linked refund."""

from sqlalchemy import Connection

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, clean_name, key
from makerhub.storage.sales import records


def validate_sales(db: Connection, meter: Meter) -> None:
    def reject(query: str) -> None:
        meter.tick()
        if db.exec_driver_sql(query + " LIMIT 1").first():
            raise CatalogError("Sales history is inconsistent. Keep the original and choose a verified copy.")

    reject("""SELECT 1 FROM posting p LEFT JOIN sale s ON s.id=p.id
              LEFT JOIN sale_return r ON r.id=p.id LEFT JOIN posting parent ON parent.id=p.reverses
              WHERE (p.kind='sale')<>(s.id IS NOT NULL) OR (p.kind='sale_return')<>(r.id IS NOT NULL)
                 OR parent.kind IN ('sale','sale_return')""")
    reject("""SELECT 1 FROM sale s CROSS JOIN library_currency c LEFT JOIN sale_line l ON l.sale_id=s.id
              GROUP BY s.id HAVING c.locked_at IS NULL OR c.code<>s.currency
                 OR count(l.id)=0 OR max(l.line_no)<>count(l.id)""")
    reject("""SELECT 1 FROM sale_return r JOIN posting p ON p.id=r.id JOIN posting original ON original.id=r.sale_id
              LEFT JOIN sale_return_line c ON c.return_id=r.id LEFT JOIN stock_movement m ON m.id=c.movement_id
              GROUP BY r.id HAVING p.posted_at<=original.posted_at OR count(m.id)=0 OR max(m.line_no)<>count(m.id)""")
    reject("""SELECT 1 FROM stock_movement m JOIN posting p ON p.id=m.posting_id
              LEFT JOIN sale_line l ON l.movement_id=m.id LEFT JOIN sale_return_line c ON c.movement_id=m.id
              WHERE (p.kind='sale')<>(l.id IS NOT NULL)
                 OR (p.kind='sale_return')<>(c.return_id IS NOT NULL)""")
    reject("""SELECT 1 FROM sale_line l JOIN stock_movement m ON m.id=l.movement_id
              WHERE m.posting_id<>l.sale_id OR m.reason<>'sale' OR m.line_no<>l.line_no OR m.delta<>-l.quantity
                 OR m.product_id<>l.product_id OR m.location_id<>l.location_id""")
    reject("""SELECT 1 FROM sale_return_line c JOIN sale_return r ON c.return_id=r.id
              JOIN sale_line l ON c.sale_line_id=l.id JOIN stock_movement m ON m.id=c.movement_id
              WHERE l.sale_id<>r.sale_id OR m.posting_id<>c.return_id OR m.reason<>'return'
                 OR m.delta<>c.quantity OR m.product_id<>l.product_id OR m.location_id<>l.location_id""")
    for name, normalized in db.exec_driver_sql("SELECT name,name_key FROM label_preset"):
        if name != clean_name(name) or key(name) != normalized:
            raise CatalogError("Invalid label preset in the backup.")
    # Replay cumulative quantities and refunds at historical rates, never today's price.
    for receipt in records(db):
        meter.tick()
        receipt.validate_totals()
