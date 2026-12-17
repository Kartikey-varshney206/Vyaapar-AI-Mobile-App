import copy
import tempfile
import time
import unittest
from pathlib import Path
from app.market_refresh import MarketRefresh
from app.anakin_prices import _extract_quote
from app.market_watch import build_catalog_snapshot
from test_market_watch import PRODUCTS, CATEGORIES, result

class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'market-cache.json'
        self.cfg = lambda key, default='': 'test-key' if key == 'ANAKIN_API_KEY' else default
        self.manager = MarketRefresh(PRODUCTS, CATEGORIES, self.cfg, lambda p, c: result(p['ProductID']), self.path)
    def tearDown(self):
        self.directory.cleanup()
    def test_get_is_cache_only_and_full_catalog_is_preserved(self):
        self.manager.runner = lambda *args: self.fail('GET performed an Anakin request')
        snap = self.manager.snapshot()
        self.assertEqual(snap['catalog_total'], 3)
        self.assertEqual(snap['counts']['not_checked'], 3)
        self.assertEqual(self.manager.snapshot(q='pack of 2')['counts']['total'], 1)
    def test_duplicate_capture_never_creates_zero_change(self):
        first = result('PROD001', price=60)
        self.manager.record(first)
        self.manager.record(copy.deepcopy(first))
        self.assertIsNone(self.manager.snapshot()['products'][0]['change']['change_pct'])
        second = result('PROD001', price=66); second['id'] = 'distinct-capture-2'
        self.manager.record(second)
        self.assertEqual(self.manager.snapshot()['products'][0]['change']['change_pct'], 10)
        self.manager.record(copy.deepcopy(second))
        self.assertEqual(self.manager.snapshot()['products'][0]['change']['change_pct'], 10)
    def test_persistence_retains_real_comparison_across_reload(self):
        self.manager.record(result('PROD001', price=60))
        second = result('PROD001', price=66); second['id'] = 'capture-2'
        self.manager.record(second)
        reloaded = MarketRefresh(PRODUCTS, CATEGORIES, self.cfg, None, self.path)
        self.assertEqual(reloaded.snapshot()['products'][0]['change']['change_pct'], 10)
    def test_previous_success_survives_a_failed_search(self):
        self.manager.record(result('PROD001', price=60))
        self.manager.record(result('PROD001', status='FAILED'))
        self.assertIsNone(self.manager.snapshot()['products'][0]['latest_quote'])
        recovered = result('PROD001', price=66); recovered['id'] = 'recovered-capture'
        self.manager.record(recovered)
        self.assertEqual(self.manager.snapshot()['products'][0]['change']['change_pct'], 10)
    def test_auth_failure_stops_all_catalog_job_without_requesting_other_products(self):
        calls = []
        def fail(p, c):
            calls.append(p['ProductID']); failed = result(p['ProductID'], status='FAILED'); failed['error'] = '403 Forbidden'; return failed
        self.manager.runner = fail
        self.manager.refresh()
        deadline = time.monotonic() + 2
        while self.manager.job['status'] == 'RUNNING' and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(calls, ['PROD001'])
        self.assertEqual(self.manager.job['status'], 'BLOCKED')
        self.assertEqual(self.manager.snapshot()['counts']['not_checked'], 2)
    def test_unknown_product_and_missing_key_are_rejected(self):
        with self.assertRaises(ValueError): self.manager.refresh('UNKNOWN')
        self.manager.cfg = lambda *args: ''
        with self.assertRaises(ValueError): self.manager.refresh()
    def test_long_and_indian_grouped_rupee_amounts_are_not_truncated(self):
        for amount in ('₹117952.50', 'INR 1,17,952.50', 'Rs. 117,952.50'):
            self.assertEqual(_extract_quote(amount)[0], 117952.5)
        self.assertIsNone(_extract_quote('Monthly EMI Rs. 200 /month'))
    def test_non_finite_prices_never_become_quotes(self):
        bad = result('PROD001', price=float('inf'))
        snap = build_catalog_snapshot(PRODUCTS, CATEGORIES, {'PROD001': bad})
        self.assertIsNone(snap['products'][0]['latest_quote'])

if __name__ == '__main__': unittest.main()
