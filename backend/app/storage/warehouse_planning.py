"""M36 规划数据仓储：在途货件行、库存池与促销活动的账号隔离存取。

Memory 与 Sql 两实现行为一致：过滤与排序逻辑共用模块级函数，避免两端口径漂移。
put_* 为按业务标识的整行替换（幂等）；revision 乐观锁校验由路由层完成（handoff：
重复同步幂等，旧 revision → 409 WAREHOUSE_CONFLICT）。
"""
from copy import deepcopy
from threading import Lock

from sqlmodel import Session, select

from .models import WarehouseInventoryPool, WarehousePromotionEvent, WarehouseShipmentLine


def _shipment_matches(row: dict, sku_id, to_warehouse, status) -> bool:
    if sku_id and row["sku_id"] != sku_id:
        return False
    if to_warehouse and row["to_warehouse"] != to_warehouse:
        return False
    if status and row["status"] != status:
        return False
    return True


def _pool_matches(row: dict, sku_id, market, platform) -> bool:
    if sku_id and row["sku_id"] != sku_id:
        return False
    if market and row["market"] != market:
        return False
    if platform and row["platform"] != platform:
        return False
    return True


def _promotion_matches(row: dict, market, platform, sku_id, from_on, to_on) -> bool:
    """促销活动过滤；from_on/to_on 为 ISO 日期字符串（字典序即时间序，区间相交）。"""
    if market and row["market"] != market:
        return False
    if platform and row["platform"] != platform:
        return False
    if sku_id and sku_id not in (row["sku_ids"] or []):
        return False
    if from_on and row["ends_on"] < from_on:
        return False
    if to_on and row["starts_on"] > to_on:
        return False
    return True


def _shipment_dict(row: WarehouseShipmentLine) -> dict:
    return row.model_dump(exclude={"owner_id"})


def _pool_dict(row: WarehouseInventoryPool) -> dict:
    return row.model_dump(exclude={"owner_id"})


def _promotion_dict(row: WarehousePromotionEvent) -> dict:
    return row.model_dump(exclude={"owner_id"})


class MemoryWarehousePlanning:
    """内存实现：键分别为 (owner, shipment_line_id) / (owner, pool_id, market, platform)
    / (owner, event_id)，与 Sql 的唯一约束一一对应。"""

    def __init__(self):
        self._shipments: dict[tuple[str, str], dict] = {}
        self._pools: dict[tuple[str, str, str, str], dict] = {}
        self._promotions: dict[tuple[str, str], dict] = {}
        self._lock = Lock()

    # -- 在途货件行 ---------------------------------------------------------
    def list_shipments(self, owner, sku_id=None, to_warehouse=None, status=None) -> list[dict]:
        with self._lock:
            rows = [
                deepcopy(row)
                for (key_owner, _line_id), row in self._shipments.items()
                if key_owner == owner
                and _shipment_matches(row, sku_id, to_warehouse, status)
            ]
        rows.sort(key=lambda row: row["shipment_line_id"])
        return rows

    def get_shipment(self, owner, shipment_line_id):
        with self._lock:
            return deepcopy(self._shipments.get((owner, shipment_line_id)))

    def put_shipment(self, owner, row) -> dict:
        with self._lock:
            self._shipments[(owner, row["shipment_line_id"])] = deepcopy(row)
        return deepcopy(row)

    # -- 库存池 -------------------------------------------------------------
    def save_pool(self, owner, row) -> dict:
        key = (owner, row["pool_id"], row["market"], row["platform"])
        with self._lock:
            self._pools[key] = deepcopy(row)
        return deepcopy(row)

    def list_pools(self, owner, sku_id=None, market=None, platform=None) -> list[dict]:
        with self._lock:
            rows = [
                deepcopy(row)
                for key, row in self._pools.items()
                if key[0] == owner and _pool_matches(row, sku_id, market, platform)
            ]
        rows.sort(key=lambda row: (row["pool_id"], row["market"], row["platform"]))
        return rows

    # -- 促销活动 -----------------------------------------------------------
    def put_promotion(self, owner, row) -> dict:
        with self._lock:
            self._promotions[(owner, row["event_id"])] = deepcopy(row)
        return deepcopy(row)

    def get_promotion(self, owner, event_id):
        with self._lock:
            return deepcopy(self._promotions.get((owner, event_id)))

    def list_promotions(self, owner, market=None, platform=None, sku_id=None,
                        from_on=None, to_on=None) -> list[dict]:
        with self._lock:
            rows = [
                deepcopy(row)
                for (key_owner, _event_id), row in self._promotions.items()
                if key_owner == owner
                and _promotion_matches(row, market, platform, sku_id, from_on, to_on)
            ]
        rows.sort(key=lambda row: row["event_id"])
        return rows


