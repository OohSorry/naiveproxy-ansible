# NaiveProxy Ansible

[![CI](https://github.com/OohSorry/naiveproxy-ansible/actions/workflows/ci.yml/badge.svg)](https://github.com/OohSorry/naiveproxy-ansible/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Русская версия](README.ru.md)

Deploy and operate [NaiveProxy](https://github.com/klzgrad/naiveproxy) using Ansible and the upstream [Caddy forwardproxy fork](https://github.com/klzgrad/forwardproxy).

- Debian/Ubuntu amd64, systemd, unprivileged service account and private admin socket.
- Pinned release and SHA256 verification, per-host credentials in Ansible Vault.
- Automatic ACME certificates, static index page, configuration reloads and local backups.
- Optional host-wide TCP tuning; DNS, TLS and proxy authorization checks.

## Requirements

A Linux/WSL controller with Python 3, OpenSSH, curl and `dig` (`dnsutils` on Debian). Each VPS needs Python 3, systemd, SSH access with root or sudo privileges, and free TCP ports 80/443. UDP/443 is needed for HTTP/3. Configure public DNS and the provider firewall separately.

## Deploy

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

1. Set the VPS addresses and SSH user in `inventory.yml`. Verify server host-key fingerprints and connect once using SSH. Use `ssh-agent` or `--private-key` for a non-default key.
2. Set the domain and ACME email in `host_vars/<host>/main.yml`. Each host has its own user list; a single domain per host is recommended. Set `naiveproxy_verify_ipv6` to the expected IPv6 address list if AAAA records exist.
3. Create an encrypted `host_vars/<host>/vault.yml` for each host:

```sh
ansible-vault create host_vars/proxy01/vault.yml
```

```yaml
vault_naiveproxy_users:
  - username: alice
    password: REPLACE_ME
```

Replace the example password with a strong random value. Credentials support URL-unreserved characters (`A-Z`, `a-z`, `0-9`, `.`, `_`, `~`, `-`). Use the same Vault password for both hosts or configure vault IDs. Do not commit credentials, private keys or backups.

```sh
ansible naiveproxy -m ping --ask-vault-pass
ansible-playbook playbook.yml --limit proxy01 --ask-vault-pass
```

Point the domain's A/AAAA records to the new VPS. Caddy issues and renews certificates automatically; no Certbot or timer is required. Keep the old server available until verification succeeds.

```sh
ansible-playbook verify.yml --limit proxy01 --ask-vault-pass
```

Verification runs from the controller: exact A/AAAA records, trusted TLS, website content, authenticated HTTPS CONNECT for every configured user, rejected unauthenticated/incorrect credentials, and a loopback HTTP smoke check. CI verifies the ACL against a live loopback listener; the remote smoke check does not independently prove TCP-level rejection. By default the public test destination is `https://example.com/`; set `naiveproxy_verify_target` and `naiveproxy_verify_target_marker` to use your own HTTPS endpoint. Set `naiveproxy_verify_application: false` for infrastructure-only checks. The default IPv6 list is empty; stale AAAA records fail verification.

Repeat for other hosts. A real NaiveProxy client is needed to validate padding, multiplexing and HTTP/3 behavior; the curl checks cover standard HTTPS CONNECT only.

## Operations

```sh
ansible-vault edit host_vars/proxy01/vault.yml
ansible-playbook playbook.yml --limit proxy01 --ask-vault-pass
ansible-playbook backup.yml --limit proxy01 --ask-vault-pass
```

```sh
systemctl status naiveproxy
journalctl -u naiveproxy -n 100 --no-pager
systemd-analyze security naiveproxy.service
```

Configuration: `/etc/naiveproxy/Caddyfile`. TLS and service state: `/var/lib/naiveproxy/`. Releases: `/opt/naiveproxy/releases/`. Backups: `/var/backups/naiveproxy/` (root-only, local; arrange encrypted off-host copies separately).

| Setting | Default |
| --- | --- |
| `naiveproxy_manage_ufw` | `false` (only an existing active UFW can be managed) |
| `naiveproxy_network_tuning` | `false` (BBR/fq, TCP send buffer and idle slow start) |
| `naiveproxy_log_http_errors` | `false` (privacy; other service logs remain enabled) |
| `naiveproxy_allow_dynamic_digest` | `false` |

See [operations](docs/operations.md) for release updates, rollback, TCP tuning, custom configurations and logging. See the [threat model](docs/threat-model.md) for security boundaries and limitations.

## Optional SSH and Fail2ban hardening

Enable either option in group or host variables (both disabled by default):

```yaml
host_security_manage_ssh: true
host_security_manage_fail2ban: true
```

```sh
ansible-playbook harden.yml --limit proxy01 --ask-vault-pass
```

Key-only SSH, existing root access retained, and an SSH-only journal/nftables jail. A verified key login and provider console access are required. See [host security](docs/host-security.md) for safeguards, settings and recovery.

## Tests

```sh
pip install -r requirements-dev.txt
ansible-playbook playbook.yml --syntax-check
ansible-playbook harden.yml --syntax-check
ansible-lint playbook.yml verify.yml backup.yml harden.yml roles/naiveproxy roles/host_security
python -m unittest discover -s tests -v
```

GitHub Actions defines static checks, Gitleaks history scanning and integration tests on a disposable Ubuntu runner (systemd, two consecutive deployments, binary drift repair, restart and CONNECT checks). The integration fixture uses an internal CA rather than public ACME. Do not run `tests/integration.sh` on a production host.

Fresh deployment in `--check` mode is not supported. A successful CI run is required before treating the integration checks as verified.

A separate CI job is defined for the SSH baseline, repeated deployment and Fail2ban ban/unban using a test address. Run only on a disposable GitHub-hosted VM.

## License

The deployment code and documentation are licensed under the [MIT License](LICENSE). Upstream dependencies retain their respective licenses.

See [contributing](CONTRIBUTING.md), [changelog](CHANGELOG.md) and [security policy](SECURITY.md).
