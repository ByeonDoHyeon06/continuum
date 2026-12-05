# M5.6 — Offline packaging and setup diagnostics

Status: M5.6 verified (345/345 on two CI runs), PR #24 merged; integration review corrections pending CI. No live installation, provider invocation, scheduler, release tag or version support claim.

## Portable bundle

Python 3.11+ provisional runtime floor (M0 decision, not a verified compatibility claim) (actual CI runtime evidence separately recorded), local trusted checkout, Git needed for workspace capture tests. No external Python dependency for packaging. From the reviewed repository root:

    python3 -m continuum package --provider codex --output continuum-codex.zip
    python3 -m continuum bundle-status --provider codex --bundle continuum-codex.zip
    python3 -m continuum setup-status --provider codex --cli-version 1.2.3

Replace the illustrative version with the version you obtained independently; omit it if unknown. The status command never invokes provider executables, reads authentication files, inspects environment variables or makes network requests. It validates the supplied version syntax, not provider compatibility. Other commands accept claude-code and gemini-cli. All three share the same portable SKILL.md and offline core, with a target-labeled manifest. Source inventory is explicit; no arbitrary untracked artifacts, credentials, Git history, caches or database content. Package only a trusted, reviewed checkout with no concurrent writers; symlink paths and oversized inputs are rejected, output never overwritten. Deterministic ZIP bytes use a fixed timestamp and uncompressed entries. Bundle status compares exact member inventory and hashes without extraction. Embedded hashes do not authenticate origin; review source and compare a separately trusted archive digest before manual extraction. No installer, automatic update or configuration mutation.

## Manual install/uninstall (documented paths, not verified host installation)

| Target | User skill parent | Project skill parent | Host verification |
| --- | --- | --- | --- |
| Codex | ~/.agents/skills | .agents/skills | Unknown |
| Claude Code | ~/.claude/skills | .claude/skills | Unknown |
| Gemini CLI | ~/.gemini/skills | .gemini/skills | Unknown |

Sources: [Codex skills](https://learn.chatgpt.com/docs/build-skills), [Claude Code skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview), [Gemini CLI skills](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/skills.md).

Use an explicit user or trusted project scope; verify its effective skill path with the installed host's documentation. Extract the verified bundle into a new temporary directory, inspect the resulting continuum directory (SKILL.md at its root), then manually copy it into the selected skills parent only if no continuum skill already exists. Do not merge into or overwrite an existing directory. Restart/reload the host if needed, and verify discovery using native UI; actual host validation requires separate authorization. For removal, manually move only the exact installed continuum directory outside the skills parent, after checking it has no user-added files; do not delete databases, unrelated skills or settings. No privilege escalation, hook or scheduler registration, PATH changes, model/account configuration changes, network calls or auth probing. Test synthetic demo only from the extracted skill directory when explicitly requested.

## Compatibility

Linux CI verifies bundle generation and inspection, not CLI installation. See [M5.6 evidence](../../evidence/m5/packaging.md). macOS and Windows, CLI versions, login modes, native discovery and effective settings are unverified. No support promotion based on documented directory conventions. Package is not a stable release; M5 live exit and M6 remain gated. Reproduce using python3 -m unittest discover -s tests -v.
