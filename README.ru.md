# NaiveProxy Ansible

[![CI](https://github.com/OohSorry/naiveproxy-ansible/actions/workflows/ci.yml/badge.svg)](https://github.com/OohSorry/naiveproxy-ansible/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md)

Ansible-роль для развёртывания [NaiveProxy](https://github.com/klzgrad/naiveproxy) на базе [Caddy forwardproxy](https://github.com/klzgrad/forwardproxy).

- Debian/Ubuntu amd64, systemd, отдельный пользователь и приватный admin socket.
- Закреплённая версия и SHA256, учётные данные в Ansible Vault отдельно для каждой VPS.
- Автоматический TLS через ACME, статическая страница, reload и локальные бэкапы.
- Опциональный сетевой тюнинг, проверка DNS, TLS и авторизации прокси.

## Требования

Контроллер Linux/WSL с Python 3, OpenSSH, curl и `dig` (пакет `dnsutils` в Debian). На VPS необходимы Python 3, systemd, доступ по SSH с root или sudo и свободные TCP-порты 80/443. Для HTTP/3 необходим UDP/443. DNS и firewall хостинга настраиваются отдельно.

## Развёртывание

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

1. В `inventory.yml` указать адреса VPS и пользователя SSH. Перед первым запуском сверить fingerprints серверов и установить SSH-соединение вручную. Для нестандартного ключа использовать `ssh-agent` или `--private-key`.
2. В `host_vars/<host>/main.yml` указать домен и email ACME. Рекомендуется один домен на VPS. При наличии AAAA-записей указать ожидаемые адреса в `naiveproxy_verify_ipv6`.
3. Создать зашифрованный `host_vars/<host>/vault.yml` для каждого сервера:

```sh
ansible-vault create host_vars/proxy01/vault.yml
```

```yaml
vault_naiveproxy_users:
  - username: alice
    password: REPLACE_ME
```

Вместо заглушки необходим стойкий случайный пароль. Допустимые символы: `A-Z`, `a-z`, `0-9`, `.`, `_`, `~`, `-`. Количество пользователей на разных VPS может отличаться. Для нескольких Vault-файлов использовать один пароль или vault IDs. Секреты, приватные ключи и бэкапы не должны попадать в Git.

```sh
ansible naiveproxy -m ping --ask-vault-pass
ansible-playbook playbook.yml --limit proxy01 --ask-vault-pass
```

Переключить DNS A/AAAA на новую VPS. Caddy самостоятельно выпустит сертификаты и будет продлевать их до истечения срока. Отдельные Certbot, cron или timer не нужны. Старый сервер следует отключать только после проверки нового.

```sh
ansible-playbook verify.yml --limit proxy01 --ask-vault-pass
```

С контроллера проверяются DNS A/AAAA, доверенный TLS, статическая страница, HTTPS CONNECT для всех пользователей, отказ при неверных или отсутствующих credentials и HTTP smoke-тест доступа к loopback. В CI ACL проверяется на работающем локальном TCP-сервисе; проверка с контроллера сама по себе не доказывает блокировку TCP-соединения. Тестовый ресурс по умолчанию — `https://example.com/`; для собственного ресурса используются `naiveproxy_verify_target` и `naiveproxy_verify_target_marker`. Для проверки только инфраструктуры установить `naiveproxy_verify_application: false`. Если IPv6 не используется, список ожидаемых AAAA должен быть пустым.

Для проверки специфичных функций NaiveProxy, включая HTTP/3, необходим отдельный тест штатным клиентом. Curl проверяет стандартный HTTPS CONNECT.

## Эксплуатация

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

Конфигурация: `/etc/naiveproxy/Caddyfile`. TLS и состояние сервиса: `/var/lib/naiveproxy/`. Релизы: `/opt/naiveproxy/releases/`. Бэкапы: `/var/backups/naiveproxy/` (локальные, доступны root; внешнее зашифрованное хранилище настраивается отдельно).

| Параметр | По умолчанию |
| --- | --- |
| `naiveproxy_manage_ufw` | `false` — управление только уже активным UFW |
| `naiveproxy_network_tuning` | `false` — BBR/fq, TCP send buffer и idle slow start |
| `naiveproxy_log_http_errors` | `false` — ограничение журналирования HTTP-ошибок |
| `naiveproxy_allow_dynamic_digest` | `false` |

Обновление, rollback, сетевой профиль и диагностика описаны в [operations](docs/operations.md). Границы безопасности — в [threat model](docs/threat-model.md).

## Опциональная защита SSH и Fail2ban

Включить необходимые параметры в group или host vars (по умолчанию оба выключены):

```yaml
host_security_manage_ssh: true
host_security_manage_fail2ban: true
```

```sh
ansible-playbook harden.yml --limit proxy01 --ask-vault-pass
```

Вход только по ключу, существующий доступ root сохраняется. Fail2ban использует journald и nftables, только для SSH. Перед применением необходимы проверенный SSH-ключ и доступ к консоли хостинга. Настройки, ограничения и восстановление описаны в [host security](docs/host-security.md).

## Тестирование

```sh
pip install -r requirements-dev.txt
ansible-playbook playbook.yml --syntax-check
ansible-playbook harden.yml --syntax-check
ansible-lint playbook.yml verify.yml backup.yml harden.yml roles/naiveproxy roles/host_security
python -m unittest discover -s tests -v
```

GitHub Actions содержит статические проверки, Gitleaks и интеграционный тест на временной Ubuntu VM: повторное развёртывание, исправление изменения бинарника, рестарт и HTTPS CONNECT. Тест использует внутренний CA, а не публичный ACME. Не запускать `tests/integration.sh` на рабочих серверах.

Первичная установка в режиме `--check` не поддерживается. Результаты интеграционных проверок необходимо подтвердить успешным запуском CI.

Отдельный CI job проверяет SSH baseline, повторный запуск и ban/unban тестового адреса в Fail2ban. Запускать только на временной GitHub-hosted VM.

## Лицензия

Код развёртывания и документация распространяются по [MIT License](LICENSE). Лицензии сторонних компонентов сохраняются.

[Участие в разработке](CONTRIBUTING.md), [история изменений](CHANGELOG.md), [политика безопасности](SECURITY.md).
