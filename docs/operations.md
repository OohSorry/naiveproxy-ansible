# Operations

## Releases and rollback

The default release version, archive name and SHA256 are in `roles/naiveproxy/defaults/main.yml`. Review the upstream release and verify the digest before approving a deployment. Update the version and checksum together; the SHA256 pin is an integrity control, not a publisher signature. To opt in to retrieving the digest from the same GitHub release API, explicitly set `naiveproxy_sha256: ""` and `naiveproxy_allow_dynamic_digest: true`. This weakens the trust model.

Each deployment checks the cached archive against its expected digest, extracts a temporary reference binary and compares/repairs the installed executable. A repaired executable triggers a service restart. Temporary extraction is not counted as a persistent change. The release tree must remain root-owned.

Before upgrading, run `backup.yml` and record the current release:

```sh
readlink -f /opt/naiveproxy/current
```

Deploy one VPS at a time, then run `verify.yml`. Configuration-only changes use reload; failed reload restores the previous on-disk configuration when a backup exists. Binary or unit changes restart the service. There is no automatic rollback for failed restarts or end-to-end verification failures.

Manual rollback, as root:

1. Restore the previous Caddyfile and unit from a protected backup if changed.
2. Point `/opt/naiveproxy/current` to the previously recorded, verified release directory (`ln -sfn /opt/naiveproxy/releases/<old-release> /opt/naiveproxy/current`).
3. Run `systemctl daemon-reload && systemctl restart naiveproxy`, then verify.
4. Revert the version, digest and configuration in Ansible to prevent the next run from reapplying the failed release.

Retention is manual: keep the current release, at least one tested previous release and their verified archives. Remove unused releases, downloads and old backups only after confirming the active symlink and recovery requirements. No automatic cleanup is performed.

## Network tuning

Set `naiveproxy_network_tuning: true` in group/host variables and run:

```sh
ansible-playbook playbook.yml --tags network --limit proxy01 --ask-vault-pass
```

Default profile: BBR, fq, `tcp_wmem = 4096 131072 67108864`, `tcp_slow_start_after_idle = 0`. Kernel support and performance vary. Record the original sysctl values first. `default_qdisc` may not change existing interface queues until reboot; keep the multiqueue root. Disabling the role flag does not restore prior values. Restore them explicitly and remove `/etc/modules-load.d/naiveproxy.conf` and `/etc/sysctl.d/99-naiveproxy.conf` to roll back. No live interface restart is performed.

## Logging and troubleshooting

The default excludes `http.log.error`, following the upstream NaiveProxy example to reduce logging of user activity. HTTP access logging is not enabled. Systemd, TLS/ACME and other application logs remain available; the exclusion can hide relevant request failures. For short diagnostic sessions, set `naiveproxy_log_http_errors: true` and redeploy. Restrict journal access and retention; request-related logs can contain sensitive destinations and metadata. Disable diagnostic logging again after investigation. This is not a guarantee of zero user-activity logging.

```sh
journalctl -u naiveproxy -n 100 --no-pager
ss -lntup
systemctl is-active naiveproxy
```

Configuration validation and proxy verification suppress Ansible output to avoid credential disclosure. Do not disable `no_log` or publish full Caddy configurations to troubleshoot. Inspect logs locally. The controller's DNS checks use its configured resolver and require exact expected A/AAAA sets. For dual-stack, supply `naiveproxy_verify_ipv6` explicitly; every expected address is tested and needs controller connectivity. DNS convergence and ACME issuance may take time; retry verification when complete.

## Custom site blocks

The optional `naiveproxy_site_blocks` variable can supply trusted raw site configuration without the global block. Store sensitive raw blocks in Vault. The generated-template authentication checks do not apply to raw blocks; syntax validation is not a security review. Keep the private admin socket and generated ACL policy, or review any replacement carefully. For custom pages set `naiveproxy_verify_site_marker`. For raw configurations with different auth semantics adapt the verification settings explicitly.

## Recovery and credentials

Backups contain plaintext credentials, TLS private keys and ACME state. Protect and encrypt off-host copies. The default backup playbook assumes standard installation paths. A live filesystem archive is not an application-consistent snapshot; for a recovery-critical backup coordinate service state. Existing config backups contain old credentials and must be retained or removed according to policy.
