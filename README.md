# NaiveProxy Deploy

> Ansible-роль для установки и эксплуатации NaiveProxy на выделенных VPS.

Развёртывание Caddy с upstream-форком forwardproxy без screen, Docker и naivetools.
Цель: выделенные Debian/Ubuntu amd64 VPS с systemd, Python 3 и SSH. Контроллер — Linux/WSL с Python, curl, getent и SSH. По умолчанию в inventory две независимые VPS, на каждой один экземпляр с собственными доменами/пользователями. Порты 80/443 должны быть свободны. Старые серверы и DNS роль не меняет.

## Возможности

- Caddy с модулем `forward_proxy`, закреплённый релиз и проверка SHA256.
- Systemd, непривилегированный пользователь, ограниченные capabilities, private admin socket.
- Один конфиг на VPS, независимые домены и любое количество пользователей (Ansible Vault).
- Автоматический TLS через ACME, статическая стартовая страница, reload при изменении конфига.
- Опциональный TCP-тюнинг BBR/fq, проверка DNS/TLS и локальные бэкапы.

## Структура

```text
.
├── inventory.yml
├── playbook.yml
├── verify.yml
├── backup.yml
├── group_vars/naiveproxy/main.yml
├── host_vars/
│   ├── proxy01/  # main.yml, vault.yml.example
│   └── proxy02/  # main.yml, vault.yml.example
└── roles/naiveproxy/
    ├── defaults/main.yml
    ├── files/index.html
    ├── tasks/   # main, release, config, firewall, network
    └── templates/  # Caddyfile, systemd unit
```

## 1. Контроллер

В WSL распакуй проект в домашний каталог Linux, не в `/mnt/c` (права и SSH). Из каталога проекта:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

При необходимости установи `python3-venv`, `openssh-client`, `curl` в WSL. В `inventory.yml` замени тестовые адреса на публичные IPv4 новых VPS; `ansible_user` — на свой SSH-логин (если не root, нужен sudo; при запросе пароля используй `-K`). Проверь SSH host keys по панели провайдера и подключись вручную перед первым запуском. Приватные ключи не копируй в проект.

## 2. Домены и старые credentials

В примере заданы домены-заглушки: `proxy01` — `proxy1.example.com`, `proxy02` — `proxy2.example.com`. Замени их на свои реальные домены (роль отклоняет заглушки). Для каждой VPS укажи настоящий email ACME в `host_vars/proxy01/main.yml` / `proxy02/main.yml`. DNS A/AAAA каждой записи должен указывать на соответствующую VPS. Несколько доменов на одном VPS допустимы; все credentials этого блока работают на всех его доменах. Если требуется независимая авторизация, оставь разные VPS — просто объединять два старых блока с `:443` на одном IP нельзя.

Пример `host_vars/proxy01/main.yml`:

```yaml
naiveproxy_domains:
  - proxy1.example.com
naiveproxy_email: admin@example.com
naiveproxy_users: "{{ vault_naiveproxy_users }}"
```

Замени и домен, и email. Для одной VPS удали лишний хост из inventory; для дополнительных хостов создай соответствующие `host_vars/<имя>/`.

Создай зашифрованные файлы с одним и тем же vault password (либо настрой отдельные vault IDs самостоятельно):

```bash
umask 077
ansible-vault create host_vars/proxy01/vault.yml
ansible-vault create host_vars/proxy02/vault.yml
```

В редакторе заполни по образцу `vault.yml.example`:

```yaml
vault_naiveproxy_users:
  - username: "old-login"
    password: "old-password"
```

Для нескольких пользователей добавь дополнительные элементы списка `vault_naiveproxy_users`; число записей на разных VPS может отличаться. Шаблон создаёт одну директиву `basic_auth` на запись. Если файлы уже созданы в открытом виде, зашифруй их командой `ansible-vault encrypt host_vars/proxy01/vault.yml host_vars/proxy02/vault.yml` вместо `create`.

Не используй пример как настоящий пароль. Шаблон принимает только URL-unreserved символы (`A-Z a-z 0-9 . _ ~ -`), чтобы не допустить инъекций Caddyfile. Если старый пароль содержит другие символы или есть кастомные опции, см. режим переноса ниже. Не меняй credentials без необходимости, чтобы не обновлять клиенты.

Изменение секрета: `ansible-vault edit host_vars/proxy01/vault.yml`.
В репозитории `vault.yml` игнорируется даже после шифрования; `.vault-pass` также. Vault защищает секреты на контроллере, но Caddy требует доступ к открытым credentials на VPS; конфиг `root:naiveproxy 0640`, каталог `0750`, TLS-хранилище `0700`. Не публикуй вывод `caddy adapt`, содержимое конфигов или резервные копии.

