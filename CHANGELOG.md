# Changelog

## 1.0.0 - 2026-12-18

### Added
- Reusable NaiveProxy deployment with per-host Vault credentials, systemd
  hardening, certificate management and versioned binary installation.
- Optional network tuning, SSH key-only hardening and Fail2ban.
- Controller-side DNS, TLS and authenticated CONNECT checks.
- Unit tests, integration workflows, secret scanning and dependency update
  configuration.
- MIT license, contribution guidelines and operational/security documentation.

### Security
- Pinned release SHA256 and installed executable drift checks.
- Private admin API socket, restricted service privileges and destination ACLs.
- SSH configuration validation and best-effort recovery before and after reload.

### Fixed
- Use system Python on the CI target so unprivileged Ansible tasks do not depend
  on the controller virtual environment.
- Wrap SSH and Fail2ban expressions to comply with Ansible Lint.
- Account for early CONNECT responses and probe-resistance redirects in verification.
- Verify loopback ACL enforcement with a live local TCP listener in CI.

### Known limitations
- Controller-side loopback checks are smoke tests; CI provides TCP-level
  verification against a live loopback listener.
- Release rollback and network tuning recovery are manual.
- Public ACME renewal and client-specific HTTP/3 behavior require separate tests.
