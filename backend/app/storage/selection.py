"""Durable, account-scoped research batches and saved opportunities."""
from copy import deepcopy
from threading import Lock

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .models import SelectionRecord


class MemorySelection:
    def __init__(self):
        self._records = {}
        self._lock = Lock()

    def list(self, owner, kind):
        with self._lock:
            return deepcopy([value for key, value in self._records.items() if key[:2] == (owner, kind)])

    def get(self, owner, kind, identifier):
        with self._lock:
            return deepcopy(self._records.get((owner, kind, identifier)))

    def put(self, owner, kind, identifier, data):
        with self._lock:
            self._records[owner, kind, identifier] = deepcopy(data)

    def create(self, owner, kind, identifier, data):
        """原子「仅当不存在时插入」：已存在返回 False（并发领取/幂等用）。"""
        with self._lock:
            key = owner, kind, identifier
            if key in self._records:
                return False
            self._records[key] = deepcopy(data)
            return True

    def replace(self, owner, kind, identifier, data):
        with self._lock:
            key = owner, kind, identifier
            if key not in self._records:
                return False
            self._records[key] = deepcopy(data)
            return True

    def delete(self, owner, kind, identifier):
        with self._lock:
            return self._records.pop((owner, kind, identifier), None) is not None


class SqlSelection:
    def __init__(self, engine):
        self._engine = engine

    def list(self, owner, kind):
        with Session(self._engine) as session:
            query = select(SelectionRecord).where(SelectionRecord.owner_id == owner, SelectionRecord.kind == kind)
            return [record.payload for record in session.exec(query)]

    def get(self, owner, kind, identifier):
        with Session(self._engine) as session:
            record = session.get(SelectionRecord, (owner, kind, identifier))
            return record.payload if record else None

    @staticmethod
    def _matching(owner, kind, identifier):
        return (
            SelectionRecord.owner_id == owner,
            SelectionRecord.kind == kind,
            SelectionRecord.id == identifier,
        )

    def create(self, owner, kind, identifier, data):
        """原子「仅当不存在时插入」：依赖主键唯一约束；已存在（IntegrityError）返回 False。"""
        try:
            with Session(self._engine) as session:
                session.add(SelectionRecord(owner_id=owner, kind=kind, id=identifier, payload=data))
                session.commit()
            return True
        except IntegrityError:
            return False

    def put(self, owner, kind, identifier, data):
        fields = self._matching(owner, kind, identifier)
        change = update(SelectionRecord).where(*fields).values(payload=data)
        try:
            with Session(self._engine) as session:
                if not session.execute(change).rowcount:
                    session.add(SelectionRecord(owner_id=owner, kind=kind, id=identifier, payload=data))
                session.commit()
        except IntegrityError:
            with Session(self._engine) as session:
                if not session.execute(change).rowcount:
                    raise
                session.commit()

    def delete(self, owner, kind, identifier):
        with Session(self._engine) as session:
            result = session.execute(delete(SelectionRecord).where(*self._matching(owner, kind, identifier)))
            session.commit()
            return bool(result.rowcount)

    def replace(self, owner, kind, identifier, data):
        with Session(self._engine) as session:
            change = update(SelectionRecord).where(*self._matching(owner, kind, identifier)).values(payload=data)
            result = session.execute(change)
            session.commit()
            return bool(result.rowcount)
