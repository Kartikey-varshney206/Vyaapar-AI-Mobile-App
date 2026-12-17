"""Verify native UI API contracts; never initiate calls, submit outcomes or send audio."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import httpx

STATE = Path(__file__).resolve().parents[1] / 'state'
BASE = 'http://127.0.0.1:8000'
with httpx.Client(timeout=90) as client:
    def get(path, **params):
        response = client.get(BASE + path, params=params)
        response.raise_for_status()
        return response.json()
    catalog = get('/api/products', limit=10000)
    snapshot = get('/api/market-watch')
    assert {p['product_id'] for p in snapshot['products']} == {p['product_id'] for p in catalog}
    assert snapshot['catalog_total'] == len(catalog) == 400
    tomato = get('/api/market-watch', q='tomato')
    expected = {p['product_id'] for p in catalog if 'tomato' in p['name'].lower() or 'tomato' in p['category'].lower()}
    assert {p['product_id'] for p in tomato['products']} == expected
    quoted = [p for p in snapshot['products'] if p['latest_quote']]
    assert all(p['latest_quote'] is None for p in snapshot['products'] if p['status'] == 'NOT_CHECKED')
    for product in quoted:
        quote = product['latest_quote']
        assert quote['price'] > 0 and urlsplit(quote['url']).scheme in {'https', 'http'}
    calls = get('/api/calls')
    assert all('transcript_turns' in record and 'transcript_text' in record for record in calls)
    sample = next(record for record in calls if record['status'] == 'COMPLETED')
    detail = get('/api/calls/' + sample['id'])
    assert detail['transcript_turns'] and detail['transcript_text']
    assert all(turn['role'] in {'agent', 'user', 'unknown'} for turn in detail['transcript_turns'])
    collections = get('/api/collections', filter='all')
    assert collections['count'] == 250 and collections['meta']['as_of'] == '2025-06-01'
    session = get('/api/advisor/session')
    assert session['agent_id'] == 'agent_advisor_example'
    assert urlsplit(session['ws_url']).scheme == 'wss'
    unauthenticated = client.post(BASE + '/api/collection-tools/get_collection_context', json={'customer_id':'probe','invoice_id':'probe'})
    assert unauthenticated.status_code == 401
    invalid = client.post(BASE + '/api/market-watch/refresh', json={'product_id':'NONEXISTENT-TEST-ID'})
    assert invalid.status_code == 404
    env_file = STATE.parent / '.env'
    configured_phone = next((line.split('=', 1)[1].strip() for line in env_file.read_text(encoding='utf-8').splitlines() if line.startswith('DEFAULT_TEST_PHONE=')), '') if env_file.exists() else ''
    test_phone = os.environ.get('VYAPAAR_TEST_PHONE', configured_phone)
    readiness = {'can_call':None, 'tool_connectivity':{'available':None, 'reason':'Preflight skipped: set a consenting VYAPAAR_TEST_PHONE or DEFAULT_TEST_PHONE'}}
    if test_phone:
        preview = client.post(BASE + '/api/calls/preview', json={'purpose':'COLLECTION','target_id':collections['items'][0]['invoice_id'],'phone':test_phone,'confirm':False})
        preview.raise_for_status()
        readiness = preview.json()
        assert readiness['can_call'] and readiness['tool_connectivity']['available']
    report = {'catalog_products':len(catalog), 'tomato_catalog_matches':len(tomato['products']),
        'real_quoted_products':len(quoted), 'tomato_sourced_quotes':len(next(p for p in quoted if p['product_id']=='PROD025')['offers']),
        'formatted_calls':len(calls), 'sample_speaker_turns':len(detail['transcript_turns']),
        'collection_pending_invoices':collections['count'], 'collection_snapshot':collections['meta']['as_of'],
        'boss_identity_and_wss':'PASS; no microphone/audio sent', 'tool_unauthenticated_http':unauthenticated.status_code,
        'invalid_market_product_http':invalid.status_code, 'source':get('/api/health')['source'],
        'collection_preview_ready':readiness['can_call'], 'fresh_scoped_gateway_check':readiness['tool_connectivity']}
    (STATE / 'ui-api-smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))
