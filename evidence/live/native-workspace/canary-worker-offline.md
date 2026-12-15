# Offline Canary Worker handoff

The protocol fixture approves the exact booked read, processes the Advisory in the existing read path, and launches the existing Canary execution lane in a separate Python process using the task ID, generation and original booked revision. The Worker reopens the persistent task and Shadow state. Only the test subprocess substitutes the App Server transport and patches the live activation gate.

| Case | Result |
| --- | --- |
| Shipped Worker and otherwise valid handoff | Disabled, before database or transport access |
| Booked read unfinished, wrong booked revision, or Advisory older than 60 seconds | Blocked before opening the fake App Server |
| Fresh correlated Advisory and matching approval | Exact Thread resumed, one mock Turn submitted, independent test run once, completion persisted |
| Advisory reaches 61 seconds after reservation and before submission | Reservation consumed, zero Turns sent, later replay blocked |
| Independent completion check fails | One mock Turn submitted, no completion recorded, later replay blocked |
| Same successful handoff replayed | No transport opened |

The earlier fixture checks for expiry of the separate approval, explicit or unresolved provider denial, response loss, cancellation and read-lease separation continue to run. The handoff adds no live scheduling and makes zero authenticated model or quota requests. Natural-limit recovery, actual reset behavior and live Canary remain open. [Prior foreground run](first-integrated.md) · [Scheduled Advisory evidence](../scheduled-quota/advisory-retry.md)

To reproduce locally:

```sh
python3 -m unittest discover -s tests -p test_native_workspace.py
```
