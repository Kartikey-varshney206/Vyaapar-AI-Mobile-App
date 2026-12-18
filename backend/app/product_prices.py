"""Share two-minute Anakin price checks across app sessions."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import monotonic


class ProductPrices:
    interval = 120

    def __init__(self, cfg, research):
        self.cfg = cfg
        self.research = research
        self.lock = Lock()
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="product-prices")
        self.recent = OrderedDict()

    def check(self, names):
        with self.lock:
            now = monotonic()
            checks = []
            for name in names:
                key = name.casefold()
                checked_at, future = self.recent.get(key, (0, None))
                if future is None or (future.done() and now - checked_at >= self.interval):
                    if sum(not item.done() for _, item in self.recent.values()) >= 16:
                        raise RuntimeError("Price checking is busy. Try again shortly.")
                    future = self.executor.submit(self.research, name, self.cfg)
                    self.recent[key] = (now, future)
                self.recent.move_to_end(key)
                checks.append(future)
            for key, (_, future) in list(self.recent.items()):
                if len(self.recent) <= 128:
                    break
                if future.done():
                    del self.recent[key]
        return {"products": [check.result() for check in checks], "refresh_seconds": self.interval}
