from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain.sales_forecast import BUSINESS_TZ
from app.main import app
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository


def sign_in(username, password='test-record-password'):
    client = TestClient(app, headers={'Origin': 'http://testserver'})
    result = client.post('/api/v1/auth/session', json={'username': username, 'password': password})
    assert result.status_code == 200, result.text
    return client


def report(repo, owner):
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, status='done', info={'product': '测试商品'})
    repo.append_result(task, compliance=[{'item': '证书一致性', 'basis': '示例规则', 'risk_level': '黄',
                                          'need_verify': '是', 'action_status': '待处理'}])
    return task, repo.get_compliance_rows(task)[0]['row_key']


def payload(revision=0, **kwargs):
    return {'operation_id': uuid4().hex, 'expected_revision': revision, 'handler_name': 'test-record-owner',
            'status': '处理中', 'conclusion': '开始验证证书', 'notes': '待回查供应商',
            'change_reason': '补充核验结论' if revision else '', **kwargs}


@pytest.mark.parametrize('use_sql', [False, True])
def test_processing_version_permissions_persistence_and_legacy_compliance(monkeypatch, tmp_path, use_sql):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-record-password')
    monkeypatch.setenv('SAILCOMPASS_ADMIN_USERNAME', 'test-record-admin')
    if use_sql:
        engine = build_engine('sqlite:///' + (tmp_path / 'manual-processing.db').as_posix())
        set_repository(SqlRepository(engine))
    repo = get_repository()
    auth.ensure_admin_seeded()
    owner = auth.create_user('test-record-owner', 'test-record-password')
    other = auth.create_user('test-record-other', 'test-record-password')
    task, row = report(repo, owner['id'])
    url = f'/api/v1/tasks/{task}/compliance/{row}/manual-processing'
    public_task, public_row = report(repo, 'visitor')
    public_url = f'/api/v1/tasks/{public_task}/compliance/{public_row}/manual-processing'
    with sign_in('test-record-owner') as alice, sign_in('test-record-other') as bob, sign_in('test-record-admin') as admin, TestClient(app, headers={'Origin': 'http://testserver'}) as visitor:
        assert visitor.get(public_url).json()['current'] is None
        assert visitor.put(public_url, json=payload()).status_code == 401
        assert visitor.get(url).status_code == bob.get(url).status_code == 404
        assert bob.put(url, json=payload()).status_code == 404
        assert bob.get(f'/api/v1/admin/manual-processing/reports/{task}').status_code == 403
        assert admin.get(f'/api/v1/tasks/{task}').status_code == 404
        first = alice.get(url).json()
        assert first['current'] is None and first['can_edit'] and not first['can_backdate']
        assert datetime.fromisoformat(first['server_time']).utcoffset() == timedelta(hours=8)
        assert alice.put(url, json=payload(handler_name='  ')).status_code == 422
        assert alice.put(url, json=payload(status='已处理', conclusion='')).status_code == 400
        assert alice.put(url, json=payload(handler_id=other['id'])).status_code == 403
        assert alice.put(url, json=payload(processing_time='2026-12-12T08:00:00+08:00')).status_code == 403

        submitted = payload()
        saved = alice.put(url, json=submitted)
        assert saved.status_code == 200, saved.text
        version = saved.json()['current']
        assert version['revision'] == 1 and version['handler_id'] == owner['id']
        assert (version['previous_status'], version['status']) == ('待处理', '处理中')
        assert version['operator_id'] == owner['id'] and version['processing_time'] == version['submitted_at']
        assert alice.put(url, json=submitted).json()['current'] == version
        assert alice.put(url, json={**submitted, 'notes': '改用已提交的键'}).status_code == 409
        assert alice.put(url, json=payload()).status_code == 409

        if use_sql:
            set_repository(SqlRepository(engine))
            repo = get_repository()
        assert alice.get(url).json()['current'] == version
        assert admin.get(f'/api/v1/admin/manual-processing/reports/{task}').json()['rows'][0]['status'] == '处理中'
        historical_time = (datetime.now(BUSINESS_TZ) - timedelta(days=1)).replace(second=0, microsecond=0).isoformat()
        assigned = admin.put(url, json=payload(1, handler_id=other['id'], handler_name='ignored',
                                              processing_time=historical_time, status='需进一步复核'))
        assert assigned.status_code == 200, assigned.text
        second = assigned.json()['current']
        assert second['handler_name'] == other['username'] and second['operator_name'] == 'test-record-admin'
        assert second['processing_time'] == historical_time and second['submitted_at'] != historical_time
        assert alice.put(url, json=payload(2)).status_code == 403
        final = alice.put(url, json=payload(2, status='已处理', handler_id=other['id'], handler_name=other['username'],
                                           conclusion='所列资料已核验', notes='供应商已交付文件'))
        assert final.status_code == 200, final.text
        assert final.json()['current']['processing_time'] == historical_time
        history = alice.get(url + '/history').json()['versions']
        assert [entry['revision'] for entry in history] == [3, 2, 1]
        assert history[0]['previous_status'] == '需进一步复核'
        assert history[0]['change_reason'] == '补充核验结论'
        assert repo.get_compliance_rows(task)[0]['action_status'] == '待处理'
        assert repo.pending_compliance_count(task) == 1
        repo.append_result(task, compliance=[])
        assert not admin.get(url).json()['can_edit']
        assert len(admin.get(url + '/history').json()['versions']) == 3
        assert admin.get(f'/api/v1/admin/manual-processing/reports/{task}').json()['rows'][0]['archived'] is True
        assert alice.put(url, json=payload(3, handler_id=other['id'], handler_name=other['username'])).status_code == 404


