# mini-vcs — ЛР №5 (вариант 5)

Продолжение ЛР №4. Т1 — фиксация версий; Т2 — сравнение; Т3 — ветвление и слияние. 1000 экспериментальных записей, три линейные регрессии и веб-страница цифрового двойника. Набор измерен на контролируемых искусственных текстах реальными функциями ObjectStore.put, MyersDiff.compute и ThreeWayMerger.merge3 (медиана 3 повторов). Это время ядер, не полный HTTP и не SLA. Т1: запись новых объектов, Т3: чистое слияние текстов без конфликтов. 799/201 после разделения каждого ядра 80/20. Живая HTTP-телеметрия Prometheus выводится отдельно. Рекомендация в интерфейсе детерминированная, а не чат-LLM. AI-ассистент применялся при разработке (ChatGPT).

## Windows PowerShell

Распаковать файлы в существующую папку mini-vcs, сохранив .git и Docker-тома. Запустить Docker Desktop.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe -m pytest test_main.py test_twin.py -v
.\.venv\Scripts\python.exe -m pytest test_integration.py -v
docker compose up -d --build --wait
docker compose ps
docker compose exec -T api python -u load_demo.py
docker compose exec -T api python verify_lab5.py
```

Модель и датасет включены. train_model.py повторно обучает их на том же CSV. Для собственного нового замера можно дополнительно запустить `collect_data.py`, затем `train_model.py`; значения метрик изменятся. Не делайте это, если хотите воспроизвести таблицу отчёта. Сбор измерений использует временный каталог для ObjectStore.

Открыть http://localhost:8000/twin, выбрать Т1, Т2, Т3; http://localhost:8000/docs содержит POST /predict. Ввести `{"core":"T2","files":6,"lines_per_file":120,"edits_per_file":12}`. После нагрузки и очередного сбора метрик обновить телеметрию на странице. Не использовать `docker compose down -v` — это удаляет данные предыдущих работ.

Публикация: `git status`, `git add .`, `git commit -m "Lab 5: digital twin and regression"`, `git push`. Проверить Actions.

## Скриншоты
1. train_model.py — 3 строки R2/MAE/RMSE, MODEL READY.
2. pytest — 16 passed и интеграционные 3 passed.
3. docker compose ps — 4 сервиса.
4. verify_lab5.py — три HTTP 200, 422, LAB5 PREDICTION PASSED.
5. /twin — прогноз и график для Т1, Т2, Т3 (три скриншота); телеметрия, если получена.
6. GitHub Actions — Success.

## Ограничения
Прогноз применим только к диапазонам обучающего эксперимента и измеряемым операциям; не гарантирует время на PostgreSQL, в иной среде или при конфликте. Т1 не моделирует транзакцию коммита целиком. Эмпирический диапазон основан на 90-м процентиле абсолютных остатков обучения и не является формальным доверительным интервалом.
