"""Model-independent comparison with bounded, content-addressed vector cache."""
import hashlib
import math
import time
from collections import OrderedDict


def unit_vector(values):
    if not isinstance(values, (list, tuple)) or not values or len(values) > 32768:
        raise ValueError("Invalid vector shape")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in values):
        raise ValueError("Invalid vector values")
    scale = max(abs(x) for x in values)
    if scale == 0:
        raise ValueError("Zero vector")
    scaled = [x / scale for x in values]
    norm = math.sqrt(math.fsum(x*x for x in scaled))
    return tuple(x / norm for x in scaled)


class VectorCache:
    def __init__(self, capacity=1000, ttl=3600):
        self.capacity, self.ttl = capacity, ttl
        self.items = OrderedDict()

    def key(self, namespace, text):
        return (namespace, hashlib.sha256(text.encode('utf-8')).hexdigest())

    def get(self, namespace, text):
        key = self.key(namespace, text)
        found = self.items.get(key)
        if found is None:
            return None
        if found[0] <= time.monotonic():
            del self.items[key]
            return None
        self.items.move_to_end(key)
        return found[1]

    def put(self, namespace, text, vector):
        key = self.key(namespace, text)
        self.items[key] = (time.monotonic() + self.ttl, vector)
        self.items.move_to_end(key)
        while len(self.items) > self.capacity:
            self.items.popitem(last=False)


async def compare_vectors(texts, provider, cache):
    namespace = provider.namespace
    vectors = {text: cache.get(namespace, text) for text in texts}
    missing = [text for text, vector in vectors.items() if vector is None]
    if missing:
        raw = await provider.embed(missing)
        if not isinstance(raw, list) or len(raw) != len(missing):
            raise ValueError("Embedding count mismatch")
        normalized = [unit_vector(v) for v in raw]
        for text, vector in zip(missing, normalized):
            vectors[text] = vector
    if len({len(v) for v in vectors.values()}) != 1:
        raise ValueError("Embedding dimensions mismatch")
    # Only cache a completely valid batch; partial responses must not poison it.
    for text in missing:
        cache.put(namespace, text, vectors[text])
    target = vectors[texts[0]]
    return [max(-1.0, min(1.0, math.fsum(a*b for a,b in zip(target, vectors[text]))))
            for text in texts[1:]]
