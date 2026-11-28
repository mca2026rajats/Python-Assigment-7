"""A small REST API for managing student records."""

from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field

DB_PATH = Path(__file__).with_name("students.db")


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database() -> None:
    with connect_db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                course TEXT NOT NULL,
                age INTEGER NOT NULL CHECK (age BETWEEN 1 AND 120),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Student Management API",
    description="A REST API for creating, viewing, editing, and deleting student records.",
    version="1.0.0",
    lifespan=lifespan,
)


class StudentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100, examples=["Aarav Patel"])
    email: EmailStr
    course: str = Field(min_length=2, max_length=100, examples=["Computer Science"])
    age: int = Field(ge=1, le=120, examples=[20])


class StudentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    course: str | None = Field(default=None, min_length=2, max_length=100)
    age: int | None = Field(default=None, ge=1, le=120)


class Student(StudentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: str


@app.get("/", tags=["General"])
def home():
    return {"message": "Student Management API is running", "docs": "/docs"}


@app.post("/students", response_model=Student, status_code=status.HTTP_201_CREATED, tags=["Students"])
def create_student(student: StudentCreate):
    try:
        with connect_db() as conn:
            cursor = conn.execute(
                "INSERT INTO students (name, email, course, age) VALUES (?, ?, ?, ?)",
                (student.name.strip(), str(student.email), student.course.strip(), student.age),
            )
            row = conn.execute("SELECT * FROM students WHERE id = ?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A student with this email already exists") from exc
    return dict(row)


@app.get("/students", response_model=list[Student], tags=["Students"])
def list_students(skip: int = 0, limit: int = 100):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="skip must be non-negative and limit must be 1-100")
    with connect_db() as conn:
        rows = conn.execute("SELECT * FROM students ORDER BY id LIMIT ? OFFSET ?", (limit, skip)).fetchall()
    return [dict(row) for row in rows]


@app.get("/students/{student_id}", response_model=Student, tags=["Students"])
def get_student(student_id: int):
    with connect_db() as conn:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return dict(row)


@app.put("/students/{student_id}", response_model=Student, tags=["Students"])
def update_student(student_id: int, updates: StudentUpdate):
    values = updates.model_dump(exclude_unset=True, exclude_none=True)
    if not values:
        raise HTTPException(status_code=400, detail="Provide at least one field to update")
    if "name" in values:
        values["name"] = values["name"].strip()
    if "course" in values:
        values["course"] = values["course"].strip()
    if "email" in values:
        values["email"] = str(values["email"])
    assignments = ", ".join(f"{column} = ?" for column in values)
    try:
        with connect_db() as conn:
            cursor = conn.execute(
                f"UPDATE students SET {assignments} WHERE id = ?", (*values.values(), student_id)
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Student not found")
            row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A student with this email already exists") from exc
    return dict(row)


@app.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Students"])
def delete_student(student_id: int):
    with connect_db() as conn:
        cursor = conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Student not found")
