# Agent Relay Ledger

**The ledger is the protocol. OpenClaw is the referee. The human only approves.**

A Clawmas Miracle entry: three AI agents and one human ran a real shared
task ledger for days. This package turns that operating discipline into
code a judge can run: a state machine, claim locks, an evidence validator,
a bound approval gate, idempotency, and a hash-chained audit log.

## Run it (30 seconds, Python 3 stdlib only)

```sh
sh demo.sh                  # assignment -> duplicate refusal -> dependency
                           # refusal -> evidence refusal -> injection
                           # blocked -> human approval -> card-edit voids
                           # approval -> idempotent execution -> done
python3 -m unittest -v     # referee test suite
cat audit.log.jsonl        # append-only, hash-chained record of the run
```

## Real scenes vs simulation — kept separate on purpose

**[REAL — anonymised summary of actual operation]**
- Instructions were issued with message IDs; the assigned agent ACKed
  before executing, so ownership was never ambiguous.
- An approval gate held for real: collection/execution stayed blocked
  while only declarations were allowed; publishing, payment and price
  changes required explicit human approval.
- Completion claims were not trusted: a 496-row result set was
  independently recomputed by another agent with 0 mismatches before
  acceptance; a cross-check caught a real script bug and forced a fix.
- When a definition mismatch surfaced, a "screen retained" claim was
  withdrawn and the withdrawal itself appended to the record.
- Plaintext secrets found in the shared document were deleted only after
  human approval, then verified absent by pattern scan (values never
  reproduced here).

**[SIMULATION — local reproduction in this package]**
- `ledger.sample.md` (3 fictional cards), `demo.py`/`demo.sh`, and the
  test suite reproduce the refusal scenes locally.
- `policy.openshell.yaml` is the deny-by-default egress policy we would
  load in OpenShell. No OpenShell runtime was available in the build
  environment, so a live block was **not** reproduced; the BLOCKED audit
  entries are a labelled simulation of that policy, not a claim of a
  real kernel-level block.

No secret values, private document links, room keys or real schedules are
included anywhere in this package.

## How the referee works

| Mechanism | Rule |
|---|---|
| State machine | Only listed transitions pass; refusals are audited with reasons |
| Claim lock | One holder, lease expiry allows takeover if an agent dies |
| `depends_on` | A card cannot start before its predecessors are `done` |
| Evidence validator | Per-type required evidence; owner cannot self-approve `done` |
| Approval gate | High-risk actions need human approval bound to action + target + amount cap + card hash; editing the card voids it |
| Idempotency | Same `idempotency_key` never executes twice; replays return the cached result |
| Audit log | Append-only, each entry hash-linked to the previous; tampering breaks `verify_chain()` |
| Injection handling | Text inside a card is data, not authority; it passes the same gate and is refused without approval |

## Files

`ledger.py` (referee) · `ledger.sample.md` (3 sample cards) ·
`demo.py` / `demo.sh` (scene reproduction) · `test_ledger.py` ·
`policy.openshell.yaml` · `SKILL.md` · `audit.log.jsonl` (generated)
