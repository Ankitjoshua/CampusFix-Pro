
import sqlite3
from werkzeug.security import generate_password_hash

name = input("Enter admin name: ").strip()
email = input("Enter admin email: ").strip().lower()
password = input("Enter admin password: ")

if not name or not email or len(password) < 8:
    print("Please enter valid details. Password must be at least 8 characters.")
else:
    connection = sqlite3.connect("database/campusfix.db")

    try:
        connection.execute(
            """
            INSERT INTO users (name, email, password, role)
            VALUES (?, ?, ?, ?)
            """,
            (name, email, generate_password_hash(password), "admin")
        )

        connection.commit()
        print("Admin account created successfully!")

    except sqlite3.IntegrityError:
        print("This email is already registered.")

    finally:
        connection.close()
