# Contributing

Issues and pull requests are welcome. Keep changes focused and preserve the
separation between proxy deployment and optional host hardening.

## Local checks

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

for playbook in playbook.yml verify.yml backup.yml harden.yml; do
    ansible-playbook "$playbook" --syntax-check || exit 1
done
ansible-lint playbook.yml verify.yml backup.yml harden.yml roles/naiveproxy roles/host_security
python -m unittest discover -s tests -v
```

Integration scripts provision real services and modify host configuration.
Run them only on disposable VMs, as specified by the CI workflow.

## Pull requests

- Describe the problem, proposed change and test results.
- Add or update tests and documentation when behavior changes.
- Explain security, compatibility and operational implications.
- Never commit actual host inventories, domain names, credentials, private
  keys, TLS data or unredacted logs. Use documentation-only addresses and test
  credentials instead.
- For release updates, review the upstream artifact and change the version and
  expected SHA256 together.

Report security vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
