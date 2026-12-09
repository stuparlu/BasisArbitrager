"""The engine's memory store: one façade, parts underneath (docs/memory-plan.md step 1). The grep rule is tested here too:
nothing outside `engine/memory/` may import a part — the rest of the backend talks to `memory`."""
import ast
from pathlib import Path

from backend.engine import memory
from backend.engine.memory import BAMemoryStore
from backend.engine.monitoring.evaluation import BAEvaluationBoard

ROOT = Path(__file__).resolve().parents[2] / "backend"
PARTS = {"BAMemoryPart", "BAOpportunityMemory", "BAQuoteMemory", "BABookMemory", "BAMarketMemory", "BAMemoryStore"}


def test_no_module_outside_the_package_imports_a_memory_part():
    offenders = []
    for p in ROOT.rglob("*.py"):
        if "__pycache__" in p.parts or p.parts[-3:-1] == ("engine", "memory"): continue
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.ImportFrom) and any(a.name in PARTS for a in node.names):
                if "engine.memory" in (node.module or "") or node.level and p.parts[-3:-1] == ("engine", "memory"):
                    offenders.append(f"{p.relative_to(ROOT)}: {node.module}")
            if isinstance(node, ast.Import) and any("engine.memory." in a.name for a in node.names):
                offenders.append(f"{p.relative_to(ROOT)}: {ast.unparse(node)}")
    assert not offenders, offenders


def test_the_facade_is_one_store_and_clear_empties_every_part():
    assert isinstance(memory, BAMemoryStore)
    memory.set_opportunities([1, 2]); memory.put_book(7, dict(bids=[[1.0, 2.0]], asks=[[3.0, 4.0]], ts=1000))
    memory.sync_markets([dict(id=7, exchange="bybit", pair_id=1)]); memory.quote_ok(7, 5000)
    assert memory.opportunities() == (1, 2) and memory.status()["opportunities"] == 2
    memory.clear()
    assert memory.opportunities() == () and memory.book(7) is None and memory.market(7) is None and memory.board.edges() == []


def test_the_board_is_the_one_instance_behind_the_facade():
    assert isinstance(memory.board, BAEvaluationBoard) and memory.board is memory.board
    memory.put_edges("bybit", 1, [])
    assert memory.board.get("bybit", 1) == []


def test_a_book_is_dropped_for_a_market_nobody_watches_or_views():
    memory.put_book(11, dict(bids=[[1.0, 1.0]], asks=[[2.0, 1.0]], ts=1000))
    memory.keep_books([12]); assert memory.book(11) is None                                     # not watched, not wanted: gone


def test_the_state_counts_the_watched_and_the_stale_books():
    now = 10_000_000
    memory.want_book(21, 5, now + 60_000); memory.want_book(22, 5, now + 60_000)
    memory.put_book(21, dict(bids=[[1.0, 1.0]], asks=[[2.0, 1.0]], ts=now - 5_000))           # fresh
    status = memory.status(now, interval_ms=5_000)
    assert status["books"] == 1 and status["books_watched"] == 2 and status["books_stale"] == 1   # 22 has no book yet
    memory.put_book(22, dict(bids=[[1.0, 1.0]], asks=[[2.0, 1.0]], ts=now - 60_000))           # far too old
    assert memory.status(now, interval_ms=5_000)["books_stale"] == 1


def test_books_keep_the_full_ladder_and_cut_it_for_a_shallow_reader():
    ladder = dict(bids=[[1.0, 1.0], [0.9, 2.0], [0.8, 3.0]], asks=[[1.1, 1.0], [1.2, 2.0]], ts=1000)
    memory.put_book(9, ladder)
    assert memory.book(9)["bids"] == ladder["bids"] and len(memory.book(9, 2)["bids"]) == 2 and len(memory.book(9, 1)["asks"]) == 1
    memory.drop_book(9); assert memory.book(9) is None


def test_market_records_carry_the_quote_age_the_error_and_are_dropped_with_the_watchlist():
    memory.sync_markets([dict(id=1, exchange="bybit", pair_id=1), dict(id=2, exchange="bybit", pair_id=1)])
    memory.quote_ok(1, 5000); memory.fail(2, "ConnectionError: timeout"); memory.book_ok(1, 6000)
    assert memory.last_quote_ms(1) == 5000 and memory.last_quote_ms(2) == 0
    assert memory.errors() == {2: "ConnectionError: timeout"} and memory.market(1)["last_book_ms"] == 6000
    memory.sync_markets([dict(id=1, exchange="bybit", pair_id=1)]); assert memory.market(2) is None
    assert memory.status()["markets"] == 1 and memory.status()["never_fetched"] == 0
