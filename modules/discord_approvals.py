"""
Approvals from Discord (Phase 3): Approve / Deny / Cancel for a pending ASK_ON_SCREEN or
USER_TAKEOVER action, from the phone, mirrored to Lumi Island.

Rules this module enforces (they are the point of it):
  - only the owner decides: a button press counts only when its Discord user id equals
    OWNER_DISCORD_ID (DISCORD_OWNER_ID is the name the bot already reads); anyone else is
    told it's not theirs and nothing changes
  - a request expires after its TTL and is auto-denied; a late tap gets "expired"
  - one decision per request: the first decision wins, from either place
  - spoken "yes" is never a decision: only the sources "discord" and "island" are accepted
  - only gated tiers can be requested (AUTO_ALLOW and PREAPPROVED_RULE never need a button)

Nothing here is registered with the live bot. `make_view()` builds the buttons for the
bot to send once that wiring is approved (see docs/history/autonomy-phases-3-5.md).
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from modules import standing_rules as sr

DEFAULT_TTL_S = 300.0
DECISIONS = ("approve", "deny", "cancel")
SOURCES = ("discord", "island")
GATED_TIERS = (sr.ASK_ON_SCREEN, sr.USER_TAKEOVER)


def owner_id() -> str:
    """OWNER_DISCORD_ID from the environment (or .env, already loaded by constants)."""
    return os.getenv("OWNER_DISCORD_ID", "").strip() or os.getenv("DISCORD_OWNER_ID", "").strip()


@dataclass
class Request:
    action_id: str
    summary: str
    tier: str
    expires_at: float
    decision: Optional[str] = None
    decided_by: str = ""                 # "discord:<user id>" or "island"
    auto: bool = False                   # True when the TTL decided it (a deny)


class ApprovalBook:
    def __init__(self, owner: Optional[str] = None, ttl_s: float = DEFAULT_TTL_S,
                 clock: Callable[[], float] = time.time):
        self.owner = str(owner if owner is not None else owner_id())
        self.ttl_s = float(ttl_s)
        self.clock = clock
        self._items: Dict[str, Request] = {}
        self._listeners: List[Callable[[Request], None]] = []
        self._lock = threading.Lock()

    def on_resolved(self, fn: Callable[[Request], None]) -> None:
        """Called once per resolution (Island mirror, Discord message edit)."""
        self._listeners.append(fn)

    def request(self, action_id: str, summary: str, tier: str) -> Request:
        if tier not in GATED_TIERS:
            raise ValueError("only ASK_ON_SCREEN and USER_TAKEOVER actions need an approval")
        with self._lock:
            req = Request(action_id=str(action_id), summary=" ".join(str(summary).split())[:300], tier=tier,
                          expires_at=self.clock() + self.ttl_s)
            self._items[req.action_id] = req
            return req

    def _expire_locked(self) -> List[Request]:
        now = self.clock()
        out = []
        for req in self._items.values():
            if req.decision is None and now >= req.expires_at:
                req.decision, req.decided_by, req.auto = "deny", "timeout", True
                out.append(req)
        return out

    def expire(self) -> List[Request]:
        """Auto-deny the requests past their TTL. Returns the ones that were denied now."""
        with self._lock:
            expired = self._expire_locked()
        for req in expired:
            self._notify(req)
        return expired

    def expire_one(self, action_id: str) -> bool:
        """The approval server timed this request out: close it as denied (timeout). Returns whether it was open."""
        with self._lock:
            req = self._items.get(str(action_id))
            if req is None or req.decision is not None:
                return False
            req.decision, req.decided_by, req.auto = "deny", "timeout", True
        self._notify(req)
        return True

    def decide(self, action_id: str, decision: str, source: str, user_id: str = "") -> tuple:
        """(ok, reason). The one place a decision is accepted."""
        if decision not in DECISIONS:
            return False, "unknown decision"
        if source not in SOURCES:
            return False, "only a button press here or in Island can decide this"
        if source == "discord" and (not self.owner or str(user_id) != self.owner):
            return False, "only the owner can decide this"
        with self._lock:
            self._expire_locked()
            req = self._items.get(str(action_id))
            if req is None:
                return False, "no such request"
            if req.decision is not None:
                return False, f"already {req.decision}" + (" (timed out)" if req.auto else "")
            req.decision = decision
            req.decided_by = f"discord:{user_id}" if source == "discord" else "island"
        self._notify(req)
        return True, "ok"

    def pending(self) -> List[Request]:
        with self._lock:
            self._expire_locked()
            return [r for r in self._items.values() if r.decision is None]

    def _notify(self, req: Request) -> None:
        for fn in list(self._listeners):
            try:
                fn(req)
            except Exception as e:                # a broken mirror never blocks the decision
                print(f"[approvals] listener failed: {e}")


def make_view(book: ApprovalBook, action_id: str):
    """discord.ui.View with Approve / Deny / Cancel for one request. Built lazily so the
    module imports without discord.py. Every button checks the owner before it acts."""
    import discord

    class _Approval(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=book.ttl_s)

        async def _answer(self, interaction, decision: str):
            uid = str(interaction.user.id)
            ok, reason = book.decide(action_id, decision, "discord", uid)
            if not ok:
                await interaction.response.send_message(reason.capitalize() + ".", ephemeral=True)
                return
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(content=f"{decision.capitalize()}d.", view=self)

        @discord.ui.button(label="Approve", style=discord.ButtonStyle.success)
        async def approve(self, interaction, _button):
            await self._answer(interaction, "approve")

        @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger)
        async def deny(self, interaction, _button):
            await self._answer(interaction, "deny")

        @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
        async def cancel(self, interaction, _button):
            await self._answer(interaction, "cancel")

    return _Approval()
