import os
import sys
from contextlib import asynccontextmanager
from urllib.parse import quote

import mysql.connector
from mysql.connector import Error, IntegrityError
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import uvicorn

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

TERM = "2026/2027 First Semester"
TABLES = ["department", "student", "lecturer", "course", "registration", "result"]

DB_NAME = os.getenv("DB_NAME") or "school_portal"
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": DB_NAME,
}


# ---------------------------------------------------------------- database
def init_db():
    """Create the database (if missing) and all tables from schema.sql."""
    cfg = {k: v for k, v in DB_CONFIG.items() if k != "database"}
    conn = mysql.connector.connect(**cfg)
    cur = conn.cursor()
    cur.execute(
        f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cur.execute(f"USE `{DB_NAME}`")
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        for statement in f.read().split(";"):
            if statement.strip():
                cur.execute(statement)
    # --- migration: remove course_code from an existing course table ---
    cur.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME='course' AND COLUMN_NAME='course_code'""",
                (DB_NAME,))
    if cur.fetchone()[0]:
        cur.execute("ALTER TABLE course DROP COLUMN course_code")
    cur.execute("""SELECT COUNT(*) FROM information_schema.STATISTICS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME='course' AND INDEX_NAME='uq_course_title'""",
                (DB_NAME,))
    if not cur.fetchone()[0]:
        try:
            cur.execute("ALTER TABLE course ADD CONSTRAINT uq_course_title UNIQUE (course_title)")
        except Error:
            pass  # duplicate titles already exist, so the unique rule is skipped
    conn.commit()
    cur.close()
    conn.close()


def get_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        yield conn
    finally:
        conn.close()


def query(db, sql, params=(), one=False):
    cur = db.cursor(dictionary=True)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(db, sql, params=()):
    cur = db.cursor()
    cur.execute(sql, params)
    db.commit()
    cur.close()


def to_int(value):
    """Form fields arrive as strings. Empty string -> None."""
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def go(url, msg=None, kind="ok"):
    """Redirect after POST (303), optionally with a message banner."""
    if msg:
        url += ("&" if "?" in url else "?") + f"msg={quote(msg)}&kind={kind}"
    return RedirectResponse(url, status_code=303)


def save(db, sql, params, url, ok_msg, dup_msg="That record already exists."):
    """Run a write query and redirect with a success or error message."""
    try:
        execute(db, sql, params)
        return go(url, ok_msg)
    except IntegrityError as e:
        if e.errno == 1062:
            return go(url, dup_msg, "error")
        return go(url, "Could not save: a linked record is missing or still in use.", "error")
    except Error as e:
        return go(url, f"Database error: {e.msg}", "error")


def grade_for(score: float) -> str:
    if score >= 70: return "A"
    if score >= 60: return "B"
    if score >= 50: return "C"
    if score >= 45: return "D"
    if score >= 40: return "E"
    return "F"


# --------------------------------------------------------------------- app
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # runs on every start and every auto-reload
    yield


app = FastAPI(title="School Portal", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))


@app.get("/")
def home():
    return go("/student")


# Used by the browser to detect database changes and refresh itself
@app.get("/api/version")
def version(db=Depends(get_db)):
    rows = query(db, "CHECKSUM TABLE " + ", ".join(TABLES))
    return {"v": "-".join(str(r["Checksum"]) for r in rows)}


# ------------------------------------------------------------------- admin
@app.get("/admin")
def admin_page(request: Request, db=Depends(get_db)):
    return templates.TemplateResponse(request, "admin.html", {
        "departments": query(db, "SELECT * FROM department ORDER BY department_name"),
        "students": query(db, """
            SELECT s.*, d.department_code,
                   (SELECT COUNT(*) FROM registration r WHERE r.student_id = s.student_id) AS reg_count
            FROM student s
            LEFT JOIN department d ON d.department_id = s.department_id
            ORDER BY s.full_name"""),
        "lecturers": query(db, "SELECT * FROM lecturer ORDER BY full_name"),
        "courses": query(db, """
            SELECT c.*, l.full_name AS lecturer_name,
                   (SELECT COUNT(*) FROM registration r WHERE r.course_id = c.course_id) AS reg_count
            FROM course c
            LEFT JOIN lecturer l ON l.lecturer_id = c.lecturer_id
            ORDER BY c.course_title"""),
    })


@app.post("/admin/department")
def add_department(name: str = Form(...), code: str = Form(...),
                   office: str = Form(""), db=Depends(get_db)):
    return save(db,
        "INSERT INTO department (department_name, department_code, office_location) VALUES (%s,%s,%s)",
        (name.strip(), code.strip().upper(), office.strip() or None),
        "/admin", "Department added.", "Department code already exists.")


@app.post("/admin/student")
def add_student(matric: str = Form(...), full_name: str = Form(...),
                department_id: str = Form(""), db=Depends(get_db)):
    return save(db,
        "INSERT INTO student (matric_number, full_name, department_id) VALUES (%s,%s,%s)",
        (matric.strip(), full_name.strip(), to_int(department_id)),
        "/admin", "Student added.", "Matric number already exists.")


@app.post("/admin/lecturer")
def add_lecturer(full_name: str = Form(...), email: str = Form(...),
                 department_id: str = Form(""), db=Depends(get_db)):
    return save(db,
        "INSERT INTO lecturer (full_name, email, department_id) VALUES (%s,%s,%s)",
        (full_name.strip(), email.strip(), to_int(department_id)),
        "/admin", "Lecturer added.", "A lecturer with that email already exists.")


@app.post("/admin/course")
def add_course(title: str = Form(...), lecturer_id: str = Form(""), db=Depends(get_db)):
    return save(db,
        "INSERT INTO course (course_title, lecturer_id) VALUES (%s,%s)",
        (title.strip(), to_int(lecturer_id)),
        "/admin", "Course added and lecturer assigned.", "A course with that title already exists.")


@app.post("/admin/lecturer/update")
def update_lecturer(lecturer_id: int = Form(...), full_name: str = Form(...),
                    email: str = Form(...), department_id: str = Form(""),
                    db=Depends(get_db)):
    return save(db,
        "UPDATE lecturer SET full_name=%s, email=%s, department_id=%s WHERE lecturer_id=%s",
        (full_name.strip(), email.strip(), to_int(department_id), lecturer_id),
        "/admin", "Lecturer details updated.", "That email belongs to another lecturer.")


@app.post("/admin/student/update")
def update_student(student_id: int = Form(...), matric: str = Form(...),
                   full_name: str = Form(...), department_id: str = Form(""),
                   db=Depends(get_db)):
    return save(db,
        "UPDATE student SET matric_number=%s, full_name=%s, department_id=%s WHERE student_id=%s",
        (matric.strip(), full_name.strip(), to_int(department_id), student_id),
        "/admin", "Student details updated.", "That matric number belongs to another student.")


@app.post("/admin/student/delete")
def delete_student(student_id: int = Form(...), db=Depends(get_db)):
    try:
        cur = db.cursor()
        cur.execute("DELETE FROM registration WHERE student_id=%s", (student_id,))  # results cascade
        cur.execute("DELETE FROM student WHERE student_id=%s", (student_id,))
        db.commit()
        cur.close()
        return go("/admin", "Student deleted.")
    except Error as e:
        db.rollback()
        return go("/admin", f"Database error: {e.msg}", "error")


@app.post("/admin/course/delete")
def delete_course(course_id: int = Form(...), db=Depends(get_db)):
    try:
        cur = db.cursor()
        cur.execute("DELETE FROM registration WHERE course_id=%s", (course_id,))  # results cascade
        cur.execute("DELETE FROM course WHERE course_id=%s", (course_id,))
        db.commit()
        cur.close()
        return go("/admin", "Course removed.")
    except Error as e:
        db.rollback()
        return go("/admin", f"Database error: {e.msg}", "error")


@app.post("/admin/lecturer/delete")
def delete_lecturer(lecturer_id: int = Form(...), db=Depends(get_db)):
    try:
        cur = db.cursor()
        cur.execute("UPDATE course SET lecturer_id=NULL WHERE lecturer_id=%s", (lecturer_id,))
        cur.execute("DELETE FROM lecturer WHERE lecturer_id=%s", (lecturer_id,))
        db.commit()
        cur.close()
        return go("/admin", "Lecturer deleted. Their courses are now unassigned.")
    except Error as e:
        db.rollback()
        return go("/admin", f"Database error: {e.msg}", "error")


# ----------------------------------------------------------------- student
@app.get("/student")
def student_page(request: Request, student_id: int = None, db=Depends(get_db)):
    students = query(db, "SELECT * FROM student ORDER BY full_name")
    if student_id is None and students:
        student_id = students[0]["student_id"]
    current = query(db, "SELECT * FROM student WHERE student_id=%s", (student_id,), one=True)
    courses = query(db, "SELECT * FROM course ORDER BY course_title")
    registrations = query(db, """
        SELECT r.registration_id, c.course_title, r.term,
               res.score, res.grade
        FROM registration r
        JOIN course c ON c.course_id = r.course_id
        LEFT JOIN result res ON res.registration_id = r.registration_id
        WHERE r.student_id = %s
        ORDER BY c.course_title""", (student_id,))
    return templates.TemplateResponse(request, "student.html", {
        "students": students, "current": current, "courses": courses,
        "registrations": registrations, "term": TERM})


@app.post("/student/register")
def student_register(student_id: int = Form(...), course_id: int = Form(...),
                     db=Depends(get_db)):
    return save(db,
        "INSERT INTO registration (student_id, course_id, term) VALUES (%s,%s,%s)",
        (student_id, course_id, TERM),
        f"/student?student_id={student_id}", "Course registered.",
        "You are already registered for that course this term.")


@app.post("/student/remove")
def student_remove(student_id: int = Form(...), registration_id: int = Form(...),
                   db=Depends(get_db)):
    # the linked result (if any) is deleted automatically (ON DELETE CASCADE)
    return save(db, "DELETE FROM registration WHERE registration_id=%s AND student_id=%s",
                (registration_id, student_id),
                f"/student?student_id={student_id}", "Registration removed.")


# ---------------------------------------------------------------- lecturer
@app.get("/lecturer")
def lecturer_page(request: Request, lecturer_id: int = None, db=Depends(get_db)):
    lecturers = query(db, "SELECT * FROM lecturer ORDER BY full_name")
    if lecturer_id is None and lecturers:
        lecturer_id = lecturers[0]["lecturer_id"]
    current = query(db, "SELECT * FROM lecturer WHERE lecturer_id=%s", (lecturer_id,), one=True)
    my_courses = query(db, "SELECT * FROM course WHERE lecturer_id=%s ORDER BY course_title",
                       (lecturer_id,))
    rows = query(db, """
        SELECT r.registration_id, s.matric_number, s.full_name,
               c.course_title, r.term, res.score, res.grade
        FROM registration r
        JOIN student s ON s.student_id = r.student_id
        JOIN course c ON c.course_id = r.course_id
        LEFT JOIN result res ON res.registration_id = r.registration_id
        WHERE c.lecturer_id = %s
        ORDER BY c.course_title, s.full_name""", (lecturer_id,))
    return templates.TemplateResponse(request, "lecturer.html", {
        "lecturers": lecturers, "current": current, "my_courses": my_courses,
        "rows": rows, "term": TERM})


@app.post("/lecturer/score")
def lecturer_score(lecturer_id: int = Form(...), registration_id: int = Form(...),
                   score: float = Form(...), db=Depends(get_db)):
    url = f"/lecturer?lecturer_id={lecturer_id}"
    if not 0 <= score <= 100:
        return go(url, "Score must be between 0 and 100.", "error")
    return save(db, """INSERT INTO result (registration_id, score, grade) VALUES (%s,%s,%s)
                       ON DUPLICATE KEY UPDATE score=VALUES(score), grade=VALUES(grade)""",
                (registration_id, score, grade_for(score)), url, "Result saved.")


@app.post("/lecturer/clear")
def lecturer_clear(lecturer_id: int = Form(...), registration_id: int = Form(...),
                   db=Depends(get_db)):
    return save(db, "DELETE FROM result WHERE registration_id=%s", (registration_id,),
                f"/lecturer?lecturer_id={lecturer_id}", "Result cleared.")


# ---------------------------------------------------------------- database
@app.get("/database")
def database_page(request: Request, db=Depends(get_db)):
    data = {}
    for t in TABLES:  # hardcoded names, safe to interpolate
        rows = query(db, f"SELECT * FROM {t}")
        columns = list(rows[0].keys()) if rows else [
            c["Field"] for c in query(db, f"SHOW COLUMNS FROM {t}")]
        data[t] = {"columns": columns, "rows": [list(r.values()) for r in rows]}
    return templates.TemplateResponse(request, "database.html", {"data": data})


# --------------------------------------------------------------------- run
if __name__ == "__main__":
    # python app.py            -> normal run
    # python app.py --reload   -> auto-restart when files change
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=5000,
        reload="--reload" in sys.argv,
        reload_dirs=[BASE_DIR],
        reload_includes=["*.py", "*.html", "*.css", "*.sql", ".env"],
    )