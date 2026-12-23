"""Numba makes the sampler fast. Where it has no build (older Intel Macs) the same code runs as plain Python: the app and
its stored results work normally, and only recomputing the dispatch is slow."""

try:
    from numba import njit
except ImportError:

    def njit(*args, **_):
        return args[0] if args and callable(args[0]) else (lambda f: f)
