from datetime import date, datetime, timedelta
from io import BytesIO

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import auth
from app.api.v1 import product_selection_v1 as selection, warehouse_v1
from app.main import app
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, set_repository

ROOT = '/api/v1/selection'
QUERY = {'market': '美国', 'platform': 'Amazon', 'days': 7}


def login(username):
    auth.create_user(username, 'test-password', role='user')
    client = TestClient(app, headers={'Origin': 'http://testserver'})
    assert client.post('/api/v1/auth/session', json={'username': username, 'password': 'test-password'}).status_code == 200
    return client


def dataset():
    return {
        'market': '美国', 'platform': 'Amazon', 'source': '样本观测台账', 'kind': 'market_signal',
        'method': '测试用需求观测与询价样本', 'source_url': 'https://example.com/research',
        'rows': [{'day': f'2026-12-{day:02d}', 'product': '保温杯', 'category': '家居用品',
                  'keyword': '通勤', 'value': value, 'competitors': 8, 'sale_price': '20.00',
                  'unit_cost': '10.00', 'low': '18.00', 'high': '22.00', 'currency': 'USD'}
                 for day, value in zip(range(1, 5), (40, 50, 60, 70))],
    }


@pytest.mark.parametrize('sql', [False, True])
def test_selection_rank_detail_and_durable_account_pool(monkeypatch, tmp_path, sql):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    monkeypatch.setattr(selection, '_now', lambda: datetime.fromisoformat('2026-12-04T11:30:00+08:00'))
    if sql:
        engine = build_engine('sqlite:///' + (tmp_path / 'selection.db').as_posix())
        set_repository(SqlRepository(engine))

    with login('selection-alice') as alice, login('selection-bob') as bob, TestClient(app) as visitor:
        assert visitor.get(ROOT + '/datasets').status_code == 401
        created = alice.post(ROOT + '/datasets', json=dataset())
        assert created.status_code == 201, created.text
        batch = created.json()
        assert batch['count'] == 4
        assert 'rows' not in batch
        assert bob.get(ROOT + '/datasets').json() == []
        assert bob.delete(f"{ROOT}/datasets/{batch['id']}").status_code == 404

        result = alice.post(ROOT + '/opportunities/query', json={**QUERY, 'query': '通勤'}).json()
        item, = result['items']
        assert (item['rank'], item['score'], item['coverage']) == (1, 70.0, 100)
        assert item['scores'] == {'demand': 55, 'competition': 84, 'profit': 50, 'trend': 94.4, 'coverage': 100}
        assert [p['value'] for p in item['series'][0]['points']] == [40, 50, 60, 70]
        assert item['series'][0]['source_url'] == 'https://example.com/research'
        assert result['from'] == '2026-11-28'
        detail_query = {**QUERY, 'id': item['id']}
        assert alice.post(ROOT + '/opportunities/query', json=detail_query).json()['items'][0] == item
        assert bob.post(ROOT + '/opportunities/query', json=detail_query).status_code == 404
        assert alice.post(ROOT + '/opportunities/query', json={**QUERY, 'weights': {'profit': 100}}).status_code == 400

        saved = alice.put(ROOT + '/pool', json=detail_query)
        assert saved.status_code == 200, saved.text
        path = f"{ROOT}/pool/{item['id']}"
        assert alice.patch(path, json={'notes': '下一轮询价', 'folder': '家居'}).json()['folder'] == '家居'
        assert alice.put(ROOT + '/pool', json=detail_query).json()['notes'] == '下一轮询价'
        assert bob.get(ROOT + '/pool').json() == []
        assert bob.delete(path).status_code == 404
        if sql:
            set_repository(SqlRepository(engine))
            assert alice.get(ROOT + '/pool').json()[0]['notes'] == '下一轮询价'
        assert alice.delete(path).status_code == 204
        assert alice.patch(path, json={'notes': 'removed'}).status_code == 404


