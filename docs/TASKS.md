# Разделение работы по команде (ЛР1)

Проект разбит на три задачи по сущностям. Каждая задача — отдельная
ветка и отдельный Pull Request в `main` по правилам из `CONTRIBUTING.md`.

| # | Участник | Сущности | Ветка | Статус |
|---|---|---|---|---|
| 1 | LopMob | `Deputy`, `Commission` | `feature/deputies-commissions` | готово, в `main` (PR #1) |
| 2 | NoName1226 | `CommissionMembership` + правило «один председатель» | `feature/commission-membership` | готово, в `main` (PR #3) |
| 3 | stepanstoliarzh | `Meeting`, `Attendance` + правило «кворум» | `feature/meetings-attendance` | готово, в `main` (PR #7, #9) |

Задачи #2 и #3 зависят от таблиц `deputies` и `commissions`, поэтому
начинались после слияния задачи #1. Задача #3 использует состав комиссий
из задачи #2 для проверки кворума.

Дополнительно: исправление `make verify` — Issue #4, PR #5 (NoName1226).

ЛР5 (CI): задача [`docs/tasks/ISSUE-5-ci.md`](tasks/ISSUE-5-ci.md), ветка
`feature/lab5-ci`.

Порядок работы над задачей описан в `CONTRIBUTING.md`.

## Чек-лист ЛР1

| # | Требование | Статус |
|---|---|---|
| 1–2 | Предметная область, назначение, пользователи, сценарии, правила | готово, `docs/TZ.md` |
| 3 | Техническое задание | готово по содержанию, `docs/TZ.md`; оформление по ГОСТ уточняется |
| 4 | Приложение с HTTP API, реляционной БД и веб-интерфейсом | готово |
| 5 | Не менее трёх связанных сущностей и содержательное правило | готово: пять сущностей, правила «один председатель» и «кворум» |
| 6 | Обработка некорректных запросов, `.env`, `/health` | готово |
| 7 | Репозиторий, README, `.gitignore`, `.env.example`, API.md, DATA_MODEL.md | готово |
| 8 | Задача → ветка → коммиты → PR → проверка | готово, PR #1, #3, #5, #7, #9 |
| 9 | Конфликт слияния | не сделано |
| 10 | Тег `v0.1.0` | не сделано |
| 11 | Правила внесения изменений | `CONTRIBUTING.md`, дорабатывается |

ЛР6 (CD): задача [`docs/tasks/ISSUE-6-cd.md`](tasks/ISSUE-6-cd.md), ветка
`feature/lab6-cd`.

ЛР7 (Ansible): задача [`docs/tasks/ISSUE-7-ansible.md`](tasks/ISSUE-7-ansible.md),
ветка `feature/lab7-ansible`.

ЛР8 (наблюдаемость): задача [`docs/tasks/ISSUE-8-observability.md`](tasks/ISSUE-8-observability.md);
итоговое изменение — [`docs/tasks/ISSUE-9-quorum-preview.md`](tasks/ISSUE-9-quorum-preview.md).
