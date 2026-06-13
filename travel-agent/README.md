# Агент-планировщик путешествий

Учебный агент, который подбирает рейсы, отели и пакетные туры под состав группы, бюджет и предпочтения путешественников, и умеет перестраивать план при изменении вводных.


## Быстрый старт

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Собрать SQLite из CSV (один раз, после клонирования)
python scripts/csv_to_sql.py

# Прогнать тесты data/tools-слоя
pytest tests/ -v
```

После csv_to_sql.py появится data/travelers/travelers.sqlite, этот файл в гит не коммитится каждый собирает его локально.