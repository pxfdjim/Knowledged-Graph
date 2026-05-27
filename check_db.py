#!/usr/bin/env python3
import sqlite3, os

db_path = '/home/pengxf/jim/project/java/db.sqlite'
print(f"DB exists: {os.path.exists(db_path)}")
print(f"DB size: {os.path.getsize(db_path)} bytes")

conn = sqlite3.connect(db_path)
c = conn.cursor()

# List tables
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = c.fetchall()
print(f"\nTables: {tables}")

for (tbl,) in tables:
    c.execute(f"SELECT count(*) FROM [{tbl}]")
    cnt = c.fetchone()[0]
    print(f"  {tbl}: {cnt} rows")
    if cnt > 0:
        c.execute(f"SELECT * FROM [{tbl}] LIMIT 2")
        rows = c.fetchall()
        cols = [d[0] for d in c.description]
        print(f"    columns: {cols}")
        for r in rows:
            print(f"    -> {r[:5]}...")

# Create qa_history table if missing
c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='qa_history'")
if not c.fetchone():
    print("\n>>> Creating missing qa_history table...")
    c.execute("""CREATE TABLE qa_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT,
        answer TEXT,
        dataset_type TEXT,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    print(">>> qa_history table created!")

# Check Neo4j data summary
print("\n--- Neo4j check not possible from Python, see API tests ---")
conn.close()
