"""Independent oracle from the technical design, Appendix A. Keep separate from the engine."""

from fractions import Fraction as F


def common_bounds(a, b, floor=F(0)):
    """a and b map a stratum to a pair of integers (events, eligible)."""
    if a.keys() != b.keys() or len(a) < 2:
        raise ValueError("incomplete coverage")
    keys = sorted(a)
    if not isinstance(floor, F) or not 0 <= floor <= F(1, len(keys)):
        raise ValueError("infeasible or inexact minimum")
    def rate(pair):
        e, n = pair
        if type(n) is not int or type(e) is not int or n <= 0 or not 0 <= e <= n:
            raise ValueError("invalid counts")
        return F(e, n)
    d = {s: rate(a[s]) - rate(b[s]) for s in keys}
    free = 1 - len(keys) * floor
    def endpoint(pick):
        winner = pick(keys, key=d.get)
        w = {s: floor + (free if s == winner else 0) for s in keys}
        gap = sum(w[s] * d[s] for s in keys)
        assert sum(w.values()) == 1 and min(w.values()) >= floor
        assert gap == floor * sum(d.values()) + free * d[winner]
        return gap, w
    return endpoint(min), endpoint(max)

if __name__ == "__main__":
    a = {"peak": (6, 10), "off": (81, 90)}
    b = {"peak": (63, 90), "off": (10, 10)}
    assert F(87, 100) > F(73, 100)
    lo, hi = common_bounds(a, b)
    assert lo[0] == hi[0] == F(-1, 10)
    b["off"] = (8, 10)
    lo, hi = common_bounds(a, b, F(1, 4))
    assert (lo[0], hi[0]) == (F(-1, 20), F(1, 20))
    print("Both reference cases passed")
