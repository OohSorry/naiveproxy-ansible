"""Controller-side DNS and HTTPS proxy checks; credentials enter via stdin."""
import ipaddress
import json
import re
import subprocess
import sys

TOKEN = re.compile(r"[A-Za-z0-9._~-]+\Z")


def run(args, data=None):
    return subprocess.run(args, input=data, text=True, capture_output=True, timeout=30, check=False)


def dns_records(domain, kind):
    result = run(["dig", "+time=3", "+tries=2", "+noall", "+comments", "+answer", domain, kind])
    if result.returncode or not re.search(r"status: NOERROR\b", result.stdout):
        raise ValueError(f"DNS lookup failed: {domain} {kind}")
    return {str(ipaddress.ip_address(parts[-1])) for line in result.stdout.splitlines()
            if not line.startswith(";") and len(parts := line.split()) >= 5 and parts[-2] == kind}


def verify_dns(cfg):
    if not cfg["domains"] or not (cfg["ipv4"] or cfg["ipv6"]):
        raise ValueError("Expected at least one domain and address")
    for domain in cfg["domains"]:
        for kind, key in (("A", "ipv4"), ("AAAA", "ipv6")):
            expected = {str(ipaddress.ip_address(addr)) for addr in cfg[key]}
            if dns_records(domain, kind) != expected:
                raise ValueError(f"Unexpected {kind} records for {domain}")


def curl_request(domain, address, url, credentials=None, proxy=False):
    ip = ipaddress.ip_address(address)
    resolved = f"[{ip}]" if ip.version == 6 else str(ip)
    args = ["curl", "--disable", "--silent", "--show-error", "--max-time", "15",
            "--connect-timeout", "5", "--noproxy", "" if proxy else "*",
            "--resolve", f"{domain}:443:{resolved}", "--output", "-",
            "--write-out", "\n%{http_connect} %{http_code}"]
    data = None
    if proxy:
        args += ["--proxytunnel", "--proxy", f"https://{domain}:443"]
        if credentials:
            user, password = credentials["username"], credentials["password"]
            if not TOKEN.fullmatch(user) or not TOKEN.fullmatch(password):
                raise ValueError("Unsupported credential format")
            args += ["--config", "-"]
            data = f'proxy-user = "{user}:{password}"\n'
    args += ["--", url]
    result = run(args, data)
    body, _, codes = result.stdout.rpartition("\n")
    connect, status = codes.split() if re.fullmatch(r"\d{3} \d{3}", codes) else ("000", "000")
    return result.returncode, connect, status, body


def verify_http(cfg, check_site=True):
    for domain in cfg["domains"]:
        for address in cfg["ipv4"] + cfg["ipv6"]:
            if check_site:
                rc, _, status, body = curl_request(domain, address, f"https://{domain}/")
                if rc or status != "200" or cfg["site_marker"] not in body:
                    raise ValueError(f"Website/TLS check failed for {domain}")
            if not cfg["application"]:
                continue
            for user in cfg["users"]:
                rc, connect, status, body = curl_request(domain, address, cfg["target"], user, True)
                if rc or connect != "200" or not status.startswith("2") or cfg["target_marker"] not in body:
                    raise ValueError("Authenticated proxy check failed")
            for user in (None, {"username": cfg["users"][0]["username"], "password": cfg["users"][0]["password"] + "-invalid"}):
                rc, connect, status, _ = curl_request(domain, address, cfg["target"], user, True)
                if not rc or status != "000" or not (connect == "308" or connect.startswith("4")):
                    raise ValueError("Expected an explicit CONNECT rejection")
            # Remote smoke check: the Naive fork may send CONNECT 200 before ACL/dial.
            # Plain HTTP inside the tunnel avoids a false failure from a TLS name mismatch.
            # CI separately proves that a live loopback listener accepts no connection.
            rc, connect, status, _ = curl_request(domain, address, "http://127.0.0.1:80/", cfg["users"][0], True)
            if not rc or status != "000" or not (connect == "200" or connect == "403"):
                raise ValueError("Expected loopback CONNECT rejection or tunnel closure")


def main():
    try:
        cfg = json.load(sys.stdin)
        if cfg.get("phase") == "application":
            verify_http(cfg, check_site=False)
        else:
            verify_dns(cfg)
            verify_http(cfg)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        # Never print command output or exceptions containing credential material.
        print(str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else "Verification failed", file=sys.stderr)
        return 1
    print("Proxy application checks passed" if cfg.get("phase") == "application" else "DNS, TLS and website checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
