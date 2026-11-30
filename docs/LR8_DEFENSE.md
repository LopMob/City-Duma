# ЛР8: соответствие заданию и сценарий защиты

Устройство — [`OBSERVABILITY.md`](OBSERVABILITY.md), действия при сбоях —
[`RUNBOOK.md`](RUNBOOK.md).

## Соответствие пунктам задания

| № | Требование | Где реализовано |
|---|---|---|
| 1 | Структурированные журналы | JSON на stdout: `app/observability/logs.py` |
| 2 | Время, уровень, тип события, адрес, результат, id запроса | поля `time`, `level`, `event`, `method`/`path`/`route`, `status`/`result`, `request_id` (`middleware.py`); заголовок `X-Request-ID` |
| 3 | Без паролей, токенов, секретов | маскирование по именам полей и в тексте; тела, строка запроса и заголовки не пишутся; тесты `test_observability_logs.py`; метрика и оповещение `SecretInLogs` |
| 4 | Метрики запросов, ошибок, времени ответа, состояния, предметная | `/metrics`: `http_requests_total`, `app_unhandled_exceptions_total`, `http_request_duration_seconds`, `app_db_up`/`app_info`/`process_start_time_seconds`/память; `duma_meetings`, `duma_quorum_rejections_total` |
| 5 | Система сбора метрик и панель | Prometheus + Grafana: `monitoring/compose.monitoring.yaml`; на серверах — роль Ansible `monitoring` |
| 6 | Инфраструктурные метрики | node-exporter (хост), cAdvisor (контейнеры) |
| 7 | Панель доступности, нагрузки, ошибок, времени ответа, ресурсов, предметной метрики | `monitoring/grafana/dashboards/city-duma.json`, 6 строк |
| 8 | Правило обнаружения проблемы | 10 правил `monitoring/prometheus/alerts.yml` с тестами `alerts.test.yml` |
| 9 | Инструкция диагностики и восстановления | `docs/RUNBOOK.md` |
| 10 | Конфигурация наблюдаемости в репозитории | `monitoring/`, `ansible/roles/monitoring`, проверки в CI |
| 11 | Итоговое изменение через полный процесс | предпросмотр кворума, `docs/tasks/ISSUE-9-quorum-preview.md`, раздел «Итоговый выпуск» |
| 12 | Состояние до и после выпуска | `make snapshot` → `docs/releases/` |
| 13 | Проблема → компонент → причина по журналам и метрикам → восстановление | сценарии ниже; `docs/incidents/INCIDENT-001-db-down-health-ok.md` |
| 14 | Изменение процесса после инцидента | INCIDENT-001: `/ready`, `app_db_up`, `AppDatabaseDown`, `/ready` в проверке релиза, тесты |
| 15 | Барьеры против непроверенного изменения | раздел «Барьеры» |

## Подготовка

1. На staging (и, если есть, production) выполнен `make infra-apply ENV=...`:
   стек мониторинга поднят. В `vault.yml` добавлен `vault_grafana_admin_password`
   (`make infra-vault ENV=...`).
2. Открыты: Grafana http://192.168.58.139:3000 (панель «Городская Дума»),
   Prometheus http://192.168.58.139:9090/alerts, терминал сервера с
   переменными из `RUNBOOK.md` §0, *Build → Pipelines* в GitLab.
3. На панели всё зелёное: приложение и БД доступны, активных оповещений 0.

Сценарии 3 (диск) и 8 (порт) лучше показывать на production-ВМ: на staging
рядом работает GitLab, ему тоже нужно место на диске.

## Итоговый выпуск (п.11–12)

Функция — предпросмотр кворума `GET /meetings/{id}/quorum` (ISSUE-9).

1. **До выпуска** — снимок:
   ```
   make snapshot SNAPSHOT_LABEL=before-quorum-preview
   ```
2. **Задача → ветка → локальные проверки:** `docs/tasks/ISSUE-9-quorum-preview.md`,
   ветка `feature/quorum-preview`, `make verify` (ruff, black, bandit, тесты).
3. **MR → CI:** pipeline MR проходит все стадии, включая `monitoring:check`
   и `guard:critical-files` (нужно одобрение владельца).
4. **Слияние → образ → развёртывание → проверка:** pipeline `main`:
   `build:image` → `publish:image` → `deploy:staging` → `verify:staging`
   (`/health`, `/ready`, `/version`, сценарий).
5. **Проверка функции:**
   `curl http://192.168.58.139:8800/meetings/<id>/quorum`.
