
import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

def create_postgres_database():

    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        print("DATABASE_URL environment variable is missing.")
        return

    try:
        with psycopg.connect(database_url) as connection:

            with connection.cursor() as cursor:

                # USERS TABLE
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        email TEXT UNIQUE NOT NULL,
                        password TEXT NOT NULL,
                        role TEXT NOT NULL
                        CHECK(role IN ('student', 'admin'))
                    )
                """)

                # ISSUES TABLE
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS issues (
                        id SERIAL PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        title TEXT NOT NULL,
                        category TEXT NOT NULL,
                        location TEXT NOT NULL,
                        priority TEXT NOT NULL,
                        description TEXT NOT NULL,
                        image TEXT,
                        status TEXT NOT NULL DEFAULT 'Pending',
                        resolution TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users(id)
                    )
                """)

                # FEEDBACK TABLE
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS feedback (
                        id SERIAL PRIMARY KEY,
                        issue_id INTEGER UNIQUE NOT NULL,
                        user_id INTEGER NOT NULL,
                        rating INTEGER NOT NULL
                        CHECK(rating BETWEEN 1 AND 5),
                        comment TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (issue_id) REFERENCES issues(id),
                        FOREIGN KEY (user_id) REFERENCES users(id)
                    )
                """)

        print("PostgreSQL database and all three tables created successfully!")

    except Exception as error:
        print("Database setup failed:", error)


if __name__ == "__main__":
    create_postgres_database()
