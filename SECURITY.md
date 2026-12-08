# Security Policy

Lumi runs on your own computer and can read files, run commands and use your accounts when you
allow it, so security reports matter to us.

## Reporting a vulnerability

Please **don't open a public issue**. Report it privately through
[GitHub's security advisories](https://github.com/SteveJaman/lumi-ai/security/advisories/new).
Include what you found, how to reproduce it, and what an attacker could do with it.
You'll get an answer within a week.

## Supported versions

Only the newest release (and `main`) gets security fixes. Installed copies update themselves
when `LUMI_AUTO_UPDATE=1` (the installer's default).

## What Lumi guards against

The threat model, the guards (approval gates, command allowlist, file sandbox, provenance
markers, loopback-only services) and the known gaps are in [docs/security.md](docs/security.md).
