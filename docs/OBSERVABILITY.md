# Наблюдаемость (ЛР8): журналы, метрики, панель, оповещения

Что происходит с системой, видно без входа в контейнеры:

```
приложение ──JSON-журнал──> docker logs                   (кто, что, с каким результатом)
     │
     └──/metrics──> Prometheus ──> Grafana                (панель «Городская Дума»)
node-exporter ──┘        │
cadvisor ───────┘        └──> правила alerts.yml ──> вкладка Alerts, панель «Активные оповещения»
```

Что делать при срабатывании — [`RUNBOOK.md`](RUNBOOK.md). Сценарий защиты —
[`LR8_DEFENSE.md`](LR8_DEFENSE.md).

## 1. Журналы

Каждое событие — одна строка JSON на stdout контейнера (`docker logs`,
`make logs`). Код: `app/observability/logs.py`, `middleware.py`.

```json
{"time": "2026-12-01T10:15:02.418+00:00", "level": "INFO", "event": "http_request",
 "request_id": "6f1c9b0e4d2a4c37b1e0a8f5d3c2b190", "logger": "city_duma",
 "method": "PATCH", "path": "/meetings/12/status", "route": "/meetings/{meeting_id}/status",
 "status": 409, "result": "client_error", "duration_ms": 8.41, "client": "172.18.0.1"}
```

| Поле | Что это |
|---|---|
| `time` | время в UTC с миллисекундами |
| `level` | `DEBUG`, `INFO`, `WARNING` (4xx), `ERROR` (5xx) |
| `event` | тип события (таблица ниже) |
| `request_id` | идентификатор запроса: из заголовка `X-Request-ID` или новый; возвращается в ответе тем же заголовком и попадает во все записи этого запроса |
| `method`, `path` | метод и адрес операции (**без** строки запроса `?…`) |
| `route` | шаблон маршрута — по нему удобно группировать |
| `status`, `result` | код и результат: `success`, `client_error`, `server_error`, `exception` |
| `duration_ms` | длительность обработки |

| `event` | Когда |
|---|---|
| `app_started`, `app_stopping` | запуск (с версией, коммитом, окружением) и штатная остановка |
| `http_request` | каждый запрос; успешные `/health`, `/ready`, `/metrics` — на уровне DEBUG, чтобы опросы не забивали журнал |
| `db_unavailable` | `/ready` или `/metrics` не смогли выполнить `SELECT 1` |
| `quorum_rejected` | попытка провести заседание без кворума (сколько присутствует, сколько нужно) |
| `log` | прочие сообщения (например, uvicorn) |

Ответ 500 из-за необработанного исключения содержит `request_id`, а
полный стек этого запроса — в журнале (`"result": "exception"`).

Уровень журнала: переменная `LOG_LEVEL` (по умолчанию `INFO`).

### Секреты в журнал не попадают

- Тела запросов, строки запроса и заголовки (`Authorization`, `Cookie`) не
  журналируются вообще.
- Поля с секретными именами (`password`, `token`, `secret`, `api_key`,
  `authorization`, `database_url`, ...) заменяются на `***` целиком.
- В тексте (сообщения, ошибки, адрес) маскируются пароль в строке
  подключения (`postgresql://duma:***@db`), `Bearer ...` и пары
  `password=...`, `token: ...`.
- Каждое маскирование увеличивает `app_log_redactions_total` и вызывает
  оповещение `SecretInLogs`: значение скрыто, но источник нужно найти.

Правила покрыты тестами `tests/unit/test_observability_logs.py`.

## 2. Метрики приложения

`GET /metrics`, текстовый формат Prometheus. Код: `app/observability/metrics.py`
(свой небольшой реестр — без новой зависимости) и `instruments.py`.

| Метрика | Тип | Что показывает (п.4 задания) |
|---|---|---|
| `http_requests_total{method,route,status}` | counter | запросы и ошибки (`status=~"5.."`) |
| `http_request_duration_seconds{method,route}` | histogram | время ответа (p50/p95/p99) |
| `http_requests_in_progress` | gauge | нагрузка в моменте |
| `app_unhandled_exceptions_total{route}` | counter | ошибки кода |
| `app_info{version,commit,environment}` | gauge | какая версия запущена |
| `app_db_up` | gauge | состояние: доступна ли БД |
| `process_start_time_seconds` | gauge | состояние: перезапуски |
| `app_memory_usage_bytes`, `app_memory_limit_bytes` | gauge | память контейнера и `mem_limit` (cgroup) |
| `app_log_redactions_total` | counter | попытки записать секрет в журнал |
| `duma_meetings{status}` | gauge | **предметная**: заседания по статусам |
| `duma_quorum_rejections_total` | counter | **предметная**: попытки провести заседание без кворума |

В метке `route` — шаблон (`/meetings/{meeting_id}`), а не настоящий адрес:
иначе каждый id создавал бы новый временной ряд.

### Служебные адреса

