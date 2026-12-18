# Threat model

## Scope and trust boundaries

A dedicated Linux VPS runs Caddy with an authenticated HTTPS forward proxy. The controller, SSH trust, root on the VPS, Ansible variables, upstream release and DNS/ACME providers are trusted. Clients and inbound network traffic are untrusted. The proxy host can observe user metadata and must be trusted by its users.

| Threat | Control | Residual risk |
| --- | --- | --- |
| Unauthenticated proxy use | Per-host credentials, generated configuration validation, CONNECT tests | Credential theft, brute force, mistakes in raw configuration |
| Access to host or private networks | Generated ACL denies common local/private/link-local ranges | ACL is not a complete egress policy; cloud-specific destinations and DNS behavior require additional review |
| Compromised service process | Unprivileged UID, bounded capabilities, systemd filesystem and kernel restrictions | Service can read its own secrets, modify its state and use allowed network access; kernel vulnerabilities and root compromise remain out of scope |
| Unauthorized admin API access | Socket under a mode-0700 runtime directory | Root and the service account can access the API |
| Release substitution or binary drift | Pinned archive SHA256, root-owned installation, comparison to verified archive | No independent artifact signature or reproducible-build verification; trusted controller or root can defeat controls |
| Credentials exposed in source or logs | Vault, restrictive file modes, no_log, no default HTTP access logs, secret scanning | Vault protects data at rest on the controller, not plaintext at runtime; backups and journal metadata require protection |
| SSH credential guessing | Optional key-only SSH baseline, Fail2ban journal/nftables jail | Stolen keys, distributed attempts, existing Match overrides, administrator lockout; requires separate rollout and recovery access |
| Failed upgrade | Candidate validation, retained prior releases, backup and manual recovery | Restart failures do not automatically roll back; backups and recovery need testing |

## Validation and limitations

Static/unit checks and the CI integration scenario cover selected properties only. A curl CONNECT test is not a full NaiveProxy client interoperability test. The internal-CA CI fixture does not test public ACME issuance or renewal, QUIC, provider-specific ACL behavior, kernel tuning or all possible network destinations. Tests must pass before claiming coverage in a particular environment.

This deployment does not provide anonymity, protection from all traffic analysis, DDoS mitigation, automatic failover or isolation from a malicious hosting provider. Limit credentials to authorized users and follow the hosting provider's terms.
