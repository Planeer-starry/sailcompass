"""Account-scoped stock, tax and latest sales forecast, stored as one versioned record."""
from copy import deepcopy
from threading import Lock

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .models import WarehouseItem


class WarehouseDuplicate(Exception):
    pass


class MemoryWarehouse:
    def __init__(self):
        self._items = {}
        self._lock = Lock()

    def list(self, owner):
        with self._lock:
            return deepcopy([row for (key, _), row in self._items.items() if key == owner])

    def get(self, owner, item_id):
        with self._lock:
            return deepcopy(self._items.get((owner, item_id)))

    def _check_unique(self, owner, row):
        if any(
            key == owner and item_id != row["id"] and item["scope_key"] == row["scope_key"]
            for (key, item_id), item in self._items.items()
        ):
            raise WarehouseDuplicate

    def create(self, owner, row):
        with self._lock:
            self._check_unique(owner, row)
            self._items[(owner, row["id"])] = deepcopy(row)

    def replace(self, owner, row, expected_revision):
        with self._lock:
            key = (owner, row["id"])
            current = self._items.get(key)
            if current is None or current["revision"] != expected_revision:
                return False
            self._check_unique(owner, row)
            self._items[key] = deepcopy(row)
            return True


class SqlWarehouse:
    def __init__(self, engine):
        self._engine = engine

    def list(self, owner):
        with Session(self._engine) as session:
            query = select(WarehouseItem).where(WarehouseItem.owner_id == owner).order_by(WarehouseItem.id)
            return [row.model_dump(exclude={"owner_id"}) for row in session.exec(query)]

    def get(self, owner, item_id):
        with Session(self._engine) as session:
            row = session.get(WarehouseItem, (owner, item_id))
            return row.model_dump(exclude={"owner_id"}) if row else None

    def create(self, owner, row):
        try:
            with Session(self._engine) as session:
                session.add(WarehouseItem(owner_id=owner, **row))
                session.commit()
        except IntegrityError as exc:
            raise WarehouseDuplicate from exc

    def replace(self, owner, row, expected_revision):
        fields = {key: value for key, value in row.items() if key != "id"}
        try:
            with Session(self._engine) as session:
                result = session.execute(
                    update(WarehouseItem).where(
                        WarehouseItem.owner_id == owner,
                        WarehouseItem.id == row["id"],
                        WarehouseItem.revision == expected_revision,
                    ).values(**fields)
                )
                session.commit()
                return result.rowcount == 1
        except IntegrityError as exc:
            raise WarehouseDuplicate from exc