def test_sql_simultaneous_writes_create_only_one_next_revision(monkeypatch, tmp_path):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-record-password')
    set_repository(SqlRepository(build_engine('sqlite:///' + (tmp_path / 'parallel.db').as_posix())))
    owner = auth.create_user('test-record-owner', 'test-record-password')
    task, row = report(get_repository(), owner['id'])
    url = f'/api/v1/tasks/{task}/compliance/{row}/manual-processing'
    with sign_in('test-record-owner') as client, ThreadPoolExecutor(max_workers=2) as workers:
        statuses = list(workers.map(lambda _: client.put(url, json=payload()).status_code, range(2)))
        assert sorted(statuses) == [200, 409]
        assert len(client.get(url + '/history').json()['versions']) == 1


@pytest.mark.parametrize('use_sql', [False, True])
def test_processing_field_validation_and_future_time(monkeypatch, tmp_path, use_sql):
    """字段校验：非法状态/超长字段/非 UUID 操作号/多余字段 422；未来时间 400；编辑缺修改说明 400。"""
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-record-password')
    monkeypatch.setenv('SAILCOMPASS_ADMIN_USERNAME', 'test-record-admin')
    if use_sql:
        engine = build_engine('sqlite:///' + (tmp_path / 'validate.db').as_posix())
        set_repository(SqlRepository(engine))
    auth.ensure_admin_seeded()
    owner = auth.create_user('test-record-owner', 'test-record-password')
    task, row = report(get_repository(), owner['id'])
    url = f'/api/v1/tasks/{task}/compliance/{row}/manual-processing'
    with sign_in('test-record-owner') as client:
        assert client.put(url, json=payload(status='已完成')).status_code == 422
        assert client.put(url, json=payload(processing_time='not-a-date')).status_code == 422
        assert client.put(url, json=payload(handler_name='x' * 101)).status_code == 422
        assert client.put(url, json=payload(conclusion='x' * 2001)).status_code == 422
        assert client.put(url, json=payload(operation_id='not-a-uuid')).status_code == 422
        assert client.put(url, json={**payload(), 'unexpected': 1}).status_code == 422
        assert client.put(url, json=payload(status='待处理', conclusion='')).status_code == 200
    with sign_in('test-record-admin') as admin:
        past = (datetime.now(BUSINESS_TZ) - timedelta(hours=1)).replace(microsecond=0).isoformat()
        future = (datetime.now(BUSINESS_TZ) + timedelta(days=1)).isoformat()
        assert admin.put(url, json=payload(1, handler_name='test-record-owner', processing_time=future)).status_code == 400
        edited = admin.put(url, json=payload(1, handler_name='test-record-owner', processing_time=past,
                                             conclusion='管理员补录', change_reason='补充历史记录'))
        assert edited.status_code == 200, edited.text
        assert edited.json()['current']['processing_time'] == past
        missing_reason = admin.put(url, json=payload(2, handler_name='test-record-owner', change_reason=''))
        assert missing_reason.status_code == 400
        assert missing_reason.json()['error']['code'] == 'VALIDATION_ERROR'
        assert admin.put(url, json=payload(2, handler_name='test-record-owner', handler_id='no-such-user',
                                           change_reason='调整处理人')).status_code == 400