### Перенос старого Caddyfile как есть (только site blocks)

В `main.yml` раскомментируй `naiveproxy_site_blocks: "{{ vault_naiveproxy_site_blocks }}"`. В Vault добавь `vault_naiveproxy_site_blocks: |` и вставь свои блоки сайта без верхнего глобального блока `{ ... }`. Сохрани `:443` первым адресом, `basic_auth`, `tls` и нужные параметры. Укажи `root /var/www/naiveproxy` в `file_server` или самостоятельно перенеси старый webroot и обеспечь права чтения. Глобальный блок генерируется ролью (private admin socket, persist_config off и порядок forward_proxy). Не переноси отдельные глобальные настройки без ревью. `naiveproxy_domains` всё равно заполни для проверки DNS, email тоже.

**Режим raw — для доверенного своего конфига**: роль проверит синтаксис, но не гарантирует корректность авторизации, ACL, логирования или семантики маршрутов. Не используй блок `forward_proxy` без `basic_auth`. Сгенерированный вариант содержит ACL, блокирующий распространённые private/loopback/link-local сети, в том числе типичные cloud metadata адреса; для raw перенеси или добавь ACL самостоятельно. Это не заменяет egress firewall и правила конкретного облака.

## 3. Сеть и развёртывание

В панели хостинга и локальном firewall открой 80/tcp, 443/tcp, 443/udp (QUIC); оставь текущий SSH доступ. Не открывай 2019. Роль **по умолчанию не меняет firewall**. Если на VPS уже включён UFW, можешь задать `naiveproxy_manage_ufw: true`. Роль только добавит три разрешения; не включает UFW и не меняет SSH/default policy. Для nftables или других firewall настрой отдельно. Убедись, что исходящие DNS/HTTPS и нужные proxy destinations разрешены.

SSH использует стандартные ключи или `ssh-agent`. При нестандартном имени ключа выполни `ssh-add ~/.ssh/your_key` в запущенном агенте или передай `--private-key ~/.ssh/your_key`. При `Host key verification failed` подключись вручную и сверь fingerprint через консоль провайдера; не отключай host key checking. `sudo` входит в зависимости роли (при подключении не от root возможность sudo должна быть настроена заранее).

Перед миграцией проверь syntax check, inventory и SSH:

```bash
ansible-playbook playbook.yml --syntax-check --ask-vault-pass
ansible-inventory --graph --ask-vault-pass
ansible naiveproxy -m ping --ask-vault-pass
```

Сначала одна новая VPS:

```bash
ansible-playbook playbook.yml --limit proxy01 --ask-vault-pass
```

`--check` для fresh deployment намеренно не поддержан (нужен реальный бинарник для валидации). Повторный запуск предназначен для идемпотентной эксплуатации. Изменение конфига — reload; обновление бинарника или unit — restart (активные туннели могут оборваться). Роль делает preflight портов, но при наличии уже работающего нашего сервиса проверка занятости пропускается; не используй на shared VPS без проверки.

Версия Caddy зафиксирована на `v2.11.7-naive2` (проверен тег upstream). Артефакт `caddy-forwardproxy-naive.tar.xz`. Если `naiveproxy_sha256` пустой, контроллер запрашивает digest конкретного asset через GitHub Releases API; сам архив скачивается на VPS с проверкой SHA256. Это проверка целостности относительно GitHub, не независимая подпись. Рекомендуется вручную сверить релиз и зафиксировать digest в `group_vars/naiveproxy/main.yml`. Если API не возвращает digest, роль прервётся; не отключай проверку. Обновляй версию и SHA256 одновременно. Для повторных запусков без API зафиксируй digest. `list-modules` проверяет наличие `http.handlers.forward_proxy`.

### Опциональный сетевой профиль (BBR)

В `group_vars/naiveproxy/main.yml` выставь `naiveproxy_network_tuning: true` для обеих VPS или переопредели в `host_vars/<имя>/main.yml` для одной. По умолчанию профиль выключен, поскольку меняет параметры всего хоста. Значения из `roles/naiveproxy/defaults/main.yml`:

| sysctl | Значение |
| --- | --- |
| `net.core.default_qdisc` | `fq` |
| `net.ipv4.tcp_congestion_control` | `bbr` |
| `net.ipv4.tcp_wmem` | `4096 131072 67108864` |
| `net.ipv4.tcp_slow_start_after_idle` | `0` |

