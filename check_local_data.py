import sqlite3

try:
    conn = sqlite3.connect("scms.db")
    cursor = conn.cursor()

    tables = ["users", "registration_otps", "complaints"]

    print("SCMS Local Database Records:")

    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"{table}: {count} records")

    conn.close()

except Exception as e:
    print("Error:", e)