| Адрес | Назначение |
|---|---|
| `/health` | жив ли процесс (liveness). По нему Docker решает, здоров ли контейнер |
| `/ready` | готово ли обслуживать запросы (readiness): проверяет БД, иначе 503. Добавлен после [INCIDENT-001](incidents/INCIDENT-001-db-down-health-ok.md) и проверяется в `make release-check` |
| `/version` | версия и коммит (ЛР6) |
| `/metrics` | метрики для Prometheus |

## 3. Сбор метрик и панель

Конфигурация — в `monitoring/` (п.10):

| Файл | Что |
|---|---|
| `compose.monitoring.yaml` | Prometheus, Grafana, node-exporter, cAdvisor; точные версии образов, лимиты, healthcheck |
| `prometheus/prometheus.yml` | что собирать: `app:8000`, `node-exporter:9100`, `cadvisor:8080` |
| `prometheus/alerts.yml` | правила обнаружения проблем |
| `prometheus/alerts.test.yml` | тесты правил для `promtool` |
| `grafana/provisioning/` | источник данных и подключение панелей |
| `grafana/dashboards/city-duma.json` | панель «Городская Дума» |

Prometheus подключается к сети приложения (`APP_NETWORK` = `<compose-проект>_frontend`)
и забирает метрики изнутри, поэтому открывать `/metrics` наружу не нужно.

**Локально** (после `make container-up`):
```
cp monitoring/.env.example monitoring/.env      # задайте GRAFANA_ADMIN_PASSWORD
make monitoring-up
```
Grafana — http://127.0.0.1:3000 (admin / пароль из `.env`), Prometheus — http://127.0.0.1:9090.

**На серверах** — Ansible, роль `monitoring` (ЛР7): `make infra-apply ENV=staging`.
Роль копирует `monitoring/` в `/srv/city-duma-monitoring`, записывает `.env`
с паролем Grafana из vault (`vault_grafana_admin_password`), поднимает стек и
проверяет, что Prometheus действительно получает метрики приложения.
Порты 3000 и 9090 firewall пропускает только из сети администрирования.

### Панель «Городская Дума»

| Строка | Панели (п.7 задания) |
|---|---|
| Доступность | приложение, БД, версия, перезапуски, активные оповещения и их список |
| Нагрузка | запросы в секунду по маршрутам, запросы в обработке |
| Ошибки | доля 5xx, ответы по кодам, необработанные исключения |
| Время ответа | p50/p95/p99, p95 по маршрутам |
| Ресурсы | CPU, память и диск хоста, память приложения и лимит, память и CPU контейнеров |
| Предметная область | заседания по статусам, отклонённые без кворума, замаскированные секреты |

Панель загружается из файла. Изменения через интерфейс не сохраняются:
правьте JSON и делайте MR.

## 4. Правила обнаружения проблем

| Правило | Условие | Важность |
|---|---|---|
| `AppDown` | `up{job="app"} == 0` 1 мин | critical |
| `AppDatabaseDown` | `app_db_up == 0` 1 мин | critical |
| `AppHighErrorRate` | доля 5xx > 5% 5 мин | warning |
| `AppUnhandledExceptions` | были необработанные исключения за 5 мин | warning |
| `AppSlowResponses` | p95 > 1 с 5 мин | warning |
| `AppRestarted` | процесс перезапускался за 15 мин | warning |
| `AppMemoryNearLimit` | память > 90% лимита 2 мин | warning |
| `SecretInLogs` | было маскирование секрета за 10 мин | warning |
| `HostDiskSpaceLow` | свободно < 10% 5 мин | critical |
| `MonitoringTargetDown` | экспортер не отвечает 5 мин | warning |

Сработавшие правила видны в Prometheus (*Alerts*) и на панели Grafana
(«Активные оповещения»). У каждого есть ссылка на раздел `RUNBOOK.md`.

## 5. Проверки конфигурации наблюдаемости

Ошибка в мониторинге не должна обнаружиться только во время инцидента:

| Проверка | Где | Что ловит |
|---|---|---|
| `promtool check config` / `check rules` | CI `monitoring:check`, `make monitoring-check` | синтаксис `prometheus.yml`, `alerts.yml` |
| `promtool test rules alerts.test.yml` | там же | каждое правило срабатывает на своём сценарии и молчит в норме |
| `tests/unit/test_monitoring_config.py` | `make test` | панель и правила используют только существующие метрики; у каждого правила есть тест и раздел RUNBOOK; контейнеры мониторинга с точными версиями, лимитами, healthcheck; пароль Grafana — только из переменной |
| CODEOWNERS | `guard:critical-files` | изменения `monitoring/` и `app/observability/` — с одобрения владельца |

## 6. Снимок состояния до и после выпуска

```
make snapshot STAGING_URL=http://192.168.58.139:8800 PROMETHEUS_URL=http://192.168.58.139:9090 \
     SNAPSHOT_LABEL=before-v0.8.0
```
Сохраняет `docs/releases/<время>-<метка>.md`: версия, `/health`, `/ready`,
метрики приложения, доля ошибок и p95 за 15 минут, перезапуски,
сработавшие оповещения. Снимки «до» и «после» прикладываются к MR выпуска.
