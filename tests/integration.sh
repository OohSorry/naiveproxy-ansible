#!/usr/bin/env bash
set -euo pipefail
export ANSIBLE_NOCOLOR=1
run_playbook() { ansible-playbook -i tests/inventory.yml playbook.yml "$@"; }
run_playbook
sudo systemctl is-active --quiet naiveproxy
sudo systemctl is-enabled --quiet naiveproxy
output=$(run_playbook)
printf '%s\n' "$output"
grep -Eq 'testhost\s*:.*changed=0\s+unreachable=0\s+failed=0' <<<"$output"
# Damage the executable on the disposable runner, then check drift repair.
binary=$(readlink -f /opt/naiveproxy/current/caddy)
before=$(sha256sum "$binary" | cut -d' ' -f1)
sudo systemctl stop naiveproxy
sudo sh -c 'printf x >> "$1"' sh "$binary"
run_playbook
test "$(sha256sum "$binary" | cut -d' ' -f1)" = "$before"
sudo systemctl restart naiveproxy
sudo install -m 0644 /var/lib/naiveproxy/.local/share/caddy/pki/authorities/local/root.crt /tmp/naiveproxy-test-ca.crt
ca=/tmp/naiveproxy-test-ca.crt
curl --fail --silent --show-error --noproxy '*' --cacert "$ca" --resolve proxy.test:443:127.0.0.1 https://proxy.test/ | grep -q 'Welcome to nginx!'
proxy=(--silent --show-error --max-time 20 --noproxy '' --proxy https://proxy.test:443 --proxy-cacert "$ca" --resolve proxy.test:443:127.0.0.1)
curl "${proxy[@]}" --fail --proxy-user ci-fixture:test-fixture-not-a-secret https://example.com/ | grep -q 'Example Domain'
reject() {
    local code
    code=$(curl "${proxy[@]}" --output /dev/null --write-out '%{http_connect}' "$@" || true)
    [[ "$code" =~ ^[45][0-9][0-9]$ ]]
}
reject https://example.com/
reject --proxy-user ci-fixture:wrong-fixture https://example.com/
reject --proxy-user ci-fixture:test-fixture-not-a-secret https://127.0.0.1:443/
