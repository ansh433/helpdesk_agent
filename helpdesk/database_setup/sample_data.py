import csv
from pathlib import Path

import psycopg
from argon2 import PasswordHasher

SAMPLE_DATA_FOLDER = Path(__file__).parent / "sample_data"

CsvRow = dict[str, str | None]


def replace_sample_data(connection: psycopg.Connection, demo_password: str) -> None:
    """Make the tables match the CSV files. Tickets people have raised are kept."""
    employees = read_csv_rows("employees.csv")

    with connection.transaction(), connection.cursor() as cursor:
        # Updated in place, not deleted, because tickets point to employees.
        cursor.executemany(
            """
            INSERT INTO employees (employee_id, full_name, email, phone, government_id, role)
            VALUES (%(employee_id)s, %(full_name)s, %(email)s, %(phone)s, %(government_id)s, %(role)s)
            ON CONFLICT (employee_id) DO UPDATE SET
                full_name = EXCLUDED.full_name,
                email = EXCLUDED.email,
                phone = EXCLUDED.phone,
                government_id = EXCLUDED.government_id,
                role = EXCLUDED.role
            """,
            employees,
        )

        cursor.execute("DELETE FROM leave_balances")
        cursor.executemany(
            """
            INSERT INTO leave_balances (employee_id, leave_type, entitled_days, used_days)
            VALUES (%(employee_id)s, %(leave_type)s, %(entitled_days)s, %(used_days)s)
            """,
            read_csv_rows("leave_balances.csv"),
        )

        cursor.execute("DELETE FROM assets")
        cursor.executemany(
            """
            INSERT INTO assets (asset_id, asset_type, model, serial_number, assigned_to)
            VALUES (%(asset_id)s, %(asset_type)s, %(model)s, %(serial_number)s, %(assigned_to)s)
            """,
            read_csv_rows("assets.csv"),
        )

        password_hasher = PasswordHasher()
        cursor.execute("DELETE FROM logins")
        cursor.executemany(
            "INSERT INTO logins (employee_id, password_hash) VALUES (%s, %s)",
            [
                (employee["employee_id"], password_hasher.hash(demo_password))
                for employee in employees
            ],
        )


def read_csv_rows(file_name: str) -> list[CsvRow]:
    with (SAMPLE_DATA_FOLDER / file_name).open(encoding="utf-8", newline="") as csv_file:
        return [
            {column: value or None for column, value in row.items()}
            for row in csv.DictReader(csv_file)
        ]
