import pytest
from src.coach_budget import ToolBudget, BudgetExceeded, QueryRejected
from src.coach_extensions import Extensions


def test_repeat_normalizes_key_order():
    b = ToolBudget(max_repeats=1)
    b.before('search', {'a': 1, 'b': 2})
    with pytest.raises(QueryRejected, match='repeat_query'):
        b.before('search', {'b': 2, 'a': 1})
    assert b.calls == 2 and not b.stop.is_set()


def test_empty_reset_and_limit():
    b = ToolBudget(max_empty=2)
    b.after({'items': []})
    b.after({'items': [1]})
    assert b.empty == 0
    b.after({'items': []})
    b.after({'status': 'no_match'})
    b.before('another_source', {})
    assert b.guidance()['state']=='change_strategy' and not b.stop.is_set()


def test_bytes_preserve_complete_result():
    b = ToolBudget(max_bytes=1)
    result = {'items': ['中文']}
    b.after(result)
    assert result == {'items': ['中文']}
    with pytest.raises(BudgetExceeded, match='result_size_limit'):
        b.before('search', {})


def test_extensions_are_explicitly_unavailable():
    assert all(not v['available'] for v in Extensions().capabilities().values())
