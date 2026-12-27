# CLI contract

Run `python3 check.py <fixture.json>` from the repository or pass the absolute path to `check.py`. Inputs are UTF-8 JSON objects up to 2 MiB. The [passing fixture](../examples/pass.json) and [finding fixture](../examples/finding.json) define the current project inputs. This is a pre-1.0 interface.

| Exit | JSON status | Meaning |
| --- | --- | --- |
| 0 | ok | No findings |
| 1 | findings | One or more observations need review |
| 2 | invalid_input | Input could not be evaluated |

The output contains a `findings` array. The negative fixture demonstrates `duplicate_applied`.

Map each source state to an array of complete target state names in `transitions`. State names and event IDs must be non-blank strings. The `deliveries` array may be empty. A single string in place of a target array yields exit 2.

Run `python3 scripts/benchmark.py` for 100 measured evaluator invocations against the checked-in negative fixture after one warm-up. Results are machine-specific. See R12 before comparing performance across systems.

## Receiver demo

`python3 receiver.py` runs a fixed local scenario. It accepts no payloads or URLs. The temporary database is removed at the end. To recheck the recorded delivery history with the existing evaluator, run these commands from the repository on a POSIX system.

```sh
report=$(mktemp)
python3 receiver.py > "$report"
python3 check.py "$report"
rm "$report"
```

| Attempts | Observed outcome in a passing run |
| --- | --- |
| 1 | An early shipment is rejected. The state remains `created`. |
| 2–4 | Payment commits. After reconnecting, retrying the same ID returns `duplicate`. Reusing it for shipment returns `id_conflict`. |
| 5–8 | Four workers retry the early shipment together. One applies it and three see a duplicate. |
| 9 | A late payment under a new ID is rejected. The final state remains `shipped`. |

The version 1 report includes the checker fields plus the requested `target` and `outcome` for each attempt. Only an applied effect has `accepted: true`. The demo checks the exact attempt sequence, the two stored `effects` and `final_state`. The generic checker validates only the history of accepted and rejected transitions.

The demo exits 0 for success, 1 for findings and 2 with `receiver_error` for a database, filesystem or synchronization failure. The restart test exits a writer process after commit without sending an acknowledgement and retries in another process. This demonstrates local transaction semantics for a single synthetic order. It does not establish delivery guarantees for an HTTP provider, external payment service or distributed database.