6. **После выпуска** — снимок и тег:
   ```
   make snapshot SNAPSHOT_LABEL=after-quorum-preview
   ```
   В снимке «после» другая версия, `/ready` = 200, ошибок нет. Оба файла из
   `docs/releases/` — в отдельный MR (или в описание MR выпуска). Затем тег
   `v0.8.0` от `main`.

## Сценарии проверки

В каждом сценарии: **обнаружить** (панель, оповещение), **определить
компонент**, **подтвердить причину** журналом и метрикой, **восстановить**,
**проверить** (`make release-check`). Переменные `$APP`, `$DB`, `$DIR` — из
`RUNBOOK.md` §0.

### 1. Остановка базы данных

```
docker stop $DB
```
- панель: «База данных доступна» — НЕТ, «Приложение доступно» — ДА;
- `curl -i <адрес>/ready` → 503, `/health` → 200: процесс жив, сломана зависимость;
- журнал: `docker logs --since 5m $APP 2>&1 | grep db_unavailable`;
- через минуту — `AppDatabaseDown` (firing), при запросах к API ещё `AppHighErrorRate`.

Восстановление: `docker start $DB`, через 10–20 секунд `/ready` = 200.
Это и есть INCIDENT-001: до ЛР8 здесь всё выглядело «здоровым».

### 2. Неверная конфигурация

```
sudo sed -i 's/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=wrong/' $DIR/.env
sudo -iu deploy env DEPLOY_DIR=$DIR COMPOSE_PROJECT=$P $DIR/deploy.sh deploy "$(cat $DIR/state/current)"
```
- `deploy.sh` останавливается с ошибкой (миграции не могут подключиться);
- журнал БД: `docker logs --tail 20 $DB` — `password authentication failed`,
  а сам пароль ни в каком журнале не виден;
- `make infra-check ENV=staging` показывает, что `.env` отличается от эталона.

Восстановление: `make infra-apply ENV=staging` — `.env` из шаблона и vault,
контейнеры пересозданы.

### 3. Нехватка места на диске

```
avail=$(df --output=avail -B1 / | tail -1); size=$(df --output=size -B1 / | tail -1)
sudo fallocate -l $(( avail - size / 20 )) /var/tmp/city-duma-fill.img     # оставить ~5%
df -h /
```
- панель «Свободно на диске» < 10%, через 5 минут — `HostDiskSpaceLow` (critical).

Восстановление: `sudo rm /var/tmp/city-duma-fill.img`, `df -h /`, оповещение гаснет.

### 4. Перезапуск контейнера

```
docker restart $APP
```
- `AppRestarted`, «Перезапуски за час» = 1;
- журнал: `app_stopping`, затем `app_started` — штатная остановка;
- `docker inspect $APP --format '{{.State.OOMKilled}}'` → `false`.

Восстановление не требуется: убедиться, что `/ready` = 200.

### 5. Превышение ограничения памяти

```
echo 'APP_MEM_LIMIT=20m' | sudo tee -a $DIR/.env
sudo -iu deploy env DEPLOY_DIR=$DIR COMPOSE_PROJECT=$P $DIR/deploy.sh deploy "$(cat $DIR/state/current)"
```
- контейнер убивается ядром и перезапускается: `AppRestarted` / `AppDown`;
- `docker inspect $APP --format 'OOM={{.State.OOMKilled}} restarts={{.RestartCount}}'`;
- `sudo dmesg | grep -i oom` — `Memory cgroup out of memory`.

Восстановление: `make infra-apply ENV=staging` — лимит из `app_mem_limit` (ЛР7).

### 6. Ошибка новой версии

В ветке испортить правило кворума:
```
git checkout -b demo/broken-quorum
sed -i 's|required = total_members // 2 + 1|required = total_members // 2|' app/crud.py
make test
```
- падают `test_quorum_boundaries` и `test_quorum_preview`: ошибка не дойдёт до MR;
- если отправить MR — pipeline красный, слияние и публикация образа невозможны;
- если ошибка всё же попала на staging (`ROLLBACK_TO` на неудачную версию) —
  `verify:staging` красный, `mark-good` не выполняется, 5xx видны на панели.

Восстановление: `rollback:staging` к последней проверенной версии (ЛР6),
исправление через MR. Ветку `demo/broken-quorum` удалить.

### 7. Нарушение прав доступа

```
sudo chmod 000 $DIR/.env
```
- следующее развёртывание (`deploy:staging` или `deploy.sh status`) останавливается:
  `.env` недоступен пользователю `deploy`;
- `make infra-check ENV=staging` показывает изменение прав.

Восстановление: `make infra-apply ENV=staging` — права `0600`, владелец `deploy`.

### 8. Недоступный порт

