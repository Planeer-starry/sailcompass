import asyncio
import time
from datetime import datetime
from io import BytesIO

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import market_research_v1
from app.domain.sales_forecast import BUSINESS_TZ
from app.main import app
from app.market_research import collector, sources
from app.market_research.analysis import rank_products
from app.market_research.http import SourceError
from app.market_research.providers import ebay_browse, food_catalog, public_pages
from app.market_research.schema import Product, ResearchInput


API = '/api/v1/selection/research/jobs'
SCOPE = {'market': '美国', 'platform': 'Amazon', 'query': '花生酱', 'days': 30}


def account(name):
    auth.create_user(name, 'strong-test-password', role='user')
    client = TestClient(app, headers={'Origin': 'http://testserver'})
    assert client.post('/api/v1/auth/session', json={'username': name, 'password': 'strong-test-password'}).status_code == 200
    return client


def wait_for_result(client, identifier):
    path = API + '/' + identifier
    for _ in range(80):
        result = client.get(path).json()
        if result['status'] not in ('queued', 'running'):
            return result
        time.sleep(0.03)
    pytest.fail('research did not terminate in time')


@pytest.fixture(autouse=True)
def sources_clean(monkeypatch):
    monkeypatch.setenv('SAILCOMPASS_ADMIN_PASSWORD', 'test-admin-password')
    for name in ('OPEN_FOOD_FACTS', 'BRAVE_API_KEY', 'BRAVE_STORAGE_RIGHTS', 'EBAY_CLIENT_ID', 'EBAY_CLIENT_SECRET',
                 'EBAY_RESEARCH_RIGHTS', 'PUBLIC_URLS'):
        monkeypatch.delenv('MARKET_RESEARCH_' + name, raising=False)
    monkeypatch.setattr(collector, '_cache', {})


def test_research_results_events_history_and_exports_are_account_scoped(monkeypatch):
    async def catalog(client, scope, now):
        product = Product(external_id='off:00001', product_name='Test peanut butter', market=scope.market,
                          category='peanut-butters', product_url='https://world.openfoodfacts.org/product/00001',
                          source_name='Open Food Facts', source_url=sources.OFF, collected_at=now)
        return {'products': [product, product], 'links': []}

    monkeypatch.setitem(collector.ADAPTERS, 'open_food_facts', catalog)
    with account('market-alice') as alice, account('market-bob') as bob:
        response = alice.post(API, json=SCOPE)
        assert response.status_code == 202, response.text
        identifier = response.json()['id']
        assert bob.get(API + '/' + identifier).status_code == 404
        assert bob.get(API + '/' + identifier + '/events').status_code == 404
        assert bob.get(API).json() == []
        terminal = wait_for_result(alice, identifier)
        assert terminal['status'] == 'completed'
        report = terminal['report']
        product, = report['ranking']
        assert product['product']['price'] is product['product']['platform'] is product['score'] is None
        assert product['product']['market'] == '美国'
        assert report['series'] == []
        assert report['ai_status'] == 'unconfigured'
        assert any(source['status'] == 'unconfigured' and source['id'] == 'brave' for source in report['sources'])
        assert [stage['stage'] for stage in terminal['steps']] == ['connect', 'search', 'extract', 'competitors', 'demand']
        event = alice.get(API + '/' + identifier + '/events')
        assert event.headers['content-type'].startswith('text/event-stream')
        assert 'event: job' in event.text and 'completed' in event.text
        assert 'report' not in alice.get(API).json()[0]
        path = API + '/' + identifier
        assert bob.get(path + '/export/pdf').status_code == 404
        assert alice.get(path + '/products/' + product['id']).json()['product']['source_url'] == sources.OFF
        assert alice.get(path + '/export/pdf').content.startswith(b'%PDF')
        doc = Document(BytesIO(alice.get(path + '/export/docx').content))
        assert any('world.openfoodfacts.org/product/00001' in paragraph.text for paragraph in doc.paragraphs)


def test_research_failure_retry_and_cancel(monkeypatch):
    async def failure(*args):
        raise SourceError('服务限流（HTTP 429）')

    monkeypatch.setitem(collector.ADAPTERS, 'open_food_facts', failure)
    with account('market-retry') as client:
        identifier = client.post(API, json=SCOPE).json()['id']
        failure_job = wait_for_result(client, identifier)
        assert failure_job['status'] == 'failed'
        assert any('429' in source['message'] for source in failure_job['sources'])
        assert client.get(API + '/' + identifier + '/export/pdf').status_code == 409

        async def pending(*args):
            await asyncio.sleep(10)

        monkeypatch.setitem(collector.ADAPTERS, 'open_food_facts', pending)
        retry = client.post(API + '/' + identifier + '/retry')
        assert retry.status_code == 202
        new_id = retry.json()['id']
        assert new_id != identifier
        assert client.post(API, json=SCOPE).status_code == 409
        assert client.post(API + '/' + new_id + '/cancel').json()['status'] == 'cancelled'
        assert client.get(API + '/' + new_id).json()['report'] is None


