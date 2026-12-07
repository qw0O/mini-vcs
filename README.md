# mini-vcs — ЛР №3, вариант 5

Учебный REST-прототип: Т1 фиксация версий, Т2 сравнение, Т3 ветвление и слияние.
Python 3.12, FastAPI, Pydantic, SQLAlchemy; PostgreSQL в Docker, SQLite для локального запуска без Docker. Метаданные в БД, неизменяемые объекты SHA-1 в `data/<id>/.vcs/objects`. Рабочая директория виртуальная (JSON-пути и текст через API). CLI и метрики не реализованы в этой работе. Прототип рассчитан на последовательные запросы в доверенной локальной среде; нет аутентификации, полноценного Git-формата, разрешения конфликта вручную или распределённого push/pull. После конфликта предусмотрен abort.

## Запуск (Windows PowerShell)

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
В другом окне: `python demo.py`. Автотесты: `.\.venv\Scripts\python.exe -m pytest -v`. Это не заменяет подтверждение PostgreSQL/Docker.

## GitHub Actions

Архив проекта содержит историю Git в скрытом каталоге `.git` (учебные коммиты сделаны при разработке, имя автора Lab 3 development). Создайте пустой репозиторий `mini-vcs` в своём GitHub без README, лицензии и .gitignore. В каталоге проекта:

```powershell
git log --oneline
git remote add origin https://github.com/ВАШ_ЛОГИН/mini-vcs.git
git push -u origin main
```

Авторизуйтесь на GitHub самостоятельно. В репозитории вкладка Actions → CI/CD Pipeline → последний запуск. Снимите экран трёх успешных этапов lint, test, build; если ошибка — пришлите лог. Не присылайте пароли и токены. Укажите ссылку на репозиторий для отчёта (если закрытый, достаточно скриншотов).

## API

Все операции, кроме `/repos`, `/repos/{repo_id}` и `/health`, используют параметр `repo_id` в query. POST `/add`: `{"files":{"demo.txt":"text\n"}}`; POST `/commits`: `{"message":"Initial"}`; POST `/branches`: `{"name":"feature","ref":"HEAD"}`; POST `/checkout`: `{"ref":"feature"}`; POST `/merge`: `{"name":"feature"}`. GET `/diff`: `a=HEAD&b=WORK` или две ветки/SHA. POST `/merge/abort` без тела. GET `/tree` — граф коммитов и веток. Swagger содержит полный список 16 операций. Все ошибки имеют HTTP-статус и JSON detail.
