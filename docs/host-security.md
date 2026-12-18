# Host security baseline

`harden.yml` applies a separate, optional `host_security` role. It does not change the proxy, SSH port, SSH keys, firewall policy or administrator account. Debian/Ubuntu with systemd and direct OpenSSH access are required. The role is intended for a dedicated VPS, not for hosts with custom SSH authentication policies or an externally managed Fail2ban setup.

## Enable

Set in `group_vars/naiveproxy/main.yml` or per host:

```yaml
host_security_manage_ssh: true
host_security_manage_fail2ban: true
# Optional fixed administrator source IP or CIDR:
# host_security_fail2ban_ignoreip: [192.0.2.10/32]
```

Both options are disabled by default. Setting either to `false` skips management; it does not revert previously applied settings. Configure `ansible_user` explicitly in inventory. Ensure key-only SSH access works, host keys are verified, and the hosting console is available. Load passphrase-protected keys into `ssh-agent` or specify `ansible_ssh_private_key_file` in inventory. The independent login check uses the controller's OpenSSH configuration and inventory address, user and port; Ansible-specific jump-host arguments are not reproduced. Keep an existing SSH session open during rollout.

```sh
ansible-playbook harden.yml --limit proxy01 --ask-vault-pass
```

The playbook processes one host at a time and stops on failure. A new SSH connection using only public-key authentication is tested before changing configuration and after applying it. SSH configuration is checked with `sshd -t` and global effective values with `sshd -T`. Failed validation or reconnection triggers a best-effort rollback while the original Ansible connection remains usable. This is not a guaranteed lockout recovery mechanism. Custom `Match` blocks can override global values; inspect `sshd -T -C` for relevant connection contexts. If key-only login is unavailable, the playbook stops rather than disabling password access blindly.

## Policy

| Setting | Default |
| --- | --- |
| Authentication | Public key only; password and keyboard-interactive disabled |
| Root | Key-only login retained for existing root-based inventory |
| SSH retries | 4 per connection |
| Login grace time | 30 seconds |
| SSH log level | VERBOSE (includes public-key fingerprints) |
| Fail2ban jail | `sshd`, normal mode, systemd journal |
| Ban threshold | 5 failures in 600 seconds |
| Ban time | 3600 seconds |
| Ban action | nftables, SSH port only |
| Ignore list | Loopback plus configured IP/CIDR entries |

SSH policy: `/etc/ssh/sshd_config.d/00-naiveproxy-hardening.conf`. Fail2ban: `/etc/fail2ban/jail.d/99-naiveproxy-sshd.local`. On fresh installation, package autostart is suppressed and Fail2ban starts only after `fail2ban-client -t` succeeds. The service is reloaded when the jail changes, and live thresholds are checked. Configuration validation failure restores the managed override; later service or connectivity failures require manual recovery. The jail uses `ansible_port` (22 by default); set `host_security_ssh_port` if the server listens on a different internal port. No proxy authentication jail is defined. Existing unrelated jails are not removed.

Avoid broad allowlists. Shared NAT, a dynamic administrator address or multiple failing SSH identities can cause accidental bans. Key-only SSH is the primary control; Fail2ban reduces repetitive attempts, not distributed attacks. Check compatibility with existing nftables/UFW rules and services that flush the ruleset. The role does not explicitly enable the nftables service or replace the ruleset.

## Verify and recover

```sh
sudo sshd -t
sudo sshd -T | grep -E '^(authenticationmethods|passwordauthentication|kbdinteractiveauthentication|permitrootlogin|maxauthtries) '
sudo fail2ban-client status sshd
sudo journalctl -u ssh -u fail2ban -n 100 --no-pager
```

Use a new SSH session to confirm access. To remove an accidental ban (use the actual client IP):

```sh
sudo fail2ban-client set sshd unbanip 192.0.2.10
```

From the hosting console, restore the previous drop-in or remove the managed file if it did not exist before deployment, then validate and reload:

```sh
sudo rm /etc/ssh/sshd_config.d/00-naiveproxy-hardening.conf
sudo sshd -t && sudo systemctl reload ssh
```

For Fail2ban, restore or remove its managed override, validate and reload. Removing the override can re-enable distribution defaults; inspect the resulting jail policy. Do not remove existing custom files without a backup.

```sh
sudo rm /etc/fail2ban/jail.d/99-naiveproxy-sshd.local
sudo fail2ban-client -t && sudo fail2ban-client reload
```

References: [OpenSSH sshd_config](https://manpages.debian.org/trixie/openssh-server/sshd_config.5.en.html), [Fail2ban jail.conf](https://manpages.debian.org/trixie/fail2ban/jail.conf.5.en.html).
