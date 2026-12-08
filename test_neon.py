import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

database_url = os.getenv("DATABASE_URL")

if not database_url:
    print("DATABASE_URL not found in .env file")
else:
    try:
        conn = psycopg.connect(database_url)
        print("Neon Database Connected Successfully!")
        conn.close()

    except Exception as e:
        print("Database Connection Failed!")
        print(e)