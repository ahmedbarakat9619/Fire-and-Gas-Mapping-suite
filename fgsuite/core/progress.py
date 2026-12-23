"""How far a long calculation is, and stopping it. The one who starts it says where to: ``with to(report): work()``; the work itself
calls ``tell(per cent, words)`` or walks a list with ``steps``. Without a listener both do nothing."""
import threading
from contextlib import contextmanager

_here = threading.local()


class Stopped(Exception):
    """The engineer pressed Cancel."""


@contextmanager
def to(report):
    """``report(pct, msg)`` hears what the work in this thread tells; it raises ``Stopped`` to end it."""
    old = getattr(_here, "fn", None)
    _here.fn = report
    try:
        yield
    finally:
        _here.fn = old


def tell(pct, msg=""):
    fn = getattr(_here, "fn", None)
    if fn is not None:
        fn(pct, msg)


def steps(seq, a, b, msg="", every=200):
    """The items of ``seq``, telling the way from ``a`` to ``b`` per cent."""
    n = max(len(seq), 1)
    for i, q in enumerate(seq):
        if i % every == 0:
            tell(a + (b - a) * i / n, msg)
        yield q
