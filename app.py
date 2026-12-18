
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PIL import Image, UnidentifiedImageError
from dotenv import load_dotenv

import sqlite3
import os
import uuid
import psycopg
from psycopg import IntegrityError
from psycopg.rows import dict_row


load_dotenv()


def using_postgres():
    return os.environ.get("USE_POSTGRES", "false").lower() == "true"


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "campusfix-local-development-key"
)

# IMAGE UPLOAD CONFIGURATION
app.config["UPLOAD_FOLDER"] = os.path.join(
    app.root_path, "static", "uploads"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


@app.errorhandler(413)
def file_too_large(error):
    flash("Image is too large. Please upload an image under 5 MB.")
    return redirect(url_for("report_issue"))


# DATABASE CONNECTION WRAPPER
class DatabaseConnection:

    def __init__(self, connection, postgres=False):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query, parameters=()):
        if self.postgres:
            query = query.replace("?", "%s")

        return self.connection.execute(query, parameters)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def get_db_connection():

    if using_postgres():

        database_url = os.environ.get("DATABASE_URL")

        if not database_url:
            raise RuntimeError("DATABASE_URL is not configured.")

        connection = psycopg.connect(
            database_url,
            row_factory=dict_row
        )

        return DatabaseConnection(connection, postgres=True)

    connection = sqlite3.connect(
        os.path.join(app.root_path, "database", "campusfix.db")
    )

    connection.row_factory = sqlite3.Row

    return DatabaseConnection(connection)


# DATABASE TEST ROUTE
@app.route("/test-db")
def test_db():

    connection = get_db_connection()

    if using_postgres():

        tables = connection.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
        """).fetchall()

        table_names = [row["table_name"] for row in tables]

    else:

        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()

        table_names = [row["name"] for row in tables]

    connection.close()

    return f"Database connected successfully! Tables: {table_names}"


# STUDENT REGISTRATION
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.")

        elif len(password) < 8:
            flash("Password must contain at least 8 characters.")

        elif password != confirm_password:
            flash("Passwords do not match.")

        else:

            connection = get_db_connection()

            try:

                hashed_password = generate_password_hash(password)

                connection.execute(
                    """
                    INSERT INTO users (name, email, password, role)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, email, hashed_password, "student")
                )

                connection.commit()

                flash("Account created successfully! You can now log in.")

            except (sqlite3.IntegrityError, IntegrityError):

                flash("This email is already registered.")

            finally:
                connection.close()

    return render_template("register.html")


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "")

        connection = get_db_connection()

        user = connection.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        connection.close()

        if (
            user
            and check_password_hash(user["password"], password)
            and user["role"] == selected_role
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_role"] = user["role"]

            flash("Login successful! Welcome to CampusFix Pro.")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("student_dashboard"))

        else:
            flash("Invalid email, password, or account type.")

    return render_template("login.html")


# ADMIN DASHBOARD
@app.route("/admin-dashboard")
def admin_dashboard():

    if "user_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("login"))

    if session.get("user_role") != "admin":
        flash("Access denied. Administrator privileges required.")
        return redirect(url_for("home"))

    connection = get_db_connection()

    issues = connection.execute("""
        SELECT
            issues.*,
            users.name AS student_name,
            users.email AS student_email,
            feedback.rating AS feedback_rating,
            feedback.comment AS feedback_comment
        FROM issues
        JOIN users ON issues.user_id = users.id
        LEFT JOIN feedback ON issues.id = feedback.issue_id
        ORDER BY issues.created_at DESC
    """).fetchall()

    stats = connection.execute("""
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END), 0) AS pending,
            COALESCE(SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END), 0) AS in_progress,
            COALESCE(SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END), 0) AS resolved
        FROM issues
    """).fetchone()

    connection.close()

    return render_template(
        "admin_dashboard.html",
        issues=issues,
        stats=stats
    )