class SqlWarehousePlanning:
    """SQLModel 实现：每方法一个短事务会话；过滤/排序与 Memory 共用同一函数。"""

    def __init__(self, engine):
        self._engine = engine

    # -- 在途货件行 ---------------------------------------------------------
    def list_shipments(self, owner, sku_id=None, to_warehouse=None, status=None) -> list[dict]:
        with Session(self._engine) as session:
            rows = session.exec(
                select(WarehouseShipmentLine).where(WarehouseShipmentLine.owner_id == owner)
            ).all()
            result = [_shipment_dict(row) for row in rows]
        result = [row for row in result if _shipment_matches(row, sku_id, to_warehouse, status)]
        result.sort(key=lambda row: row["shipment_line_id"])
        return result

    def get_shipment(self, owner, shipment_line_id):
        with Session(self._engine) as session:
            row = session.get(WarehouseShipmentLine, (owner, shipment_line_id))
            return _shipment_dict(row) if row else None

    def put_shipment(self, owner, row) -> dict:
        with Session(self._engine) as session:
            session.merge(WarehouseShipmentLine(owner_id=owner, **row))
            session.commit()
        return dict(row)

    # -- 库存池 -------------------------------------------------------------
    def save_pool(self, owner, row) -> dict:
        with Session(self._engine) as session:
            existing = session.exec(
                select(WarehouseInventoryPool).where(
                    WarehouseInventoryPool.owner_id == owner,
                    WarehouseInventoryPool.pool_id == row["pool_id"],
                    WarehouseInventoryPool.market == row["market"],
                    WarehouseInventoryPool.platform == row["platform"],
                )
            ).first()
            if existing is None:
                session.add(WarehouseInventoryPool(owner_id=owner, **row))
            else:
                for key, value in row.items():
                    setattr(existing, key, value)
            session.commit()
        return dict(row)

    def list_pools(self, owner, sku_id=None, market=None, platform=None) -> list[dict]:
        with Session(self._engine) as session:
            rows = session.exec(
                select(WarehouseInventoryPool).where(WarehouseInventoryPool.owner_id == owner)
            ).all()
            result = [_pool_dict(row) for row in rows]
        result = [row for row in result if _pool_matches(row, sku_id, market, platform)]
        result.sort(key=lambda row: (row["pool_id"], row["market"], row["platform"]))
        return result

    # -- 促销活动 -----------------------------------------------------------
    def put_promotion(self, owner, row) -> dict:
        with Session(self._engine) as session:
            session.merge(WarehousePromotionEvent(owner_id=owner, **row))
            session.commit()
        return dict(row)

    def get_promotion(self, owner, event_id):
        with Session(self._engine) as session:
            row = session.get(WarehousePromotionEvent, (owner, event_id))
            return _promotion_dict(row) if row else None

    def list_promotions(self, owner, market=None, platform=None, sku_id=None,
                        from_on=None, to_on=None) -> list[dict]:
        with Session(self._engine) as session:
            rows = session.exec(
                select(WarehousePromotionEvent).where(WarehousePromotionEvent.owner_id == owner)
            ).all()
            result = [_promotion_dict(row) for row in rows]
        result = [
            row for row in result
            if _promotion_matches(row, market, platform, sku_id, from_on, to_on)
        ]
        result.sort(key=lambda row: row["event_id"])
        return result