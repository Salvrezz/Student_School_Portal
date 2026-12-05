# School Portal

A simple school management dashboard built with **FastAPI**, **MySQL** and **Jinja2** templates. Admins set up departments, students, lecturers and courses. Students register for courses, lecturers enter results, and a database page shows every table.

## Features

- **Student dashboard:** pick a student, register for a course, view results (Pending or grade), and remove a registration.
- **Lecturer dashboard:** see assigned courses and registered students, save scores (the grade is calculated automatically), and clear a result.
- **Admin setup:** add, edit and remove students, lecturers and courses. Add departments.
- **Database explorer:** a live view of all six tables.
- **Auto-refresh:** pages reload themselves within about 3 seconds when the database changes, even if the change is made directly in MySQL.
- **Auto-setup:** the app creates the database and tables on startup.

## Tech stack

| Part | Tool |
|---|---|
| Web framework | FastAPI |
| Server | Uvicorn |
| Templates | Jinja2 |
| Database | MySQL |
| Config | python-dotenv (`.env`) |

## Project structure

```
Dashboard_Project/
├── app.py              # routes, database helpers, server launcher
├── schema.sql          # table definitions
├── seed.sql            # optional sample data
├── requirements.txt    # Python libraries
├── .env                # database settings (not committed)
├── .gitignore
├── static/
│   └── style.css
└── templates/
    ├── base.html       # navbar, message banner, auto-refresh script
    ├── student.html
    ├── lecturer.html
    ├── admin.html
    └── database.html
```

## Requirements

- Python 3.10 or newer
- MySQL Server running on your computer (XAMPP, WAMP or MySQL Server)
- VS Code (optional)

## Setup

**1. Create and activate a virtual environment**

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS / Linux
```

**2. Install the libraries**

```bash
pip install -r requirements.txt
```

**3. Create your `.env` file** in the project folder, next to `app.py`:

```dotenv
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=school_portal
```

Put your MySQL password in `DB_PASSWORD` if root has one. Use no quotes around values.

**4. Make sure MySQL is running.** You do not need to create the database or tables by hand, because the app does it on first start.

**5. Run the app**

```bash
python app.py --reload
```

Open <http://127.0.0.1:5000> in your browser. Use `python app.py` (without `--reload`) to run without auto-restart. Press `Ctrl+C` to stop.

## Load sample data (optional)

After the app has started once, run `seed.sql` against your database.

**MySQL Workbench:** File, Open SQL Script, pick `seed.sql`, then click the lightning bolt.

**Terminal (Command Prompt):**

```bash
mysql -u root -p school_portal < seed.sql
```

The `<` redirect does not work in PowerShell. Use Command Prompt, or run `source C:/path/to/seed.sql` from inside the `mysql` client.

## How to use it

1. **Admin:** add a department, then a lecturer, then students, then courses (assign a lecturer to each).
2. **Student:** choose a student and register for a course.
3. **Lecturer:** choose a lecturer and enter each student's score.
4. **Student:** the result now shows as a grade.
5. **Database:** check that all tables have the expected rows.

### Grading scale

| Score | Grade |
|---|---|
| 70 to 100 | A |
| 60 to 69 | B |
| 50 to 59 | C |
| 45 to 49 | D |
| 40 to 44 | E |
| 0 to 39 | F |

To change the scale, edit `grade_for()` in `app.py`.

## Database tables

`department`, `student`, `lecturer`, `course`, `registration`, `result`

- A **registration** links one student to one course for a term.
- A **result** belongs to one registration. Deleting a registration also deletes its result.
- Courses are identified by a unique **title** (there is no course code).

## Pages and routes

| Page | URL |
|---|---|
| Student dashboard | `/student` |
| Lecturer dashboard | `/lecturer` |
| Admin setup | `/admin` |
| Database explorer | `/database` |
| Interactive API docs | `/docs` |

## Troubleshooting

| Problem | Fix |
|---|---|
| `Can't connect to MySQL server` | Start MySQL (XAMPP, WAMP or Windows Services). |
| `Access denied for user 'root'` | Check `DB_PASSWORD` in `.env`. |
| `.env` values ignored | The file must be named exactly `.env` and sit next to `app.py`. Restart the server after editing it. |
| `Unknown column 'course_code'` | You have old code. Replace `app.py` and the templates with the latest versions and restart. |
| Pages look unchanged after an edit | Press `Ctrl+Shift+R`. The browser caches CSS. |
| `--reload` restarts the server but the page does not change | Refresh the browser tab (F5). Only the database auto-refreshes the page. |
| `mysql` is not recognized | Use MySQL Workbench or phpMyAdmin, or call `mysql.exe` by its full path. |

## Notes

- Never commit `.env`. It is listed in `.gitignore`.
- This is a learning project. It has no login, so anyone who can open the site can use the Admin page.