def test_agent_links_validated_evidence_and_preserves_actual_user_observations(monkeypatch):
    async def catalog(client, scope, now):
        return {'products': [Product(external_id='off:00001', product_name='花生酱', category='peanut-butters',
                                     product_url='https://world.openfoodfacts.org/product/00001',
                                     source_name='Open Food Facts', source_url=sources.OFF, collected_at=now)], 'links': []}

    def model(system, data, temperature, cfg):
        import json

        evidence = json.loads(data)['evidence']
        item = next(key for key in evidence if key != 'series-0')
        return json.dumps({'findings': [
            {'kind': 'action', 'evidence': [item, 'series-0'], 'text': '核对可比渠道的报价。'},
            {'kind': 'hypothesis', 'evidence': ['invented'], 'text': '缺少来源。'},
        ]})

    monkeypatch.setitem(collector.ADAPTERS, 'open_food_facts', catalog)
    monkeypatch.setattr(market_research_v1.llm_config, 'resolve_capability_config', lambda request: {'stub': True})
    monkeypatch.setattr(market_research_v1.llm_config, 'capability_ready', lambda cfg, capability: True)
    monkeypatch.setattr('app.agents.market_research_agent.call_llm', model)
    with account('market-advice') as client:
        today = datetime.now(BUSINESS_TZ).date().isoformat()
        uploaded = client.post('/api/v1/selection/datasets', json={'market': '美国', 'platform': 'Amazon', 'kind': 'search_interest',
                              'source': '测试渠道台账', 'method': '单次观测', 'rows': [{'product': '花生酱', 'day': today, 'value': 43}]})
        assert uploaded.status_code == 201
        identifier = client.post(API, json=SCOPE).json()['id']
        report = wait_for_result(client, identifier)['report']
        assert report['ai_status'] == 'available' and len(report['advice']) == 1
        series, = report['series']
        assert series['kind'] == 'search_interest'
        assert series['points'][0]['trend_value'] == 43
        assert series['points'][0]['collected_at'] is None
        assert report['ranking'][0]['scores']['demand'] is None


def test_public_catalog_contract_keeps_countries_and_missing_values():
    def respond(request):
        assert request.url.params['countries_tags_en'] == 'en:united-states'
        return httpx.Response(200, json={'products': [
            {'code': '0000001', 'product_name': 'Food A', 'brands': 'Maker', 'countries_tags': ['en:united-states']},
            {'code': '0000002', 'product_name': 'Food B', 'countries_tags': ['en:france']},
        ]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await food_catalog.open_food_facts(client, ResearchInput.model_validate(SCOPE), datetime.now(BUSINESS_TZ))

    data = asyncio.run(run())
    item, = data['products']
    assert item.platform is item.price is item.rating is item.review_count is None


def test_ebay_browse_uses_marketplace_and_scores_a_comparable_price_sample(monkeypatch):
    monkeypatch.setenv('MARKET_RESEARCH_EBAY_CLIENT_ID', 'test-app')
    monkeypatch.setenv('MARKET_RESEARCH_EBAY_CLIENT_SECRET', 'test-app-secret')
    monkeypatch.setenv('MARKET_RESEARCH_EBAY_RESEARCH_RIGHTS', '1')
    scope = ResearchInput.model_validate({**SCOPE, 'platform': 'eBay', 'market': '英国'})
    paths = []

    def respond(request):
        paths.append(request.url.path)
        if request.url.path.endswith('/token'):
            assert request.method == 'POST' and request.headers['authorization'].startswith('Basic ')
            return httpx.Response(200, json={'access_token': 'fixture-token'})
        assert request.headers['x-ebay-c-marketplace-id'] == 'EBAY_GB'
        assert request.headers['authorization'] == 'Bearer fixture-token'
        return httpx.Response(200, json={'itemSummaries': [
            {'itemId': f'v1|{idx}|0', 'title': f'Test item {idx}', 'itemWebUrl': f'https://www.ebay.co.uk/itm/{idx}',
             'price': {'value': str(price), 'currency': 'GBP'}, 'categories': [{'categoryName': 'Spreads'}]}
            for idx, price in enumerate((8, 10, 12), start=1)]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await ebay_browse.ebay(client, scope, datetime.now(BUSINESS_TZ))

    assert sources.state(scope)['ebay'][1] == 'ready'
    rows = rank_products(asyncio.run(run())['products'], [], scope.weights)
    assert len(paths) == 2 and len(rows) == 3
    assert rows[0]['scores']['profit'] == 60
    assert rows[0]['scores']['competition'] == 96
    assert rows[0]['score'] == 39.2
    assert rows[0]['scores']['demand'] is rows[0]['scores']['trend'] is None


def test_public_product_page_requires_robots_permission_before_fetch(monkeypatch):
    url = 'https://catalog.example/products/blocked'
    seen = []

    def fetch_page(target, **options):
        seen.append(target)
        assert options['max_redirects'] == 0
        return target, 'User-agent: *\nDisallow: /products/blocked'

    monkeypatch.setattr(public_pages, 'safe_fetch_page', fetch_page)
    with pytest.raises(SourceError, match='禁止采集'):
        public_pages._approved_product_page(url)
    assert seen == ['https://catalog.example/robots.txt']
