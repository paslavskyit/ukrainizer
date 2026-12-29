"""Studio process caches. Do not hold locks while building project data."""
from collections import OrderedDict
from threading import RLock


class Cache(OrderedDict):
    def __init__(self, limit, projects=2):
        super().__init__()
        self.limit = limit
        self.projects = projects
        self.lock = RLock()

    def get(self, key, default=None):
        with self.lock:
            if key not in self: return default
            self.move_to_end(key)
            return self[key]

    def pop(self, *args):
        with self.lock: return super().pop(*args)

    def clear(self):
        with self.lock: super().clear()

    def __setitem__(self, key, value):
        with self.lock:
            super().__setitem__(key, value)
            self.move_to_end(key)
            if str(key).startswith("pdata:"):
                heavy = [k for k in self if str(k).startswith("pdata:")]
                for k in heavy[:-self.projects]: del self[k]
            while len(self) > self.limit: self.popitem(last=False)

    def resolve(self, key, stamp, build):
        hit = self.get(key)
        if hit and hit[0] == stamp: return hit[1]
        result = build()
        self[key] = (stamp, result)
        return result