Профиль рассчитан на выделенные Linux VPS с поддержкой соответствующих модулей. 64 МиБ — верхний предел TCP autotuning, а не гарантированное выделение памяти на сокет; подбирай его по RTT, скорости и RAM. BBR влияет на TCP, не на QUIC. Сравни скорость и задержки до/после; прирост не гарантирован.

Применить только сетевые настройки (если профиль включён в переменных):

```bash
ansible-playbook playbook.yml --tags network --limit proxy01 --ask-vault-pass
```

Одноразовое включение без редактирования переменных: добавь `-e '{"naiveproxy_network_tuning":true}'` к команде. Роль устанавливает `kmod`, загружает модули, сверяет текущие sysctl, применяет отличающиеся значения и сохраняет их в `/etc/sysctl.d/99-naiveproxy.conf` и `/etc/modules-load.d/naiveproxy.conf`. Повторный запуск восстанавливает drift. Настройка не меняет живой qdisc интерфейса вручную и не перезапускает сеть. После плановой перезагрузки проверь дочерние очереди `mq` и новые TCP-соединения:

```bash
sysctl net.ipv4.tcp_congestion_control net.core.default_qdisc \
    net.ipv4.tcp_wmem net.ipv4.tcp_slow_start_after_idle
tc qdisc show
ss -tin '( sport = :443 )'
```

Переключение флага на `false` лишь пропускает задачи: уже применённые настройки не откатываются. Для отката восстанови ранее записанные значения sysctl и удали два файла профиля; перезагрузка обновит qdisc. Автоматического rollback сетевых параметров при ошибке нет. Не запускай на контейнерном VPS или shared host без проверки прав и поддержки ядра.

## 4. DNS, TLS и тесты

Снизь TTL старых A/AAAA заранее. После подготовки новой VPS переключи A на её IP. Проверь/удали старую AAAA, если IPv6 нет; CAA должна допускать ACME CA. В Cloudflare, если используется, — DNS only. Caddy получает сертификаты автоматически, отдельно certbot не нужен. Если запустить до переключения DNS, первая попытка ACME может не удаться, Caddy повторит её; пока сертификат не получен, TLS-подключение не гарантируется. Если нужно минимизировать простой, перенеси рабочее TLS-хранилище перед cutover (см. ниже). Старый VPS держи доступным до теста.

```bash
ansible-playbook verify.yml --limit proxy01 --ask-vault-pass
```

Проверка выполняется на контроллере: DNS A должен указывать только на новый IPv4; запрос `curl --resolve` идёт именно на новый сервер с обычной проверкой TLS и ожидает `Welcome to nginx!`. AAAA проверяй отдельно; если своя страница — измени маркер в `verify.yml`. Не используй `curl -k` как критерий успеха. Проверка не тестирует прокси-авторизацию или QUIC.

Запусти старый NaiveProxy-клиент, затем проверь соединение через его локальный SOCKS5 (при стандартном порте):

```bash
curl --proxy socks5h://127.0.0.1:1080 https://example.com/
```

Проверь также клиент с неверными credentials: туннель не должен работать. Если используешь QUIC — проверь клиент с `quic://` отдельно. Сравни исходящий IP с новым VPS. Только после этих проверок повтори процедуру для proxy02 и отключи старые VPS.

### Автоматическое продление сертификатов

Caddy включает Automatic HTTPS благодаря домену в Caddyfile; `tls <email>` задаёт контакт ACME. Caddy сам выпускает и продлевает сертификаты заблаговременно, обновляя их без рестарта процесса. Отдельный Certbot, cron, systemd timer и повторный запуск Ansible для продления не нужны. Срок и окно продления зависят от CA; не следует рассчитывать на строго 90 дней.

Для ACME должны оставаться доступными корректный DNS, входящие порты 80/443 и исходящий HTTPS. TLS storage находится в `/var/lib/naiveproxy/.local/share/caddy/`; systemd разрешает запись в `/var/lib/naiveproxy`. Не удаляй это хранилище между развёртываниями.

```bash
journalctl -u naiveproxy --no-pager | grep -Ei 'maintenance|renew|certificate|acme'
openssl s_client -connect proxy1.example.com:443 \
    -servername proxy1.example.com </dev/null 2>/dev/null | \
    openssl x509 -noout -subject -issuer -dates
```

Замени пример домена на реальный. При проблемах с ACME проверь журналы и DNS; не отключай проверку TLS.

## 5. Эксплуатация

