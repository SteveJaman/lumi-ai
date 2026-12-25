"""Taking an approval card back (modules/hitl_server.py): every UI hears about it, and a stop beats an answer."""
import asyncio
import concurrent.futures
import threading
import time

import pytest

from modules import hitl_server


class Client:
    """An Island connection; `slow` holds the request back as a bad connection would."""

    def __init__(self, slow=0.0):
        self.got, self.slow = [], slow

    async def send_json(self, payload):
        self.got.append(payload)
        if self.slow and payload["type"] == "approval_request":
            await asyncio.sleep(self.slow)


@pytest.fixture
def server(monkeypatch):
    s = hitl_server.HITLServer()
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    s._loop, s._runner = loop, object()                  # running, without opening a port
    s.web, s.seen, s.client = [], [], Client()
    s.add_approver(s.web.append, lambda: 1)
    s.add_observer(s.seen.append)
    s._clients.add(s.client)
    monkeypatch.setattr(hitl_server, "_server", s)
    yield s
    loop.call_soon_threadsafe(loop.stop)
    t.join(3)
    loop.close()


def until(what, s=3.0):
    end = time.monotonic() + s
    while not what() and time.monotonic() < end:
        time.sleep(0.002)
    assert what()


def ask(stop, timeout=30):
    return concurrent.futures.ThreadPoolExecutor(1).submit(
        hitl_server.ask_or_defer_threadsafe, "pc_control", "{}", timeout, stop=stop)


def types(got):
    return [p["type"] for p in got]


def test_a_stop_before_the_card_means_no_card(server):
    assert ask(lambda: True).result(3) is None
    time.sleep(0.05)
    assert server.client.got == server.web == server.seen == [] and not server._pending


def test_a_stop_takes_the_card_away_everywhere_at_once(server):
    stop = threading.Event()
    f = ask(stop.is_set)
    until(lambda: server.client.got and server.web)
    t = time.monotonic()
    stop.set()
    assert f.result(3) is None
    for got in (server.client.got, server.web, server.seen):
        until(lambda: types(got) == ["approval_request", "approval_expired"])
        assert got[0]["id"] == got[1]["id"]
    assert time.monotonic() - t < 0.25
    server.resolve_threadsafe(server.web[0]["id"], "approve")          # too late: nothing happens
    time.sleep(0.05)
    assert not server._pending and len(server.web) == 2


def test_a_stop_while_the_card_is_still_being_sent(server):
    server._clients.add(Client(slow=5))
    stop = threading.Event()
    f = ask(stop.is_set)
    until(lambda: server._pending)
    until(lambda: any(c.slow and c.got for c in server._clients))
    stop.set()
    assert f.result(3) is None
    for got in [server.seen, server.web] + [c.got for c in server._clients if c.slow]:
        until(lambda: types(got)[-1:] == ["approval_expired"])
    assert not server._pending


def test_cancelling_an_agents_question_takes_its_card_away_too(server):
    f = asyncio.run_coroutine_threadsafe(server.request_approval("send_email", "hi", 30), server._loop)
    until(lambda: server.web)
    f.cancel()
    until(lambda: types(server.web) == types(server.client.got) == ["approval_request", "approval_expired"])


def test_yes_and_stop_at_the_same_moment(server):
    """Real threads, the real loop: a yes sent after the stop never counts, and no card stays up."""
    yes = no = 0
    for i in range(200):
        server.web.clear()
        server.client.got.clear()
        stop, gate, at = threading.Event(), threading.Barrier(2), {}
        f = ask(stop.is_set)
        until(lambda: server.web and server.client.got)
        req = server.web[0]["id"]

        def approve():
            gate.wait()
            for _ in range(i % 7 * 40):                       # a hair later each time
                pass
            at["yes"] = time.perf_counter()
            server.resolve_threadsafe(req, "approve")
        t = threading.Thread(target=approve)
        t.start()
        gate.wait()
        for _ in range(i % 5 * 60):
            pass
        stop.set()
        at["stop"] = time.perf_counter()
        t.join()
        answer = f.result(3)
        assert answer is None or at["yes"] < at["stop"]
        yes, no = yes + (answer == "approve"), no + (answer is None)
        until(lambda: len(server.web) == len(server.client.got) == 2 and not server._pending)
    assert yes + no == 200 and no


def test_an_answer_that_lost_to_the_stop_is_shown_as_expired(server):
    stop = threading.Event()

    async def both():
        t = asyncio.ensure_future(server.ask_or_defer("pc_control", "{}", 30, stop=stop.is_set))
        while not server.client.got:
            await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        server._handle_approval({"id": server.client.got[0]["id"], "decision": "approve"})
        stop.set()                                            # before the loop came back to the question
        return await t
    assert asyncio.run_coroutine_threadsafe(both(), server._loop).result(3) is None
    assert types(server.client.got) == types(server.web) == ["approval_request", "approval_expired"]


def test_an_answer_together_with_a_cancel_does_not_swallow_the_cancel(server):
    async def both():
        t = asyncio.ensure_future(server.ask_or_defer("claude:Bash", "{}", 30))
        while not server.client.got:
            await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        server._handle_approval({"id": server.client.got[0]["id"], "decision": "approve"})
        t.cancel()
        try:
            return await t
        except asyncio.CancelledError:
            return "cancelled"
    assert asyncio.run_coroutine_threadsafe(both(), server._loop).result(3) == "cancelled"
    assert types(server.web)[-1] == "approval_expired"


def test_no_answer_is_still_no(server):
    assert ask(lambda: False, timeout=0.1).result(3) is None
    until(lambda: types(server.web) == ["approval_request", "approval_expired"])
    f = ask(lambda: False)
    until(lambda: len(server.web) == 3)
    server.resolve_threadsafe(server.web[2]["id"], "approve")
    assert f.result(3) == "approve"
    until(lambda: server.web[-1]["type"] == "approval_resolved")
