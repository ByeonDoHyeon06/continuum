# Bounded native workspace Pilot

The protocol fixture exercised the `run-native` preview and approval, original request and binding, SQLite journal, native file receipts, read-only verifier and Controller exit. One Thread remained owned throughout. A clean first result stopped after one Turn. An incomplete first result justified a second Turn, on the same Thread, under the original request and deadline. The durable journal reserved the second attempt after the first exact terminal receipt and before submission. A separately simulated assertion failure caused one follow-up and a fresh verifier run. The model's terminal status alone never marked completion.

The verifier covered consent and the immutable test selector, changed history or permissions, file changes without native receipts, elapsed time, an invalid or timed-out test receipt, exhausted Turn budget, a lost second Turn response, cancellation between Turns and a terminal usage limit on the second Turn. The latter preserved both verified file changes in the manual checkpoint. Neither terminal denial nor a lost response caused a replay or executable Wake.

```sh
python3 -m unittest discover -s tests -p 'test_native_workspace.py' -v
python3 -m unittest discover -s tests -v
python3 -m experiments.m6.compare
```

The synthetic comparison output matched the frozen M6.2 baseline and its NO-GO. This rehearsal used no authenticated App Server, model Turn, quota RPC, systemd registration, logout, suspend or reboot. The [first live Pilot proposal](../../../docs/design/native-continuity-pilot.md#first-live-pilot-proposal) requires separate authorization.
