"""Test helper: the mocked models write no `evidence`, so it is filled in from the note unless a test sets it."""

import inspect

import pytest

from mvp.logic import advisor, rules


@pytest.fixture(autouse=True)
def _auto_evidence(monkeypatch):
    real = advisor.make_plan
    sig = inspect.signature(real)

    def make_plan(*a, **kw):
        bound = sig.bind(*a, **kw)
        bound.apply_defaults()
        inner = bound.arguments.get("caller") or advisor.call_model
        if callable(inner):
            def wrapped(n, t, c):
                return rules.add_missing_evidence(n, inner(n, t, c))
            bound.arguments["caller"] = wrapped
        return real(*bound.args, **bound.kwargs)

    monkeypatch.setattr(advisor, "make_plan", make_plan)
