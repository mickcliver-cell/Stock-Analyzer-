import io
import unittest
from unittest.mock import patch
import app


class DailyCacheTests(unittest.TestCase):
    def test_refetches_on_new_utc_day(self):
        app._cache.clear()
        try:
            with patch.object(app, 'contact_agent', return_value='Test contact'), \
                 patch.object(app, 'utc_day', return_value='2026-12-27') as day, \
                 patch.object(app.time, 'sleep'), \
                 patch.object(app, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(b'{}')) as fetch:
                app.fetch_json('https://example.com/data')
                app.fetch_json('https://example.com/data')
                day.return_value = '2026-12-28'
                app.fetch_json('https://example.com/data')
                self.assertEqual(fetch.call_count, 2)
        finally:
            app._cache.clear()


if __name__ == '__main__':
    unittest.main()