На production:
```
sudo iptables -I CITY-DUMA-DOCKER 1 -p tcp -m conntrack --ctorigdstport 8000 -j DROP
```
- снаружи `make release-check STAGING_URL=http://192.168.58.140:8000` и браузер не открываются;
- **но** `up{job="app"}` = 1 и `/ready` изнутри = 200 (`docker exec $APP python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/ready').read())"`):
  приложение исправно, сломан путь до него — сеть или firewall;
- `sudo city-duma-firewall check` → «Правила изменены вручную».

Восстановление: `sudo city-duma-firewall apply` (или `make infra-apply ENV=production`).
На staging то же через цепочку `DOCKER-USER` (порт 8800), снять: `sudo iptables -D DOCKER-USER 1`.

### 9. Ошибка служебной проверки

```
docker stop $DB
make release-check
```
- проверка релиза падает на шаге `/ready (база данных)` раньше сценария с
  данными — так её изменили после INCIDENT-001;
- в CI то же сделал бы `verify:staging`: выпуск не принимается.

Восстановление: `docker start $DB`, `make release-check` — зелёная.
Вариант с healthcheck Docker — сценарий 5: `docker inspect $APP --format '{{.State.Health.Status}}'`.

### 10. Утечка секрета в журнал

```
curl -s 'http://192.168.58.139:8800/deputies/password=Secret123' > /dev/null
docker logs --since 2m $APP 2>&1 | grep -c Secret123          # 0
docker logs --since 2m $APP 2>&1 | grep 'password=\*\*\*'      # адрес с маской
```
- секрет из адреса запроса замаскирован, `app_log_redactions_total` вырос;
- оповещение `SecretInLogs` и панель «Секреты, замаскированные в журнале»;
- в CI секреты в репозитории ловит `secrets` (gitleaks), а маскирование
  проверяют тесты `test_observability_logs.py`.

## Изменение процесса после инцидента (п.14)

INCIDENT-001 (`docs/incidents/`): БД остановлена, а `/health` и проверка
релиза считали систему здоровой. Добавлено:

- **проверка**: `/ready` (readiness), `make release-check` требует `/ready` = 200;
- **метрика**: `app_db_up`;
- **оповещение**: `AppDatabaseDown` + раздел RUNBOOK;
- **тесты**: API (`/ready` и метрика при упавшей БД), проверка релиза, правило `promtool`.

Ещё один барьер ЛР8: `monitoring:check` и `test_monitoring_config.py` — ошибка
в самом мониторинге (правило без теста, метрика, которой нет) не пройдёт MR.

## Барьеры (п.15)

**Автоматические** — непроверенное изменение физически не дойдёт до работающей системы:

| Барьер | Что не пропускает |
|---|---|
| защищённая `main` (ЛР5) | прямой `git push` — только слияние MR |
| `quality` (ruff, black) | плохо оформленный код |
| `test` (покрытие ≥ 40%) | ошибку логики (кворум, правила, журналы, метрики) |
| `migrations`, `backup` | миграцию, которая не применяется/не откатывается; нерабочий бэкап |
| `sast`, `deps-audit`, `secrets` | уязвимый код, уязвимые зависимости, секрет в репозитории |
| `build:image`, `container-check`, `image-scan` | образ, нарушающий политику ЛР4, уязвимости в образе |
| `infra:lint` (ЛР7) | открытые секреты Ansible, ошибки ролей |
| `monitoring:check`, `test_monitoring_config.py` (ЛР8) | сломанные правила оповещения и панели |
| `guard:critical-files` + CODEOWNERS | изменение CI, тестов, Dockerfile, Ansible, мониторинга без одобрения владельца; ослабление проверок, новые `# noqa` / `# nosec` |
| `publish:image` только после всех проверок | образ из непроверенного коммита |
| `deploy:staging` только из `main` и тегов, ключ — Protected | развёртывание из feature-ветки |
| `verify:staging` + `mark-good` (ЛР6, `/ready` — ЛР8) | выпуск, который не прошёл проверку, не становится «текущим» |
| `resource_group`, `flock` | два одновременных развёртывания |
| оповещения Prometheus | проблему после выпуска, которую не поймали проверки |

**Организационные**:

- MR одобряет другой участник команды (CODEOWNERS), а не автор;
- теги `v*` и защищённые переменные меняют только Maintainers;
- запрещено снижать пороги, отключать проверки и добавлять подавления
  без обоснования в MR (CONTRIBUTING.md);
- панели и правила меняются только через MR (Grafana не сохраняет правки из интерфейса);
- после каждого инцидента — разбор по образцу INCIDENT-001 и новый барьер.
