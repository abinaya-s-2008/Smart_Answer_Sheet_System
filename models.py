from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


# 1. Student Table
class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    register_number = db.Column(
        db.String(12),
        unique=True,
        nullable=False
    )
    student_name = db.Column(
        db.String(100),
        nullable=False
    )
    year = db.Column(db.String(20), nullable=True)
    branch = db.Column(db.String(80), nullable=True)
    section = db.Column(db.String(20), nullable=True)
    semester = db.Column(db.String(20), nullable=True)

    marks = db.relationship(
        "Marks",
        backref="student",
        lazy=True
    )


# 2. Subject Table
class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    subject_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )
    subject_name = db.Column(
        db.String(150),
        nullable=False
    )

    marks = db.relationship(
        "Marks",
        backref="subject",
        lazy=True
    )


# 3. Examination Table
class Examination(db.Model):
    __tablename__ = "examinations"

    id = db.Column(db.Integer, primary_key=True)
    exam_type = db.Column(
        db.String(30),
        nullable=False
    )
    exam_date = db.Column(db.String(30))

    marks = db.relationship(
        "Marks",
        backref="examination",
        lazy=True
    )


# 4. Marks Table
class Marks(db.Model):
    __tablename__ = "marks"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id"),
        nullable=False
    )

    subject_id = db.Column(
        db.Integer,
        db.ForeignKey("subjects.id"),
        nullable=False
    )

    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id"),
        nullable=False
    )

    marks_obtained = db.Column(
        db.Float,
        nullable=False
    )

    maximum_marks = db.Column(
        db.Float,
        nullable=False,
        default=100
    )

    is_published = db.Column(
        db.Boolean,
        default=False
    )


# 5. Admin Table
class Admin(db.Model):
    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(50),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(
            self.password_hash,
            password
        )