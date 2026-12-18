import pathlib
import unittest
import yaml
from jinja2 import Environment, StrictUndefined

ROOT = pathlib.Path(__file__).resolve().parents[1]
ROLE = ROOT / 'roles/naiveproxy'


class TemplateTests(unittest.TestCase):
    def render(self, name, **overrides):
        variables = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        variables.update(overrides)
        env = Environment(undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
        env.filters['bool'] = bool
        return env.from_string((ROLE / 'templates' / name).read_text()).render(**variables)

    def test_per_host_users(self):
        for count in (1, 3):
            rendered = self.render('Caddyfile.j2', naiveproxy_domains=['proxy.test'],
                                   naiveproxy_email='ops@example.test', naiveproxy_users=[dict(username=f'u{i}', password=f'p{i}') for i in range(count)])
            self.assertEqual(rendered.count('basic_auth '), count)
            self.assertIn(':443, proxy.test', rendered)
            self.assertIn('deny 0.0.0.0/8', rendered)
            self.assertIn('exclude http.log.error', rendered)

    def test_diagnostic_logging(self):
        rendered = self.render('Caddyfile.j2', naiveproxy_log_http_errors=True)
        self.assertNotIn('exclude http.log.error', rendered)

    def test_service_privilege_boundary(self):
        rendered = self.render('naiveproxy.service.j2')
        for value in ('User=naiveproxy', 'NoNewPrivileges=true', 'ProtectSystem=strict',
                      'CapabilityBoundingSet=CAP_NET_BIND_SERVICE', 'RuntimeDirectoryMode=0700'):
            self.assertIn(value, rendered)
