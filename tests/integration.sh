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
echo 'Check HTTPS website'
curl --fail --silent --show-error --noproxy '*' --cacert "$ca" --resolve proxy.test:443:127.0.0.1 https://proxy.test/ | grep -q 'Welcome to nginx!'
proxy=(--silent --show-error --max-time 20 --noproxy '' --proxy https://proxy.test:443 --proxy-cacert "$ca" --resolve proxy.test:443:127.0.0.1)
echo 'Check authenticated CONNECT'
curl "${proxy[@]}" --fail --proxy-user ci-fixture:test-fixture-not-a-secret https://example.com/ | grep -q 'Example Domain'
reject() {
    local label=$1 expected=$2 code
    shift 2
    if code=$(curl "${proxy[@]}" --output /dev/null --write-out '%{http_connect}' "$@"); then
        echo "Unexpected successful CONNECT: $label" >&2
        return 1
    fi
    printf '%s: CONNECT status %s\n' "$label" "$code"
    [[ "$code" =~ $expected ]] || {
        echo "Unexpected CONNECT status: $label ($code)" >&2
        return 1
    }
}
# Probe resistance can pass unauthenticated CONNECT to the website handler,
# which may return a canonical-URI redirect rather than a proxy-auth error.
reject 'No credentials' '^(308|401|403|404|405|407)$' https://example.com/
reject 'Wrong credentials' '^(308|401|403|404|405|407)$' --proxy-user ci-fixture:wrong-fixture https://example.com/
# The Naive fork can send 200 before the destination ACL/dial check.
# Verify actual TCP acceptance on a controlled, live loopback HTTP server.
python3 - "${proxy[@]}" <<'PY'
import http.client
import http.server
import subprocess
import sys
import threading

MARKER = b"loopback-ci-fixture"

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(MARKER)))
        self.end_headers()
        self.wfile.write(MARKER)

class Sentinel(http.server.ThreadingHTTPServer):
    accepted = 0

    def get_request(self):
        sock, addr = super().get_request()
        self.accepted += 1
        return sock, addr

with Sentinel(("127.0.0.1", 0), Handler) as server:
    port = server.server_port
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def direct_probe():
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            if response.status != 200 or response.read() != MARKER:
                raise SystemExit("Loopback sentinel is not healthy")
        finally:
            connection.close()

    try:
        direct_probe()
        before = server.accepted
        result = subprocess.run(
            ["curl", *sys.argv[1:], "--proxytunnel", "--output", "/dev/null",
             "--proxy-user", "ci-fixture:test-fixture-not-a-secret",
             "--write-out", "%{http_connect} %{http_code}",
             f"http://127.0.0.1:{port}/"],
            text=True, capture_output=True, timeout=25, check=False,
        )
        print(f"Loopback ACL: curl={result.returncode} codes={result.stdout}")
        direct_probe()
        if server.accepted != before + 1:
            raise SystemExit("Loopback ACL failed: proxy reached the sentinel")
        if result.returncode == 0 or result.stdout not in ("200 000", "403 000"):
            raise SystemExit("Unexpected loopback CONNECT result")
        print("Loopback ACL: live sentinel received no proxied TCP connection")
    finally:
        server.shutdown()
        worker.join()
PY
