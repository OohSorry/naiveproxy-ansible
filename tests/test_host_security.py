import configparser
import pathlib
import unittest

import yaml
from jinja2 import Environment, StrictUndefined

ROOT = pathlib.Path(__file__).resolve().parents[1]
ROLE = ROOT / 'roles/host_security'


class HostSecurityTests(unittest.TestCase):
    def setUp(self):
        self.defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.env = Environment(undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)

    def render(self, name, **overrides):
        return self.env.from_string((ROLE / 'templates' / name).read_text()).render(
            **(self.defaults | overrides))

    def jail(self, **overrides):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(self.render('sshd.local.j2', **overrides))
        return cfg['sshd']

    def test_opt_in(self):
        self.assertFalse(self.defaults['host_security_manage_ssh'])
        self.assertFalse(self.defaults['host_security_manage_fail2ban'])

    def test_key_only_root_compatible_policy(self):
        config = dict(line.split(maxsplit=1) for line in self.render('sshd.conf.j2').splitlines()
                      if line and not line.startswith('#'))
        for name, value in {'PubkeyAuthentication': 'yes', 'AuthenticationMethods': 'publickey',
                            'PasswordAuthentication': 'no', 'KbdInteractiveAuthentication': 'no',
                            'PermitRootLogin': 'prohibit-password', 'MaxAuthTries': '4'}.items():
            self.assertEqual(config[name], value)
        self.assertNotIn('Port', config)
        self.assertNotIn('AllowUsers', config)

    def test_journal_and_nftables(self):
        cfg = self.jail()
        for name, value in {'enabled': 'true', 'backend': 'systemd', 'port': '22',
                            'banaction': 'nftables[type=multiport]', 'maxretry': '5',
                            'findtime': '600', 'bantime': '3600'}.items():
            self.assertEqual(cfg[name], value)
        self.assertEqual(cfg['ignoreip'], '127.0.0.1/8 ::1')
        self.assertNotIn('logpath', cfg)

    def test_port_and_allowlist(self):
        cfg = self.jail(ansible_port=2222, host_security_ssh_port=2200,
                        host_security_fail2ban_ignoreip=['192.0.2.1', '2001:db8::/64', '::1'])
        self.assertEqual(cfg['port'], '2200')
        self.assertEqual(cfg['ignoreip'], '127.0.0.1/8 ::1 192.0.2.1 2001:db8::/64')
        self.assertEqual(self.jail(ansible_port=2222)['port'], '2222')


if __name__ == '__main__':
    unittest.main()
