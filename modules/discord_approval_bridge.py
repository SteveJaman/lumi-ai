"""
Connects the Discord approval buttons (modules/discord_approvals.py) to Lumi's approval cards
(modules/hitl_server.py), so one decision clears both places.

Flow:
  HITL asks (approval_request)  -> the owner gets a DM with Approve / Deny / Cancel
  Discord button tapped         -> the same decision goes to the HITL card (resolve_threadsafe)
  Island / web answers first    -> HITL broadcasts approval_resolved -> the DM is edited to "Approved."
  nobody answers                -> HITL times out (approval_expired) -> the DM says "Expired."
  any denial or cancel          -> a lesson is written (modules/lessons_memory.py)

Switch: LUMI_DISCORD_APPROVALS=0 turns the bridge off. It also stays off without an owner id, so
nothing is sent to anyone else. The owner check itself lives in discord_approvals.ApprovalBook.
"""

from __future__ import annotations

import asyncio
import os
from typing import Callable, Dict, Optional

from modules import discord_approvals as da
from modules import lessons_memory
from modules import standing_rules as sr

ENV_SWITCH = "LUMI_DISCORD_APPROVALS"
PREVIEW_MAX = 600


def enabled(owner: str) -> bool:
    return bool(owner) and os.getenv(ENV_SWITCH, "1").strip() != "0"


class Bridge:
    def __init__(self, owner: str, post: Callable[[str, str], None], resolve_hitl: Callable[[str, str], None],
                 edit: Optional[Callable[[str, str], None]] = None, book: Optional[da.ApprovalBook] = None,
                 lesson: Callable[[str, str], None] = None):
        self.book = book or da.ApprovalBook(owner=owner)
        self._post = post
        self._resolve_hitl = resolve_hitl
        self._edit = edit or (lambda aid, text: None)
        self._lesson = lesson or (lambda kind, task: lessons_memory.record_event(kind, task))
        self.tools: Dict[str, str] = {}
        self.book.on_resolved(self._on_resolved)

    # ---- HITL side (called from the approval server's loop) ----

    def on_hitl(self, payload: dict) -> None:
        kind = payload.get("type")
        aid = payload.get("id")
        if not aid:
            return
        if kind == "approval_request":
            tool = str(payload.get("tool") or "an action")
            preview = " ".join(str(payload.get("preview") or "").split())[:PREVIEW_MAX]
            try:
                self.book.request(str(aid), preview, sr.ASK_ON_SCREEN)
            except ValueError:
                return
            self.tools[str(aid)] = tool
            self._post(str(aid), f"Lumi wants to run `{tool}`:\n{preview}\nApprove, Deny or Cancel below.")
        elif kind == "approval_resolved":
            decision = payload.get("decision")
            self.book.decide(str(aid), "approve" if decision == "approve" else "deny", "island")
        elif kind == "approval_expired":
            self.book.expire_one(str(aid))

    # ---- Discord side: every resolution, from any place ----

    def _on_resolved(self, req: da.Request) -> None:
        tool = self.tools.get(req.action_id, "an action")
        if req.decided_by.startswith("discord:"):
            # the Discord tap is the answer: send it to the card that is waiting for it
            self._resolve_hitl(req.action_id, "approve" if req.decision == "approve" else "decline")
        if req.decision in ("deny", "cancel"):
            try:
                self._lesson("deny", f"use {tool}")
            except Exception as e:
                print(f"[approvals] could not record the denial: {e}")
        words = {"approve": "Approved", "deny": "Denied", "cancel": "Cancelled"}
        if req.auto:
            text = f"Expired: `{tool}` was not answered in time, so it was denied."
        else:
            who = "from Discord" if req.decided_by.startswith("discord:") else "in Lumi"
            text = f"{words.get(req.decision, 'Done')} {who}: `{tool}`."
        self._edit(req.action_id, text)


def attach(bot, owner: str) -> Optional[Bridge]:
    """Wire the bridge to a running discord.py bot and the approval server. None when off."""
    if not enabled(owner):
        return None
    from modules import hitl_server
    loop = bot.loop
    messages: Dict[str, object] = {}

    async def _dm(action_id: str, text: str):
        user = await bot.fetch_user(int(owner))
        dm = await user.create_dm()
        view = da.make_view(bridge.book, action_id)
        return await dm.send(text, view=view)

    def _post(action_id: str, text: str) -> None:
        fut = asyncio.run_coroutine_threadsafe(_dm(action_id, text), loop)
        fut.add_done_callback(lambda f: messages.__setitem__(action_id, f.result()) if not f.exception() else None)

    def _edit(action_id: str, text: str) -> None:
        msg = messages.pop(action_id, None)
        if msg is None:
            return
        asyncio.run_coroutine_threadsafe(msg.edit(content=text, view=None), loop)

    bridge = Bridge(owner, _post, hitl_server.resolve_threadsafe, edit=_edit)
    hitl_server.add_observer(bridge.on_hitl)
    return bridge
