import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

database_url = os.getenv("DATABASE_URL")

try:
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cursor:

            tables = ["users", "registration_otps", "complaints"]

            print("SCMS Neon Database Records:")

            for table in tables:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"{table}: {count} records")

except Exception as e:
    print("Error:", e)