```bash
systemctl status naiveproxy
journalctl -u naiveproxy -n 100 --no-pager
journalctl -u naiveproxy -f
systemctl reload naiveproxy
systemd-analyze security naiveproxy.service
ss -lntup
```

- `/opt/naiveproxy/releases/` — root-owned бинарники, каталог `current` является symlink на выбранную версию.
- `/etc/naiveproxy/Caddyfile` — declarative config (изменяй исходники в Ansible).
- `/var/www/naiveproxy/index.html` — локальная страница в стиле Welcome to nginx, nginx не установлен. Не идентичная копия upstream HTML; можно заменить файлом с прежнего VPS.
- `/var/lib/naiveproxy/.local/share/caddy/` — данные Caddy, сертификаты и ACME.
- `/run/naiveproxy/admin.sock` — admin API, доступ только через каталог 0700, без TCP/2019.

При ошибке `validate` Ansible скрывает результат, чтобы не показать credentials. На сервере можешь проверить локально (не отправляй вывод без редактирования):

```bash
sudo -u naiveproxy -H /opt/naiveproxy/current/caddy validate \
  --config /etc/naiveproxy/.Caddyfile.candidate --adapter caddyfile
```

При первом deploy `current` ещё не создан — используй бинарник из соответствующего каталога `releases`. При failed reload роль восстанавливает прежний файл, если есть backup. Полного автоматического rollback после неудачного restart нет. При обновлении предварительно сними backup; предыдущий бинарник остаётся в releases. Для rollback восстанови прежний Caddyfile и unit (если менялись), переключи symlink `current` на прежний каталог через `ln -sfn`, выполни `systemctl daemon-reload && systemctl restart naiveproxy`. Верни прежние version/digest и конфиг в IaC, иначе следующий deploy повторит обновление.

## 6. Backup и следующая миграция

```bash
ansible-playbook backup.yml --limit proxy01 --ask-vault-pass
```

Архив с конфигами, unit, сайтом и TLS в `/var/backups/naiveproxy/` (root-only). Это локальный незашифрованный backup, не автоматическая offsite-копия. Скачай его по SSH на защищённое хранилище и зашифруй; на стороне VPS также настроить retention. Live tar не является атомарным snapshot, для консистентного переноса TLS лучше использовать snapshot или коротко остановить сервис. Плейбук рассчитан на пути по умолчанию.

Если переносишь сертификаты со старого screen/root запуска, найди именно Caddy data dir (обычно `/root/.local/share/caddy`, если XDG_DATA_HOME не переопределён). Скопируй содержимое в `/var/lib/naiveproxy/.local/share/caddy/` на новом VPS до запуска Caddy, безопасным каналом; поменяй владельца рекурсивно на `naiveproxy:naiveproxy`, сохрани ограниченные права. Не копируй config/autosave из старого root-профиля. При остановленном новом сервисе можно восстановить TLS data после первого deploy и до DNS cutover. Проверь права и перезапусти. Если старые домены сохранены и допустим короткий перерыв, проще выпустить сертификаты заново.

## Изменения (17.12.2026)

- Добавлена зависимость `sudo`: исправляет выполнение валидации Caddyfile от service user на минимальном Debian.
- Добавлен опциональный сетевой профиль BBR/fq, его персистентность и отдельный тег `network`.
- Описан автоматический цикл продления TLS и диагностика SSH/ACME.
- Реальные домены заменены на примеры для публичного репозитория. Секреты и реальные IP не включены.

## Источники и проверка

- https://github.com/klzgrad/naiveproxy — canonical server config, `:443` первым.
- https://github.com/klzgrad/forwardproxy/releases/tag/v2.11.7-naive2 — закреплённый upstream release.
- https://github.com/caddyserver/forwardproxy — документация ACL.
- https://caddyserver.com/docs/caddyfile/options — admin socket и persist_config.
- https://github.com/caddyserver/dist/blob/master/init/caddy.service — reference unit.

- https://github.com/klzgrad/naiveproxy/wiki/Performance-Tuning — исходные рекомендации по TCP.
- https://caddyserver.com/docs/automatic-https — выпуск и продление сертификатов.

Базовое развёртывание с исправлением `sudo` прошло на одной Debian VPS; новая версия архива и сетевой профиль на живой VPS повторно не проверялись. В среде подготовки проверены YAML и рендеринг шаблонов, но нет Ansible/Caddy для полноценного syntax-check и интеграционных тестов. Реальный цикл продления TLS ещё не наблюдался. Роль не претендует на production-tested на всех поддерживаемых ОС.
