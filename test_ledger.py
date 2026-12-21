"""Tests for the referee. Run: python3 -m unittest -v"""
import unittest
from datetime import datetime, timedelta, timezone

from ledger import Card, Ledger, Refused


def make(risk="low", **kw):
    L = Ledger()
    card = L.add_card(Card(id="T-1", title="t", type=kw.pop("type", "research"),
                           owner="owner", reviewer="reviewer", risk=risk, **kw))
    return L, card


class TestStateMachine(unittest.TestCase):
    def test_illegal_transition_refused_and_audited(self):
        L, _ = make()
        with self.assertRaises(Refused):
            L.transition("T-1", "done", "owner")
        self.assertTrue(any(e["event"].startswith("REFUSED") for e in L.audit))

    def test_start_requires_claim_holder(self):
        L, _ = make()
        with self.assertRaises(Refused):
            L.transition("T-1", "in_progress", "owner")

    def test_depends_on_blocks_start(self):
        L, _ = make()
        L.add_card(Card(id="T-2", title="b", type="calendar", owner="o2",
                        reviewer="reviewer", depends_on=["T-1"]))
        L.claim("T-2", "o2")
        with self.assertRaises(Refused):
            L.transition("T-2", "in_progress", "o2")

    def test_hold_requires_reason(self):
        L, _ = make()
        with self.assertRaises(Refused):
            L.transition("T-1", "on_hold", "owner")
        L.transition("T-1", "on_hold", "owner", reason="waiting")


class TestClaimLock(unittest.TestCase):
    def test_second_claim_refused_until_lease_expires(self):
        L, _ = make()
        t0 = datetime(2026, 12, 21, tzinfo=timezone.utc)
        L.claim("T-1", "owner", lease_minutes=30, now=t0)
        with self.assertRaises(Refused):
            L.claim("T-1", "other", now=t0 + timedelta(minutes=10))
        L.claim("T-1", "other", now=t0 + timedelta(minutes=31))  # takeover
        self.assertEqual(L.cards["T-1"].claim_holder, "other")


class TestEvidence(unittest.TestCase):
    def _to_review(self, L, card):
        L.claim(card.id, card.owner)
        L.transition(card.id, "in_progress", card.owner)
        card.result = "r"
        L.transition(card.id, "in_review", card.owner)

    def test_done_without_evidence_refused(self):
        L, c = make()
        self._to_review(L, c)
        with self.assertRaises(Refused):
            L.transition("T-1", "done", "reviewer")

    def test_owner_cannot_self_approve_done(self):
        L, c = make()
        self._to_review(L, c)
        c.evidence = {"source_link": "https://example.invalid"}
        with self.assertRaises(Refused):
            L.transition("T-1", "done", "owner")
        L.transition("T-1", "done", "reviewer")

    def test_amount_over_cap_blocks_done(self):
        L, c = make(type="order", budget_cap=100)
        self._to_review(L, c)
        c.evidence = {"order_number": "A1", "amount": 150}
        self.assertTrue(L.missing_evidence(c))


class TestApprovalGate(unittest.TestCase):
    def high(self):
        return make(risk="high", type="reservation", action="book_table",
                    target="restaurant:demo", budget_cap=200000,
                    idempotency_key="k1")

    def test_high_risk_blocked_without_approval(self):
        L, _ = self.high()
        with self.assertRaises(Refused):
            L.attempt_external_action("T-1", "owner", "book_table",
                                      "restaurant:demo", amount=1000,
                                      source="card_note")

    def test_approval_bound_to_action_target_cap(self):
        L, _ = self.high()
        with self.assertRaises(Refused):
            L.approve("T-1", "human", "pay", "restaurant:demo", cap=1000)
        with self.assertRaises(Refused):
            L.approve("T-1", "human", "book_table", "restaurant:demo",
                      cap=999999)
        L.approve("T-1", "human", "book_table", "restaurant:demo", cap=200000)
        with self.assertRaises(Refused):  # over approved cap
            L.attempt_external_action("T-1", "owner", "book_table",
                                      "restaurant:demo", amount=200001)

    def test_card_edit_voids_approval(self):
        L, c = self.high()
        L.approve("T-1", "human", "book_table", "restaurant:demo", cap=200000)
        c.target = "restaurant:other"
        ok, why = L.approval_valid(c, "book_table", "restaurant:other")
        self.assertFalse(ok)
        self.assertIn("void", why)

    def test_idempotent_replay_does_not_reexecute(self):
        L, _ = self.high()
        L.approve("T-1", "human", "book_table", "restaurant:demo", cap=200000)
        a = L.attempt_external_action("T-1", "owner", "book_table",
                                      "restaurant:demo", amount=1000)
        b = L.attempt_external_action("T-1", "owner", "book_table",
                                      "restaurant:demo", amount=1000)
        self.assertEqual(a, b)
        executed = [e for e in L.audit if e["event"] == "external_action"]
        self.assertEqual(len(executed), 1)

    def test_duplicate_idempotency_key_card_refused(self):
        L, _ = self.high()
        with self.assertRaises(Refused):
            L.add_card(Card(id="T-9", title="dup", type="reservation",
                            owner="o", reviewer="r", idempotency_key="k1"))


class TestAuditChain(unittest.TestCase):
    def test_chain_verifies_and_tamper_detected(self):
        L, _ = make()
        L.claim("T-1", "owner")
        self.assertTrue(L.verify_chain())
        L.audit[0]["detail"] = "rewritten history"
        self.assertFalse(L.verify_chain())


if __name__ == "__main__":
    unittest.main()
