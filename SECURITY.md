# Security

Do not include real credentials, private keys, live Caddyfiles, identifying user traffic or unredacted logs in public issues. Report suspected security defects privately to the repository maintainer through an available private contact channel. Include affected versions, impact, and a reproduction using test credentials only.

For upstream Caddy or forwardproxy defects, follow the corresponding upstream reporting process. Rotate exposed credentials and revoke affected TLS keys as appropriate; removing a secret from a Git commit does not undo exposure.

See [threat model](docs/threat-model.md) for the scope of the deployment's controls.
