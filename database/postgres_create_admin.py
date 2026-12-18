
import os
import psycopg
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv

load_dotenv()
name = input("Enter admin name: ").strip()
email = input("Enter admin email: ").strip().lower()
password = input("Enter admin password: ")

if not name or not email or len(password) < 8:
    print("Please enter valid details. Password must be at least 8 characters.")

else:
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        print("DATABASE_URL environment variable is missing.")

    else:
        try:
            with psycopg.connect(database_url) as connection:
                connection.execute(
                    """
                    INSERT INTO users (name, email, password, role)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (name, email, generate_password_hash(password), "admin")
                )

            print("Admin account created successfully!")

        except psycopg.errors.UniqueViolation:
            print("This email is already registered.")

        except Exception as error:
            print("Admin creation failed:", error)