# STUDENT DASHBOARD
@app.route("/student-dashboard")
def student_dashboard():

    if "user_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("login"))

    if session.get("user_role") != "student":
        flash("Access denied. Student privileges required.")
        return redirect(url_for("home"))

    connection = get_db_connection()

    user_id = session["user_id"]

    issues = connection.execute("""
        SELECT
            issues.*,
            feedback.rating AS feedback_rating,
            feedback.comment AS feedback_comment
        FROM issues
        LEFT JOIN feedback ON issues.id = feedback.issue_id
        WHERE issues.user_id = ?
        ORDER BY issues.created_at DESC
    """, (user_id,)).fetchall()

    stats = connection.execute("""
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END), 0) AS pending,
            COALESCE(SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END), 0) AS in_progress,
            COALESCE(SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END), 0) AS resolved
        FROM issues
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    connection.close()

    return render_template(
        "student_dashboard.html",
        issues=issues,
        stats=stats
    )


# REPORT AN ISSUE
@app.route("/report-issue", methods=["GET", "POST"])
def report_issue():

    if "user_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("login"))

    if session.get("user_role") != "student":
        flash("Only students can report issues.")
        return redirect(url_for("home"))

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "")
        location = request.form.get("location", "").strip()
        priority = request.form.get("priority", "")
        description = request.form.get("description", "").strip()

        if not all([title, category, location, priority, description]):
            flash("Please fill in all required fields.")
            return redirect(url_for("report_issue"))

        # HANDLE OPTIONAL IMAGE UPLOAD
        image = request.files.get("image")
        image_filename = None

        if image and image.filename:

            allowed_extensions = {
                "png": "PNG",
                "jpg": "JPEG",
                "jpeg": "JPEG",
                "webp": "WEBP"
            }

            original_filename = secure_filename(image.filename)

            if "." not in original_filename:
                flash("Invalid image filename.")
                return redirect(url_for("report_issue"))

            extension = original_filename.rsplit(".", 1)[1].lower()

            if extension not in allowed_extensions:
                flash("Only PNG, JPG, JPEG and WEBP images are allowed.")
                return redirect(url_for("report_issue"))

            try:

                uploaded_image = Image.open(image.stream)

                actual_format = uploaded_image.format
                uploaded_image.verify()

                if actual_format != allowed_extensions[extension]:
                    flash("The uploaded file does not match its image extension.")
                    return redirect(url_for("report_issue"))

                image.stream.seek(0)

            except (UnidentifiedImageError, OSError, ValueError):

                flash("Invalid or corrupted image. Please upload a genuine image.")
                return redirect(url_for("report_issue"))

            image_filename = f"{uuid.uuid4().hex}.{extension}"

            image.save(
                os.path.join(app.config["UPLOAD_FOLDER"], image_filename)
            )

        connection = get_db_connection()

        connection.execute(
            """
            INSERT INTO issues
            (user_id, title, category, location, priority, description, image)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                title,
                category,
                location,
                priority,
                description,
                image_filename
            )
        )

        connection.commit()
        connection.close()

        flash("Your issue has been reported successfully!")

        return redirect(url_for("student_dashboard"))

    return render_template("report_issue.html")


# UPDATE ISSUE (ADMIN)
@app.route("/update-issue/<int:issue_id>", methods=["POST"])
def update_issue(issue_id):

    if "user_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("login"))

    if session.get("user_role") != "admin":
        flash("Access denied. Administrator privileges required.")
        return redirect(url_for("home"))

    status = request.form.get("status", "")
    resolution = request.form.get("resolution", "").strip()

    allowed_statuses = ["Pending", "In Progress", "Resolved"]

    if status not in allowed_statuses:
        flash("Invalid issue status.")
        return redirect(url_for("admin_dashboard"))

    if status == "Resolved" and not resolution:
        flash("Please enter resolution details before resolving an issue.")
        return redirect(url_for("admin_dashboard"))

    connection = get_db_connection()

    connection.execute(
        """
        UPDATE issues
        SET status = ?,
            resolution = COALESCE(NULLIF(?, ''), resolution)
        WHERE id = ?
        """,
        (status, resolution, issue_id)
    )

    connection.commit()
    connection.close()

    flash("Issue status and resolution updated successfully!")

    return redirect(url_for("admin_dashboard"))


# STUDENT FEEDBACK
@app.route("/submit-feedback/<int:issue_id>", methods=["POST"])
def submit_feedback(issue_id):

    if "user_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("login"))

    if session.get("user_role") != "student":
        flash("Only students can submit feedback.")
        return redirect(url_for("home"))

    rating = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()

    try:
        rating = int(rating)

    except (ValueError, TypeError):
        flash("Please select a valid rating.")
        return redirect(url_for("student_dashboard"))

    if rating < 1 or rating > 5:
        flash("Rating must be between 1 and 5.")
        return redirect(url_for("student_dashboard"))

    connection = get_db_connection()

    issue = connection.execute(
        """
        SELECT id, status
        FROM issues
        WHERE id = ? AND user_id = ?
        """,
        (issue_id, session["user_id"])
    ).fetchone()

    if not issue:
        connection.close()
        flash("Issue not found or access denied.")
        return redirect(url_for("student_dashboard"))

    if issue["status"] != "Resolved":
        connection.close()
        flash("You can submit feedback only for resolved issues.")
        return redirect(url_for("student_dashboard"))

    existing_feedback = connection.execute(
        "SELECT id FROM feedback WHERE issue_id = ?",
        (issue_id,)
    ).fetchone()

    if existing_feedback:
        connection.close()
        flash("You have already submitted feedback for this issue.")
        return redirect(url_for("student_dashboard"))

    try:

        connection.execute(
            """
            INSERT INTO feedback (issue_id, user_id, rating, comment)
            VALUES (?, ?, ?, ?)
            """,
            (issue_id, session["user_id"], rating, comment)
        )

        connection.commit()

        flash("Thank you! Your feedback has been submitted successfully.")

    except (sqlite3.IntegrityError, IntegrityError):

        connection.rollback()

        flash("Feedback could not be submitted. It may already exist.")

    finally:
        connection.close()

    return redirect(url_for("student_dashboard"))


# LOGOUT
@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out successfully.")

    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=False)
