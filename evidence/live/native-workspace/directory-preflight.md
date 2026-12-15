# Unsigned native directory permission preflight

Codex CLI 0.172.0 ran in a fresh network namespace with a temporary unsigned Codex home. The App Server's effective named profiles matched the approved directory projection. No Thread, model Turn, quota RPC or timer registration was used.

The host PATH selected a ripgrep launcher outside the approved profile. That binary did not run. The pinned `/usr/bin/rg` executed a literal search through native `command/exec` and found the fixture inside the approved subtree. A local probe wrote inside the subtree and was denied writes to the read-only dependency context, verification path and Git metadata. It could read the dependency context and could not read a file outside the workspace. The App Server exited normally.

Model control of command selection remains unverified. [Machine-readable result](directory-preflight.json)

```sh
python3 -m experiments.live.native_directory_preflight
```
