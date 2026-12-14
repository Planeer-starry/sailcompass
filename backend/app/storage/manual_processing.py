from copy import deepcopy

from sqlmodel import Session, select

from .models import ComplianceRow, ManualProcessingVersion, Task


class ProcessingConflict(ValueError):
    pass


class TargetUnavailable(ValueError):
    pass


class MemoryManualProcessing:
    def __init__(self, lock, task, risks):
        self._lock, self._task, self._risks = lock, task, risks
        self._versions = {}

    def history(self, task_id, row_key, before=None, limit=20):
        with self._lock:
            rows = reversed(self._versions.get((task_id, row_key), []))
            return deepcopy([row['snapshot'] for row in rows if before is None or row['snapshot']['revision'] < before][:limit])

    def recorded_rows(self, task_id):
        with self._lock:
            return [deepcopy(rows[-1]['snapshot']) for (task, _), rows in self._versions.items() if task_id == task and rows]

    def save(self, task_id, row_key, operation, digest, expected, build):
        with self._lock:
            task = self._task(task_id)
            risk = next((row for row in self._risks(task_id) if row['row_key'] == row_key), None) if task else None
            if risk is None:
                raise TargetUnavailable
            rows = self._versions.setdefault((task_id, row_key), [])
            for entry in rows:
                if entry['operation'] == operation:
                    if entry['digest'] != digest:
                        raise ProcessingConflict
                    return deepcopy(entry['snapshot'])
            if expected != len(rows):
                raise ProcessingConflict
            snapshot = build(rows[-1]['snapshot'] if rows else None, risk['item'])
            rows.append({'operation': operation, 'digest': digest, 'snapshot': deepcopy(snapshot)})
            return snapshot


class SqlManualProcessing:
    def __init__(self, engine):
        self._engine = engine

    @staticmethod
    def _versions(task_id, row_key):
        return select(ManualProcessingVersion).where(ManualProcessingVersion.task_id == task_id,
                                                     ManualProcessingVersion.row_key == row_key)

    def history(self, task_id, row_key, before=None, limit=20):
        with Session(self._engine) as session:
            query = self._versions(task_id, row_key)
            if before is not None:
                query = query.where(ManualProcessingVersion.revision < before)
            return [row.snapshot for row in session.exec(query.order_by(ManualProcessingVersion.revision.desc()).limit(limit))]

    def recorded_rows(self, task_id):
        from sqlalchemy import func

        model = ManualProcessingVersion
        latest = (select(model.row_key, func.max(model.revision).label('revision'))
                  .where(model.task_id == task_id).group_by(model.row_key).subquery())
        with Session(self._engine) as session:
            query = (select(model).join(latest, (model.row_key == latest.c.row_key) & (model.revision == latest.c.revision))
                     .where(model.task_id == task_id))
            return [row.snapshot for row in session.exec(query)]

    def save(self, task_id, row_key, operation, digest, expected, build):
        with Session(self._engine) as session:
            if self._engine.dialect.name == 'sqlite':
                session.connection().exec_driver_sql('BEGIN IMMEDIATE')
            task = session.exec(select(Task).where(Task.id == task_id, Task.deleted_at == 0).with_for_update()).first()
            if task is None:
                raise TargetUnavailable
            risk = session.exec(select(ComplianceRow).where(ComplianceRow.task_id == task_id, ComplianceRow.row_key == row_key)
                                .with_for_update()).first()
            if risk is None:
                raise TargetUnavailable
            versions = self._versions(task_id, row_key)
            replay = session.exec(versions.where(ManualProcessingVersion.request_id == operation)).first()
            if replay:
                if replay.request_hash != digest:
                    raise ProcessingConflict
                return replay.snapshot
            latest = session.exec(versions.order_by(ManualProcessingVersion.revision.desc()).limit(1)).first()
            revision = latest.revision if latest else 0
            if revision != expected:
                raise ProcessingConflict
            snapshot = build(latest.snapshot if latest else None, risk.item)
            session.add(ManualProcessingVersion(task_id=task_id, row_key=row_key, revision=revision + 1,
                                                request_id=operation, request_hash=digest, snapshot=snapshot))
            session.commit()
            return snapshot
