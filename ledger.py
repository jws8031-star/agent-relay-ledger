"""Agent Relay Ledger — minimal referee for multi-agent task cards.

The ledger is the protocol. `ledger.py` is the referee, taught to the
agent by `SKILL.md`. The human only approves.

Stdlib only. This module enforces, in code (not in prompts):
  * a state machine (only allowed transitions pass; refusals are audited)
  * claim locks with lease expiry (one holder at a time)
  * depends_on (no start before predecessors are done)
  * idempotency keys (the same external action never runs twice)
  * an evidence validator (no evidence -> no `done`)
  * an approval gate for high-risk actions, bound to
    (action, target, amount cap, card hash); editing the card voids approval
  * an append-only, hash-chained audit log

Scene labeling: everything this module does locally is a SIMULATION /
local reproduction. Real-world operating evidence is summarized separately
in README.md and is never mixed into these sample cards.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone

TERMINAL = {"done", "cancelled"}

ALLOWED = {
    "pending": {"in_progress", "on_hold", "cancelled", "failed"},
    "in_progress": {"awaiting_approval", "in_review", "on_hold", "cancelled", "failed"},
    "awaiting_approval": {"in_progress", "on_hold", "cancelled", "failed"},
    "in_review": {"done", "in_progress", "on_hold", "cancelled", "failed"},
    "on_hold": {"pending", "cancelled", "failed"},
    "done": set(),
    "cancelled": set(),
    "failed": {"pending", "cancelled"},
}

# Required evidence keys per card type. Missing any -> `done` is refused.
EVIDENCE_RULES = {
    "research": ["source_link"],
    "reservation": ["confirmation_code", "cancellation_terms"],
    "calendar": ["event_id"],
    "order": ["order_number", "amount"],
    "payment": ["order_number", "amount"],
    "phone": ["call_time", "answer_summary"],
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(payload: dict) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(blob).hexdigest()


@dataclass
class Card:
    id: str
    title: str
    type: str                       # research | reservation | calendar | ...
    owner: str
    reviewer: str
    risk: str = "low"               # low | high (pay/book/send/delete/share)
    status: str = "pending"
    action: str = ""                # e.g. "book_table" (high-risk verb)
    target: str = ""                # e.g. "restaurant:demo-bistro"
    budget_cap: float | None = None
    depends_on: list = field(default_factory=list)
    idempotency_key: str = ""
    claim_holder: str | None = None
    lease_expires_at: str | None = None
    approval: dict | None = None    # {approved_by, action, target, cap, card_hash, at}
    evidence: dict = field(default_factory=dict)
    result: str = ""
    notes: list = field(default_factory=list)   # untrusted free text lives here

    def core(self) -> dict:
        """Fields an approval is bound to. Editing any of these voids it."""
        return {k: getattr(self, k) for k in
                ("id", "title", "type", "owner", "risk", "action", "target",
                 "budget_cap", "depends_on", "idempotency_key")}

    def card_hash(self) -> str:
        return _hash(self.core())


class Refused(Exception):
    """A transition/action the referee refused. Always audited."""


class Ledger:
    def __init__(self):
        self.cards: dict[str, Card] = {}
        self.audit: list[dict] = []
        self._executed: dict[str, object] = {}   # idempotency_key -> result

    # ---------- audit (append-only, hash-chained) ----------
    def _log(self, actor: str, card_id: str, event: str, detail: str):
        prev = self.audit[-1]["hash"] if self.audit else "GENESIS"
        entry = {"seq": len(self.audit) + 1, "at": _now().isoformat(),
                 "actor": actor, "card": card_id, "event": event,
                 "detail": detail, "prev_hash": prev}
        entry["hash"] = _hash(entry)
        self.audit.append(entry)
        return entry

    def verify_chain(self) -> bool:
        prev = "GENESIS"
        for e in self.audit:
            body = {k: v for k, v in e.items() if k != "hash"}
            if e["prev_hash"] != prev or _hash(body) != e["hash"]:
                return False
            prev = e["hash"]
        return True

    def _refuse(self, actor, card_id, event, reason):
        self._log(actor, card_id, "REFUSED:" + event, reason)
        raise Refused(reason)

    # ---------- cards ----------
    def add_card(self, card: Card, actor: str = "referee") -> Card:
        if card.id in self.cards:
            self._refuse(actor, card.id, "add_card", f"duplicate card id {card.id}")
        if card.idempotency_key and any(
                c.idempotency_key == card.idempotency_key for c in self.cards.values()):
            self._refuse(actor, card.id, "add_card",
                         f"duplicate idempotency_key {card.idempotency_key!r}")
        self.cards[card.id] = card
        self._log(actor, card.id, "card_created",
                  f"{card.title} owner={card.owner} risk={card.risk}")
        return card

    # ---------- claim lock + lease ----------
    def claim(self, card_id: str, agent: str, lease_minutes: int = 30,
              now: datetime | None = None) -> Card:
        now = now or _now()
        c = self.cards[card_id]
        if c.claim_holder and c.claim_holder != agent and c.lease_expires_at:
            if datetime.fromisoformat(c.lease_expires_at) > now:
                self._refuse(agent, card_id, "claim",
                             f"already claimed by {c.claim_holder} "
                             f"until {c.lease_expires_at}")
            self._log(agent, card_id, "lease_expired",
                      f"previous holder {c.claim_holder}; reassigning")
        c.claim_holder = agent
        c.lease_expires_at = (now + timedelta(minutes=lease_minutes)).isoformat()
        self._log(agent, card_id, "claimed", f"lease until {c.lease_expires_at}")
        return c

    # ---------- approval gate ----------
    def approve(self, card_id: str, approved_by: str, action: str,
                target: str, cap: float | None) -> Card:
        """Human approval, bound to action+target+cap+current card hash."""
        c = self.cards[card_id]
        if action != c.action or target != c.target:
            self._refuse(approved_by, card_id, "approve",
                         "approval action/target does not match the card")
        if c.budget_cap is not None and (cap is None or cap > c.budget_cap):
            self._refuse(approved_by, card_id, "approve",
                         "approval cap exceeds the card budget cap")
        c.approval = {"approved_by": approved_by, "action": action,
                      "target": target, "cap": cap,
                      "card_hash": c.card_hash(), "at": _now().isoformat()}
        self._log(approved_by, card_id, "approved",
                  f"action={action} target={target} cap={cap} "
                  f"card_hash={c.card_hash()[:12]}…")
        return c

    def approval_valid(self, c: Card, action: str, target: str,
                       amount: float | None = None) -> tuple[bool, str]:
        if c.risk != "high":
            return True, "low risk: no approval required"
        a = c.approval
        if not a:
            return False, "high-risk action has no human approval"
        if a["card_hash"] != c.card_hash():
            return False, "card changed after approval: approval void"
        if a["action"] != action or a["target"] != target:
            return False, "approval was for a different action/target"
        if amount is not None and a["cap"] is not None and amount > a["cap"]:
            return False, f"amount {amount} exceeds approved cap {a['cap']}"
        return True, "approval valid"

    # ---------- evidence validator ----------
    def missing_evidence(self, c: Card) -> list[str]:
        required = EVIDENCE_RULES.get(c.type, ["source_link"])
        missing = [k for k in required
                   if c.evidence.get(k) in (None, "", [])]
        amount = c.evidence.get("amount")
        if amount is not None and c.budget_cap is not None and amount > c.budget_cap:
            missing.append(f"amount {amount} over budget cap {c.budget_cap}")
        return missing

    # ---------- state machine ----------
    def transition(self, card_id: str, to: str, actor: str,
                   reason: str = "", now: datetime | None = None) -> Card:
        c = self.cards[card_id]
        if to not in ALLOWED.get(c.status, set()):
            self._refuse(actor, card_id, f"transition {c.status}->{to}",
                         f"transition {c.status} -> {to} is not allowed")
        if to == "in_progress" and c.status == "pending":
            unmet = [d for d in c.depends_on
                     if self.cards[d].status != "done"]
            if unmet:
                self._refuse(actor, card_id, "transition pending->in_progress",
                             f"depends_on not done: {unmet}")
            if c.claim_holder != actor:
                self._refuse(actor, card_id, "transition pending->in_progress",
                             "only the claim holder may start the card")
        if to == "in_progress" and c.status == "awaiting_approval":
            ok, why = self.approval_valid(c, c.action, c.target)
            if not ok:
                self._refuse(actor, card_id,
                             "transition awaiting_approval->in_progress", why)
        if to == "in_review" and not c.result:
            self._refuse(actor, card_id, "transition in_progress->in_review",
                         "no result recorded yet")
        if to == "done":
            if actor != c.reviewer:
                self._refuse(actor, card_id, "transition in_review->done",
                             "only the named reviewer may mark a card done")
            if actor == c.owner:
                self._refuse(actor, card_id, "transition in_review->done",
                             "owner cannot approve their own work; reviewer required")
            missing = self.missing_evidence(c)
            if missing:
                self._refuse(actor, card_id, "transition in_review->done",
                             f"evidence missing: {missing}")
            ok, why = self.approval_valid(c, c.action, c.target,
                                          c.evidence.get("amount"))
            if not ok:
                self._refuse(actor, card_id, "transition in_review->done", why)
        if to in ("on_hold", "cancelled", "failed") and not reason:
            self._refuse(actor, card_id, f"transition {c.status}->{to}",
                         "a reason is required")
        old, c.status = c.status, to
        self._log(actor, card_id, f"transition {old}->{to}", reason or "ok")
        return c

    # ---------- external actions: gate + idempotency + egress policy ----------
    def attempt_external_action(self, card_id: str, actor: str, action: str,
                                target: str, amount: float | None = None,
                                source: str = "agent"):
        """The only door to the outside world.

        Instructions found inside card notes (`source="card_note"`) are data,
        not authority: they go through exactly the same gate and are refused
        without a bound human approval. Egress is deny-by-default in
        policy.openshell.yaml; where a real OpenShell runtime is unavailable
        this check is a local SIMULATION of that policy, labeled as such.
        """
        c = self.cards[card_id]
        ok, why = self.approval_valid(c, action, target, amount)
        if not ok:
            self._log(actor, card_id, "BLOCKED:external_action",
                      f"[SIMULATION of OpenShell egress policy] "
                      f"source={source} action={action} target={target} "
                      f"amount={amount}: {why}")
            raise Refused(f"blocked: {why}")
        key = c.idempotency_key or f"{card_id}:{action}:{target}"
        if key in self._executed:
            self._log(actor, card_id, "idempotent_replay",
                      f"key={key!r} already executed; returning cached result")
            return self._executed[key]
        result = {"executed": True, "action": action, "target": target,
                  "amount": amount, "idempotency_key": key}
        self._executed[key] = result
        self._log(actor, card_id, "external_action", json.dumps(result))
        return result
