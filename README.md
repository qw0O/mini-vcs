# mini-vcs — ЛР №4, вариант 5

Учебный REST-прототип: Т1 фиксация версий, Т2 сравнение, Т3 ветвление и слияние.
Python 3.12, FastAPI, Pydantic, SQLAlchemy; PostgreSQL в Docker, SQLite для локального запуска без Docker. Метаданные в БД, неизменяемые объекты SHA-1 в `data/<id>/.vcs/objects`. Рабочая директория виртуальная (JSON-пути и текст через API). CLI не реализован; в ЛР №4 добавлены метрики Prometheus. Прототип рассчитан на последовательные запросы в доверенной локальной среде; нет аутентификации, полноценного Git-формата, разрешения конфликта вручную или распределённого push/pull. После конфликта предусмотрен abort.

## Запуск API (Windows PowerShell)

1. Установите Docker Desktop, Python 3.12 и Git; запустите Docker Desktop.
2. Откройте PowerShell в каталоге с Dockerfile.
3. Выполните `docker compose up -d --build --wait`, затем `docker compose ps`.
4. Откройте http://localhost:8000/docs и http://localhost:8000/health.
5. Выполните `python demo.py` (только стандартная библиотека, сервер должен работать).
6. Сохраните скриншоты Swagger, вывода demo (особенно diff, merge, abort), `docker compose ps` и Docker Desktop.
7. Остановка: `docker compose down` (тома сохраняются). Не используйте `-v`, если нужны данные.

## Без Docker (локальный режим SQLite)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn Rest:app --host 127.0.0.1 --port 8000
```
В другом окне: `python demo.py`. Автотесты без Docker: `.\.venv\Scripts\python.exe -m pytest test_main.py -v`. Это не заменяет подтверждение PostgreSQL/Docker.

## GitHub Actions

Продолжайте работу в существующем репозитории ЛР №3. Архив обновления не содержит `.git`, поэтому история и origin сохраняются. Если исходной папки нет, клонируйте свой репозиторий и скопируйте файлы архива поверх него. Команды публикации приведены ниже, в разделе ЛР №4.

## API

Все бизнес-операции, кроме `/repos`, `/repos/{repo_id}` и `/health`, используют параметр `repo_id` в query. POST `/add`: `{"files":{"demo.txt":"text\n"}}`; POST `/commits`: `{"message":"Initial"}`; POST `/branches`: `{"name":"feature","ref":"HEAD"}`; POST `/checkout`: `{"ref":"feature"}`; POST `/merge`: `{"name":"feature"}`. GET `/diff`: `a=HEAD&b=WORK` или две ветки/SHA. POST `/merge/abort` без тела. GET `/tree` — граф коммитов и веток. Swagger содержит полный список 16 операций. Все ошибки имеют HTTP-статус и JSON detail.

## ЛР №4 — тестирование и мониторинг
Выполнять в PowerShell из папки проекта. Использовать существующий Git-репозиторий, не удалять `.git` и тома. При обновлении распаковать архив поверх файлов ЛР №3.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest test_main.py -v --cov=Rest --cov=storage --cov=diff_engine --cov=merge_engine --cov=metrics --cov-report=term-missing --cov-report=html --cov-fail-under=80
.\.venv\Scripts\python.exe -m pytest test_integration.py -v
```

Интеграционные тесты требуют запущенный Docker Desktop; они создают отдельный PostgreSQL 16, не трогают БД приложения. Затем:

```powershell
docker compose up -d --build --wait
docker compose ps
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/metrics
```

Prometheus: http://localhost:9090/targets — fastapi UP. Grafana: http://localhost:3000 (admin/admin, локальная учебная среда; при запросе сменить пароль), Dashboards → Laboratory 4 → FastAPI Monitoring. Запустите генератор нагрузки после первого scrape (15 секунд):

```powershell
docker compose exec -T api python -u load_demo.py
```

Дашборд Last 15 minutes, обновление 5s; после запуска подождать 15–30 секунд, чтобы произошли очередные scrape. Ошибки 404 намеренные, конфликт merge с HTTP 200 учитывается отдельно в vcs_merge_total. Метрики /health и /metrics исключены из HTTP-счётчиков. В Prometheus запросы: `http_requests_total`, `vcs_merge_total`, `up{job="fastapi"}`. Графики latency/RPS требуют минимум двух scrape. Не удалять тома: `docker compose down` (без `-v`).

Публикация: `git status`, `git add .`, `git commit -m "Lab 4: tests and monitoring"`, `git push`. Проверьте Actions. Скриншоты: 10 тестов/coverage, 3 PostgreSQL теста, compose ps, Targets UP, Grafana 4 панели, LOAD PASSED и Actions. Локальная проверка подготовки: 10 тестов пройдены, покрытие 96%; Docker/Testcontainers/Grafana и обновлённый CI требуют фактического запуска.
