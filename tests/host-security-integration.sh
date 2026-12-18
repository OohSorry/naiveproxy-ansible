#!/usr/bin/env bash
set -euo pipefail
# This changes the real SSH service and firewall on the disposable CI VM.
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || {
    echo 'Only run on a disposable GitHub-hosted runner.' >&2
    exit 1
}
export ANSIBLE_NOCOLOR=1
sudo apt-get update -qq
sudo apt-get install -y openssh-server
sudo systemctl start ssh.service
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
install -d -m 0700 ~/.ssh
ssh-keygen -q -t ed25519 -N '' -f "$work/id_ed25519"
cat "$work/id_ed25519.pub" >> ~/.ssh/authorized_keys
chmod 0600 ~/.ssh/authorized_keys
printf '127.0.0.1 %s\n' "$(sudo cat /etc/ssh/ssh_host_ed25519_key.pub)" >> ~/.ssh/known_hosts
chmod 0600 ~/.ssh/known_hosts
cat > "$work/inventory.yml" <<YAML
all:
  children:
    naiveproxy:
      hosts:
        testhost:
          ansible_host: 127.0.0.1
          ansible_user: $(id -un)
          ansible_connection: ssh
          ansible_ssh_private_key_file: $work/id_ed25519
          ansible_python_interpreter: /usr/bin/python3
          host_security_manage_ssh: true
          host_security_manage_fail2ban: true
YAML
run_hardening() { ansible-playbook -i "$work/inventory.yml" harden.yml; }
run_hardening
output=$(run_hardening)
printf '%s\n' "$output"
grep -Eq 'testhost\s*:.*changed=0\s+unreachable=0\s+failed=0' <<<"$output"
sudo sshd -T | grep -Fx 'authenticationmethods publickey'
sudo systemctl is-active --quiet fail2ban
sudo fail2ban-client status sshd
# Test enforcement using a documentation-only IP; never ban the controller.
sudo fail2ban-client set sshd banip 192.0.2.123
sudo nft list ruleset | grep -F '192.0.2.123'
sudo fail2ban-client set sshd unbanip 192.0.2.123