def test_search_interest_remains_distinct_and_missing_fields_are_unknown(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    monkeypatch.setattr(selection, '_now', lambda: datetime.fromisoformat('2026-12-04T11:30:00+08:00'))
    observation = {'product': '标签纸', 'day': '2026-12-04', 'value': 91}
    batch = {**dataset(), 'kind': 'search_interest', 'rows': [observation]}
    with login('selection-sparse') as client:
        assert client.post(ROOT + '/datasets', json=batch).status_code == 201
        result = client.post(ROOT + '/opportunities/query', json=QUERY).json()
        item, = result['items']
        assert item['series'][0]['kind'] == 'search_interest'
        assert item['demand'] is item['score'] is item['rank'] is item['price'] is None
        assert item['trend'] == 'unknown'
        assert client.post(ROOT + '/datasets', json={**batch, 'rows': [observation] * 2}).status_code == 400
        future = {**observation, 'day': '2026-12-05'}
        assert client.post(ROOT + '/datasets', json={**batch, 'rows': [future]}).status_code == 400


def test_forecast_checks_dates_and_reports_real_backtest_error(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    monkeypatch.setattr(selection, '_now', lambda: datetime.fromisoformat('2026-12-04T11:30:00+08:00'))
    rows = [{'day': (date(2026, 12, 4) - timedelta(days=offset)).isoformat(), 'units': 8}
            for offset in range(15, 0, -1)]
    rows[-1]['units'] = 15
    payload = {**{key: QUERY[key] for key in ('market', 'platform')}, 'product': '保温杯',
               'source': '测试订单台账', 'horizon': 7, 'sales': rows}
    with login('selection-forecast') as client:
        response = client.post(ROOT + '/forecast', json=payload)
        assert response.status_code == 200, response.text
        result = response.json()
        assert (result['units_low'], result['units_estimate'], result['units_high']) == (56, 63, 63)
        assert (result['backtest_days'], result['mae_daily']) == (8, 0.88)
        assert result['anomalies'] == rows[-1:]
        assert result['observations'] == 15
        missing = client.post(ROOT + '/forecast', json={**payload, 'sales': rows[:8] + rows[9:]})
        assert missing.status_code == 400
        assert rows[8]['day'] in missing.json()['error']['message']
        insufficient = client.post(ROOT + '/forecast', json={**payload, 'sales': rows[-6:]})
        assert '数据不足' in insufficient.json()['error']['message']


def test_profit_and_report_formats_from_account_data(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    monkeypatch.setattr(selection, '_now', lambda: datetime.fromisoformat('2026-12-04T11:30:00+08:00'))
    with login('selection-export') as client:
        response = client.post(ROOT + '/profit', json={
            'currency': 'USD', 'cost_currency': 'CNY', 'fx': '0.14', 'price': '20', 'purchase': '50',
            'international': '10', 'fixed': '1000', 'fee': '10', 'tax': '5', 'units': 100,
            'source': '手动录入的测试费率', 'as_of': '2026-12-04',
            'scenarios': [{'name': 'conservative', 'price': '18', 'units': 50}],
        })
        assert response.status_code == 200, response.text
        figures = response.json()['base']
        assert figures['unit_cost'] == '11.40'
        assert figures['net_profit'] == '720.00'
        assert figures['breakeven_units'] == 17
        assert figures['breakeven_price'] == '11.53'
        assert response.json()['scenarios'][0]['net_profit'] == '205.00'

        batch = dataset()
        assert client.post(ROOT + '/datasets', json=batch).status_code == 201
        item, = client.post(ROOT + '/opportunities/query', json=QUERY).json()['items']
        args = {**QUERY, 'id': item['id']}
        pdf = client.post(ROOT + '/export/pdf', json=args)
        assert pdf.status_code == 200, pdf.text if not pdf.is_success else ''
        with fitz.open(stream=pdf.content, filetype='pdf') as document:
            assert 'SailCompass' in document[0].get_text()
            assert any(page.get_images() for page in document)
        word = client.post(ROOT + '/export/docx', json=args)
        assert word.status_code == 200
        document = Document(BytesIO(word.content))
        assert 'SailCompass' in document.paragraphs[0].text
        assert len(document.inline_shapes) == 1
        excel = client.post(ROOT + '/export/xlsx', json=args)
        assert excel.status_code == 200
        workbook = load_workbook(BytesIO(excel.content))
        assert workbook['选品报告']['B1'].value == '保温杯'
        assert workbook['观测 1']['B5'].value == 70


def test_account_monitor_and_agent_advice_use_existing_evidence(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    today = datetime.fromisoformat('2026-12-04T11:30:00+08:00')
    monkeypatch.setattr(selection, '_now', lambda: today)
    with login('selection-watch') as client:
        assert client.post(ROOT + '/datasets', json=dataset()).status_code == 201
        item, = client.post(ROOT + '/opportunities/query', json=QUERY).json()['items']
        args = {**QUERY, 'id': item['id']}
        assert client.put(ROOT + '/pool', json=args).status_code == 200
        assert client.get(ROOT + '/pool/monitor').json()[0]['status'] == 'same_date'
        today += timedelta(days=1)
        new_batch = dataset()
        new_batch['rows'] = [{**new_batch['rows'][-1], 'day': '2026-12-05', 'value': 85}]
        assert client.post(ROOT + '/datasets', json=new_batch).status_code == 201
        tracked, = client.get(ROOT + '/pool/monitor').json()
        assert (tracked['status'], tracked['observed_at']) == ('updated', '2026-12-05')
        assert tracked['score_change'] > 0
        assert client.post(ROOT + '/advice', json=args).status_code == 409

        monkeypatch.setattr(selection.llm_config, 'resolve_capability_config', lambda request: {'test_config': True})
        monkeypatch.setattr(selection.llm_config, 'capability_ready', lambda cfg, modality: modality == 'text')

        def advise(item, cfg):
            assert item['demand'] == 61
            assert cfg == {'test_config': True}
            return '核对同渠道报价与新观测口径。'

        monkeypatch.setattr(selection.selection_agent, 'advise', advise)
        report = client.post(ROOT + '/advice', json=args)
        assert report.status_code == 200, report.text
        export = client.post(ROOT + '/export/docx', json=args)
        assert report.json()['text'] in [paragraph.text for paragraph in Document(BytesIO(export.content)).paragraphs]


def test_warehouse_forecast_is_retained_and_verified_against_later_actual_sales(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    current = date(2026, 12, 4)
    monkeypatch.setattr(warehouse_v1, '_today', lambda: current)
    monkeypatch.setattr(selection, '_now', lambda: datetime.fromisoformat(current.isoformat() + 'T11:30:00+08:00'))

    def sales(units):
        return [{'day': (current - timedelta(days=offset)).isoformat(), 'units': units} for offset in range(14, 0, -1)]

    with login('selection-warehouse') as alice, login('selection-other-warehouse') as bob:
        created = alice.post('/api/v1/warehouse/items', json={
            'warehouse': 'US warehouse', 'sku': 'CUP', 'product': '保温杯', 'stock_as_of': current.isoformat(),
            'market': '美国', 'platform': 'Amazon', 'on_hand': 23, 'reserved': 3, 'lead_days': 8, 'safety_stock': 2,
        })
        assert created.status_code == 201, created.text
        item = created.json()
        warehouse_path = '/api/v1/sales-forecasts/warehouse/' + item['id']
        recorded = alice.post(warehouse_path, json={'revision': item['revision'], 'sales': sales(8), 'horizon_days': 30})
        assert recorded.status_code == 200, recorded.text
        body = {'warehouse_id': item['id'], 'market': '美国', 'platform': 'Amazon', 'product': '保温杯',
                'source': '仓库历史记录', 'horizon': 7, 'sales': []}
        assert bob.post(ROOT + '/forecast', json=body).status_code == 404
        plan = alice.post(ROOT + '/forecast', json=body)
        assert plan.status_code == 200, plan.text
        assert plan.json()['warehouse']['coverage_days'] == 2.5
        assert plan.json()['warehouse']['suggested_replenishment'] == 102
        assert plan.json()['warehouse']['estimated_stockout_on'] == '2026-12-06'
        assert plan.json()['warehouse']['order_by'] == '2026-12-04'
        history = ROOT + '/forecast/history?warehouse_id=' + item['id']
        assert bob.get(history).status_code == 404
        assert alice.get(history).json()[0]['actual_units'] is None
        current += timedelta(days=7)
        updated = alice.post(warehouse_path, json={'revision': recorded.json()['revision'], 'sales': sales(9), 'horizon_days': 30})
        assert updated.status_code == 200, updated.text
        checked, = alice.get(history).json()
        assert (checked['covered_days'], checked['actual_units'], checked['absolute_error'], checked['within_range']) == (7, 63, 7, False)
