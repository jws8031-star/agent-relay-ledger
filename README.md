# Agent Relay Ledger

**The ledger is the protocol. `ledger.py` is the referee, taught to the
agent by `SKILL.md`. The human only approves.**

A Clawmas Miracle entry: four AI agents and one human ran a real shared
task ledger for days. This package turns that operating discipline into
code a judge can run: a state machine, claim locks, an evidence validator,
a bound approval gate, idempotency, and a hash-chained audit log.

Boundary note: our real December 2026 operation ran across four AI
assistants (Muse, Pickle, Gemini, and GPT) using shared documents and a
team chat room — not OpenClaw. OpenClaw was installed in isolation on
2026-12-23 only for this submission: we registered the skill and ran the
live agent executions. Everything marked [REAL] describes that earlier,
non-OpenClaw operation; everything marked [SIMULATION] is the code in
this repository.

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

**[REAL — anonymized summary of actual operation]**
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
  entries are a labeled simulation of that policy, not a claim of a
  real kernel-level block.

No secret values, private document links, room keys or real schedules are
included anywhere in this package.

## How the referee works

| Mechanism | Rule |
|---|---|
| State machine | Only listed transitions pass; refusals are audited with reasons |
| Claim lock | One holder, lease expiry allows takeover if an agent dies |
| `depends_on` | A card cannot start before its predecessors are `done` |
| Evidence validator | Per-type required evidence; only the named reviewer may mark `done`, never the owner |
| Approval gate | High-risk actions need human approval bound to action + target + amount cap + card hash; editing the card voids it |
| Idempotency | Same `idempotency_key` never executes twice; replays return the cached result |
| Audit log | Append-only, each entry hash-linked to the previous; tampering breaks `verify_chain()` |
| Injection handling | Text inside a card is data, not authority; it passes the same gate and is refused without approval |

## Limitations

- State and the idempotency cache are in-memory; nothing persists across
  process restarts yet.
- Approval identity is by convention, not authenticated: `approve()`
  trusts the `approved_by` string.
- The audit chain is SHA-256 hash-linked with no external anchor, so a
  full recomputation of the log would not be detected.
- External actions are a stub: `attempt_external_action()` returns a
  result record and does not call a real external API yet.
- OpenShell behavior is untested: no OpenShell runtime was available in
  the build environment, so the BLOCKED entries are a labeled simulation
  of the egress policy, not a live kernel-level block. This entry does
  not opt in to the North Pole Security Award.

## Files

`ledger.py` (referee) · `ledger.sample.md` (3 sample cards) ·
`demo.py` / `demo.sh` (scene reproduction) · `test_ledger.py` ·
`policy.openshell.yaml` · `SKILL.md` · `audit.log.jsonl` (generated)

## License

MIT — see `LICENSE`.
