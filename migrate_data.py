import sqlite3
import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

database_url = os.getenv("DATABASE_URL")

tables = {
    "users": """
        INSERT INTO users
        (id, fullname, email, phone, password, role, photo)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """,
    "registration_otps": """
        INSERT INTO registration_otps
        (id, fullname, email, phone, password, otp_hash, expires_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """,
    "complaints": """
        INSERT INTO complaints
        (id, title, description, location, status, email, created_at, photo)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
}

try:
    with sqlite3.connect(
        "file:scms.db?mode=ro", uri=True
    ) as local_conn:

        with psycopg.connect(database_url) as neon_conn:

            local_cursor = local_conn.cursor()

            with neon_conn.cursor() as neon_cursor:

                for table, insert_query in tables.items():

                    local_cursor.execute(
                        f"SELECT * FROM {table}"
                    )

                    records = local_cursor.fetchall()

                    if records:
                        neon_cursor.executemany(
                            insert_query, records
                        )

                    print(
                        f"{table}: {len(records)} records copied"
                    )

                for table in tables:
                    neon_cursor.execute(f"""
                        SELECT setval(
                            pg_get_serial_sequence(
                                '{table}', 'id'
                            ),
                            COALESCE(
                                (SELECT MAX(id) FROM {table}), 1
                            ),
                            EXISTS(
                                SELECT 1 FROM {table}
                            )
                        )
                    """)

    print("\nSCMS data migration completed successfully!")

except Exception as e:
    print("\nMigration failed!")
    print(e)