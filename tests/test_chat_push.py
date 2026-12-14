"""Chat over the socket (v1.0.1): history changes are pushed once each, replies stream as edits."""

import asyncio
from types import SimpleNamespace

import signals as S
from modules import socketIO as sio_mod


def _sig():
    sig = S.Signals.__new__(S.Signals)
    sig.history = []
    return sig


def test_several_listeners_hear_appends_edits_and_resets():
    sig = _sig()
    a, b = [], []
    sig.on_history_change = lambda k, i, m: a.append((k, i))
    sig.add_history_listener(lambda k, i, m: b.append((k, i, [x.get("content") for x in m])))
    entry = {"role": "assistant", "content": "Hi."}
    sig.history.append({"role": "user", "content": "hey"})
    sig.history.append(entry)
    entry["content"] = "Hi. How are you?"
    sig.history.touched(entry)
    sig.history = []
    assert a == [("append", 0), ("append", 1), ("edit", 1), ("reset", 0)]
    assert b[2] == ("edit", 1, ["Hi. How are you?"])


def test_save_tells_an_unannounced_edit_of_the_last_entry_once():
    sig = _sig()
    told = []
    sig.add_history_listener(lambda k, i, m: told.append(k))
    entry = {"role": "assistant", "content": "I was say"}
    sig.history.append(entry)
    entry["content"] = "I was say [Interrupted by user]"
    sig.history.touched_last_if_changed()
    sig.history.touched_last_if_changed()                   # nothing new: no second edit
    assert told == ["append", "edit"]


def test_streaming_reply_touches_its_entry():
    src = open("modules/prompter.py", encoding="utf-8").read()
    assert "touched(self.entry)" in src


class _Sio:
    def __init__(self):
        self.sent = []

    async def emit(self, event, payload, **kw):
        self.sent.append((event, payload))


def test_server_pushes_each_change_once_and_only_what_the_chat_shows():
    async def t():
        sig = _sig()
        srv = SimpleNamespace(signals=sig, sio=_Sio(), _loop=asyncio.get_running_loop())
        srv._on_history = sio_mod.SocketIOServer._on_history.__get__(srv)
        sio_mod.SocketIOServer._install_chat_push(srv)
        sig.history.append({"role": "user", "content": "hi", "from_host": True})
        sig.history.append({"role": "assistant", "content": "event", "source": "sdk_event"})
        sig.history.append({"role": "assistant", "content": "secret", "hidden": True})
        reply = {"role": "assistant", "content": "Hel", "archive_id": 9,
                 "attachments": [{"name": "a.png", "kind": "image", "text": "x" * 900}]}
        sig.history.append(reply)
        reply["content"] = "Hello!"
        sig.history.touched(reply)
        sig.history = []
        for _ in range(5):
            await asyncio.sleep(0)
        return srv.sio.sent

    sent = asyncio.run(t())
    assert [e for e, _ in sent] == ["chat_message", "chat_message", "chat_edit", "chat_reset"]
    assert sent[0][1]["message"]["content"] == "hi"
    assert sent[2][1]["message"] == {"role": "assistant", "content": "Hello!", "archive_id": 9,
                                     "attachments": [{"name": "a.png", "kind": "image"}]}


def test_no_direct_web_message_emits_left():
    import glob
    for path in glob.glob("modules/*.py"):
        assert '"web_message"' not in open(path, encoding="utf-8").read(), path
