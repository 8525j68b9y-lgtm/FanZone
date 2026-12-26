"""
Добавляет недостающие колонки в существующую SQLite-базу,
чтобы она соответствовала текущим моделям SQLAlchemy.
Запускать ОДИН РАЗ перед стартом сервера.
"""
from sqlalchemy import inspect, text
from database import engine, Base
import models  # важно: импортируем, чтобы все таблицы зарегистрировались в Base.metadata


def add_missing_columns():
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            # Таблицы нет — create_all создаст её сам, пропускаем
            continue

        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        model_cols = {c.name for c in table.columns}

        missing = model_cols - existing_cols
        if not missing:
            continue

        for col_name in missing:
            col = table.columns[col_name]
            # Определяем SQL-тип для SQLite
            try:
                col_type = col.type.compile(dialect=engine.dialect)
            except Exception:
                col_type = "TEXT"

            # SQLite не любит ADD COLUMN с UNIQUE/PRIMARY KEY — добавляем без них
            # (уникальность/индекс потом можно навесить отдельно)
            sql = f'ALTER TABLE "{table_name}" ADD COLUMN "{col_name}" {col_type}'

            with engine.begin() as conn:
                conn.execute(text(sql))
            print(f"[MIGRATE] {table_name}.{col_name} — добавлена ({col_type})")

            # Если у колонки есть index=True — создаём индекс
            if getattr(col, "index", False):
                idx_name = f"ix_{table_name}_{col_name}"
                try:
                    with engine.begin() as conn:
                        conn.execute(text(
                            f'CREATE INDEX IF NOT EXISTS "{idx_name}" '
                            f'ON "{table_name}" ("{col_name}")'
                        ))
                    print(f"[MIGRATE] индекс {idx_name} создан")
                except Exception as e:
                    print(f"[MIGRATE] не удалось создать индекс {idx_name}: {e}")

            # Если unique=True — пробуем уникальный индекс
            if getattr(col, "unique", False):
                uq_name = f"uq_{table_name}_{col_name}"
                try:
                    with engine.begin() as conn:
                        conn.execute(text(
                            f'CREATE UNIQUE INDEX IF NOT EXISTS "{uq_name}" '
                            f'ON "{table_name}" ("{col_name}")'
                        ))
                    print(f"[MIGRATE] уникальный индекс {uq_name} создан")
                except Exception as e:
                    print(f"[MIGRATE] не удалось создать уник. индекс {uq_name}: {e}")


if __name__ == "__main__":
    print("Проверяю схему базы…")
    add_missing_columns()
    print("Готово. Теперь можно запускать сервер: python -m uvicorn main:app --reload")