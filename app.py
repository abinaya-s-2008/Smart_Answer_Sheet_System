from flask import (
    Flask, render_template, request,
    redirect, url_for, send_file
)
from werkzeug.utils import secure_filename
from models import db, Student, Subject, Examination, Marks
from datetime import datetime
import os
import base64
import uuid
import re
import pandas as pd
from io import BytesIO

# OCR function
try:
    from backend.ocr import extract_fields_from_file
except ImportError:
    extract_fields_from_file = None

app = Flask(__name__)

# ======================================
# DATABASE CONFIGURATION
# ======================================

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///exam_scan.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(app.instance_path, exist_ok=True)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}

db.init_app(app)

with app.app_context():
    db.create_all()


# ======================================
# HELPER FUNCTIONS
# ======================================

EXAM_TYPE_OPTIONS = [
    "CAT 1",
    "CAT 2",
    "CAT 3",
    "Semester",
    "Practical",
]


def valid_register_number(value):
    return bool(re.fullmatch(r"\d{12}", value or ""))


def normalize_exam_date(value):
    raw = str(value or "").strip()
    if not raw:
        return ""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def get_ocr_data(filepath):
    """
    OCR is used only to suggest values.
    Admin must verify all values before saving.
    """

    empty_data = {
        "register_number": "",
        "roll_no": "",
        "year": "",
        "branch": "",
        "section": "",
        "semester": "",
        "subject_code": "",
        "subject_name": "",
        "exam_date": "",
        "part_a_total": "",
        "q6": "",
        "q7": "",
        "q8": "",
        "grand_total": ""
    }

    if extract_fields_from_file is None:
        return empty_data, "OCR module could not be loaded."

    try:
        result = extract_fields_from_file(filepath)

        if not isinstance(result, dict):
            return empty_data, "OCR returned an unexpected result."

        for key in empty_data:
            if result.get(key) is not None:
                if key == "exam_date":
                    empty_data[key] = normalize_exam_date(result[key])
                else:
                    empty_data[key] = str(result[key])

        return empty_data, ""

    except Exception as error:
        print("OCR ERROR:", error)
        return empty_data, (
            "OCR could not read this document. "
            "Please enter the details manually."
        )


def save_mark_from_form(form):
    student_name = form.get("student_name", "").strip()
    register_number = form.get("register_number", "").strip()
    year = form.get("year", "").strip() or None
    branch = form.get("branch", "").strip() or None
    section = form.get("section", "").strip() or None
    semester = form.get("semester", "").strip() or None
    subject_code = form.get("subject_code", "").strip()
    subject_name = form.get("subject_name", "").strip()
    exam_type = form.get("exam_type", "").strip()
    exam_date = form.get("exam_date") or None

    if not all([
        student_name,
        register_number,
        subject_code,
        subject_name,
        exam_type
    ]):
        raise ValueError("Please fill all required fields.")

    if not valid_register_number(register_number):
        raise ValueError("Register number must contain 12 digits.")

    marks_obtained = float(form.get("marks_obtained", ""))
    maximum_marks = float(form.get("maximum_marks", ""))

    if maximum_marks <= 0:
        raise ValueError("Maximum marks must be greater than zero.")

    if not (0 <= marks_obtained <= maximum_marks):
        raise ValueError("Invalid marks.")

    student = Student.query.filter_by(
        register_number=register_number
    ).first()

    if student is None:
        student = Student(
            register_number=register_number,
            student_name=student_name,
            year=year,
            branch=branch,
            section=section,
            semester=semester,
        )
        db.session.add(student)
    else:
        student.student_name = student_name
        if year is not None:
            student.year = year
        if branch is not None:
            student.branch = branch
        if section is not None:
            student.section = section
        if semester is not None:
            student.semester = semester

    subject = Subject.query.filter_by(
        subject_code=subject_code
    ).first()

    if subject is None:
        subject = Subject(
            subject_code=subject_code,
            subject_name=subject_name
        )
        db.session.add(subject)
    else:
        subject.subject_name = subject_name

    examination = Examination.query.filter_by(
        exam_type=exam_type,
        exam_date=exam_date
    ).first()

    if examination is None:
        examination = Examination(
            exam_type=exam_type,
            exam_date=exam_date
        )
        db.session.add(examination)

    db.session.flush()

    mark = Marks(
        student_id=student.id,
        subject_id=subject.id,
        examination_id=examination.id,
        marks_obtained=marks_obtained,
        maximum_marks=maximum_marks,
        is_published=False
    )

    db.session.add(mark)
    db.session.commit()

    return mark


# ======================================
# HOME PAGE
# ======================================

@app.route("/")
def home():
    return render_template("index.html")


# ======================================
# ADMIN DASHBOARD
# ======================================

@app.route("/admin")
def admin():
    recent_marks = Marks.query.order_by(Marks.id.desc()).limit(5).all()

    return render_template(
        "admin.html",
        total_students=Student.query.count(),
        total_marks=Marks.query.count(),
        published_marks=Marks.query.filter_by(
            is_published=True
        ).count(),
        pending_marks=Marks.query.filter_by(
            is_published=False
        ).count(),
        recent_marks=recent_marks
    )


# ======================================
# DOCUMENT PROCESSING
# ======================================

def process_document(mode):

    if request.method == "POST":

        exam_type = request.form.get("exam_type", "").strip()

        if not exam_type:
            return render_template(
                "scan.html",
                mode=mode,
                message="Please select an examination type."
            )

        filename = None

        # Camera capture
        if mode == "scan":

            captured_photo = request.form.get(
                "captured_photo", ""
            )

            if captured_photo.startswith(
                "data:image/jpeg;base64,"
            ):
                try:
                    image_data = captured_photo.split(",", 1)[1]
                    image_bytes = base64.b64decode(
                        image_data,
                        validate=True
                    )

                    if len(image_bytes) > 15 * 1024 * 1024:
                        raise ValueError("Image too large.")

                    filename = f"{uuid.uuid4().hex}.jpg"

                    with open(
                        os.path.join(UPLOAD_FOLDER, filename), "wb"
                    ) as image_file:
                        image_file.write(image_bytes)

                except (ValueError, base64.binascii.Error):
                    return render_template(
                        "scan.html",
                        mode=mode,
                        message="Invalid captured image."
                    )

        # File upload
        uploaded_file = request.files.get("document")

        if filename is None and uploaded_file and uploaded_file.filename:

            original_name = secure_filename(uploaded_file.filename)

            if "." not in original_name:
                return render_template(
                    "scan.html",
                    mode=mode,
                    message="Invalid file name."
                )

            extension = original_name.rsplit(".", 1)[-1].lower()

            if extension not in ALLOWED_EXTENSIONS:
                return render_template(
                    "scan.html",
                    mode=mode,
                    message="Unsupported file format."
                )

            filename = f"{uuid.uuid4().hex}.{extension}"

            uploaded_file.save(
                os.path.join(UPLOAD_FOLDER, filename)
            )

        if filename is None:
            return render_template(
                "scan.html",
                mode=mode,
                message="Please provide a document."
            )

        filepath = os.path.join(UPLOAD_FOLDER, filename)

        # OCR suggestions
        ocr_data, ocr_message = get_ocr_data(filepath)

        return render_template(
            "verify_scan.html",
            filename=filename,
            mode=mode,
            exam_type=exam_type,
            ocr_data=ocr_data,
            ocr_message=ocr_message
        )

    return render_template("scan.html", mode=mode)


# ======================================
# SCAN ANSWER SHEET
# ======================================

@app.route("/scan", methods=["GET", "POST"])
def scan_page():
    return process_document("scan")


# ======================================
# UPLOAD DOCUMENTS
# ======================================

@app.route("/upload", methods=["GET", "POST"])
def upload_page():
    return process_document("upload")


# ======================================
# VERIFY OCR AND SAVE MARKS
# ======================================

@app.route("/verify-scan", methods=["POST"])
def verify_scan():

    try:
        filename = secure_filename(
            request.form.get("filename", "")
        )

        if not filename or not os.path.isfile(
            os.path.join(UPLOAD_FOLDER, filename)
        ):
            raise ValueError("Uploaded document not found.")

        mark = save_mark_from_form(request.form)

        return render_template(
            "verify_scan.html",
            saved=True,
            saved_mark=mark,
            filename=filename,
            ocr_data={},
            exam_type=mark.examination.exam_type
        )

    except (ValueError, TypeError) as error:

        db.session.rollback()

        return render_template(
            "verify_scan.html",
            saved=False,
            filename=request.form.get("filename", ""),
            exam_type=request.form.get("exam_type", ""),
            ocr_data={
                "register_number": request.form.get("register_number", ""),
                "year": request.form.get("year", ""),
                "branch": request.form.get("branch", ""),
                "section": request.form.get("section", ""),
                "semester": request.form.get("semester", ""),
                "subject_code": request.form.get("subject_code", ""),
                "subject_name": request.form.get("subject_name", ""),
                "exam_date": request.form.get("exam_date", ""),
                "part_a_total": "",
                "q6": "",
                "q7": "",
                "q8": "",
                "grand_total": request.form.get("marks_obtained", "")
            },
            form_data=request.form,
            ocr_message=str(error)
        )

    except Exception as error:

        db.session.rollback()
        print("VERIFY ERROR:", error)

        return "Unable to save marks. Please check the server terminal.", 500


# ======================================
# STUDENT DASHBOARD
# ======================================

@app.route("/student", methods=["GET", "POST"])
def student_dashboard():

    student = None
    results = []
    exam_types = list(EXAM_TYPE_OPTIONS)
    selected_exam_type = ""
    error = ""

    if request.method == "POST":

        register_number = request.form.get(
            "register_number", ""
        ).strip()
        selected_exam_type = request.form.get(
            "exam_type", ""
        ).strip()

        if not valid_register_number(register_number):
            error = "Enter a valid 12-digit register number."

        else:
            student = Student.query.filter_by(
                register_number=register_number
            ).first()

            if student:
                published_marks = (
                    Marks.query
                    .join(Examination)
                    .filter(
                        Marks.student_id == student.id,
                        Marks.is_published.is_(True)
                    )
                    .order_by(Examination.exam_type.asc(), Marks.id.desc())
                    .all()
                )

                db_types = {
                    m.examination.exam_type
                    for m in published_marks
                    if m.examination and m.examination.exam_type
                }
                exam_types = EXAM_TYPE_OPTIONS + sorted(
                    t for t in db_types if t not in EXAM_TYPE_OPTIONS
                )

                if selected_exam_type:
                    results = [
                        m for m in published_marks
                        if m.examination.exam_type.lower() == selected_exam_type.lower()
                    ]
                else:
                    results = published_marks
            else:
                error = "Student record not found."

    return render_template(
        "student.html",
        student=student,
        results=results,
        exam_types=exam_types,
        selected_exam_type=selected_exam_type,
        error=error
    )


# ======================================
# MANAGE STUDENT MARKS
# ======================================

@app.route("/manage-marks", methods=["GET", "POST"])
def manage_marks():

    if request.method == "POST":

        try:
            mark = save_mark_from_form(request.form)

            return render_template(
                "manage_marks.html",
                message="Student marks saved successfully!"
            )

        except (ValueError, TypeError):
            db.session.rollback()

            return render_template(
                "manage_marks.html",
                message="Please enter valid details and marks."
            )

        except Exception as error:
            db.session.rollback()
            print("MANAGE MARKS ERROR:", error)

            return render_template(
                "manage_marks.html",
                message="Unable to save marks. Please check the details."
            )

    return render_template("manage_marks.html")


# ======================================
# ADMIN MARKS DASHBOARD
# ======================================

@app.route("/admin/marks")
def admin_marks():

    marks = Marks.query.order_by(
        Marks.id.desc()
    ).all()

    return render_template(
        "admin_marks.html",
        marks=marks
    )


# ======================================
# EXPORT MARKS TO EXCEL
# ======================================

@app.route("/export/excel")
def export_excel():

    marks = Marks.query.order_by(Marks.id.asc()).all()

    records = []

    for mark in marks:
        records.append({
            "Register Number": mark.student.register_number,
            "Student Name": mark.student.student_name,
            "Year": mark.student.year or "",
            "Branch": mark.student.branch or "",
            "Section": mark.student.section or "",
            "Semester": mark.student.semester or "",
            "Subject Code": mark.subject.subject_code,
            "Subject Name": mark.subject.subject_name,
            "Exam Type": mark.examination.exam_type,
            "Exam Date": mark.examination.exam_date or "",
            "Marks Obtained": mark.marks_obtained,
            "Maximum Marks": mark.maximum_marks,
            "Status": "Published" if mark.is_published else "Pending"
        })

    columns = [
        "Register Number", "Student Name",
        "Year", "Branch", "Section", "Semester",
        "Subject Code", "Subject Name",
        "Exam Type", "Exam Date",
        "Marks Obtained", "Maximum Marks", "Status"
    ]

    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(records, columns=columns).to_excel(
            writer,
            index=False,
            sheet_name="Student Marks"
        )

    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="Exam_Scan_Report.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# ======================================
# PUBLISH STUDENT MARKS
# ======================================

@app.route("/publish/<int:mark_id>", methods=["POST"])
def publish_mark(mark_id):

    mark = db.session.get(Marks, mark_id)

    if mark is None:
        return "Mark record not found.", 404

    mark.is_published = True
    db.session.commit()

    return redirect(url_for("admin_marks"))


# ======================================
# EDIT STUDENT MARKS
# ======================================

@app.route("/edit-marks/<int:mark_id>", methods=["GET", "POST"])
def edit_marks(mark_id):

    mark = db.session.get(Marks, mark_id)

    if mark is None:
        return "Mark record not found.", 404

    if request.method == "POST":

        try:
            student_name = request.form.get(
                "student_name", ""
            ).strip()

            register_number = request.form.get(
                "register_number", ""
            ).strip()

            year = request.form.get("year", "").strip() or None
            branch = request.form.get("branch", "").strip() or None
            section = request.form.get("section", "").strip() or None
            semester = request.form.get("semester", "").strip() or None

            subject_code = request.form.get(
                "subject_code", ""
            ).strip()

            subject_name = request.form.get(
                "subject_name", ""
            ).strip()

            exam_type = request.form.get(
                "exam_type", ""
            ).strip()

            exam_date = request.form.get("exam_date") or None

            marks_obtained = float(
                request.form.get("marks_obtained", "")
            )

            maximum_marks = float(
                request.form.get("maximum_marks", "")
            )

            # Validation
            if not all([
                student_name,
                register_number,
                subject_code,
                subject_name,
                exam_type
            ]):
                raise ValueError("All fields are required.")

            if not valid_register_number(register_number):
                raise ValueError("Invalid register number.")

            if maximum_marks <= 0:
                raise ValueError("Invalid maximum marks.")

            if not (0 <= marks_obtained <= maximum_marks):
                raise ValueError("Invalid marks obtained.")

            # Find or create student
            student = Student.query.filter_by(
                register_number=register_number
            ).first()

            if student is None:
                student = Student(
                    register_number=register_number,
                    student_name=student_name,
                    year=year,
                    branch=branch,
                    section=section,
                    semester=semester,
                )
                db.session.add(student)
                db.session.flush()
            else:
                student.student_name = student_name
                if year is not None:
                    student.year = year
                if branch is not None:
                    student.branch = branch
                if section is not None:
                    student.section = section
                if semester is not None:
                    student.semester = semester

            # Find or create subject
            subject = Subject.query.filter_by(
                subject_code=subject_code
            ).first()

            if subject is None:
                subject = Subject(
                    subject_code=subject_code,
                    subject_name=subject_name
                )
                db.session.add(subject)
                db.session.flush()
            else:
                subject.subject_name = subject_name

            # Update examination
            mark.examination.exam_type = exam_type
            mark.examination.exam_date = exam_date

            # Update mark relationships
            mark.student_id = student.id
            mark.subject_id = subject.id

            # Update marks
            mark.marks_obtained = marks_obtained
            mark.maximum_marks = maximum_marks

            # Require admin to publish again
            mark.is_published = False

            db.session.commit()

            return redirect(url_for("admin_marks"))

        except (ValueError, TypeError) as error:

            db.session.rollback()

            mark = db.session.get(Marks, mark_id)

            return render_template(
                "edit_marks.html",
                mark=mark,
                message=str(error)
            )

        except Exception as error:

            db.session.rollback()

            print("EDIT MARKS ERROR:", error)

            return "Unable to update marks.", 500

    return render_template(
        "edit_marks.html",
        mark=mark
    )


# ======================================
# DELETE STUDENT MARKS
# ======================================

@app.route("/delete-marks/<int:mark_id>", methods=["POST"])
def delete_marks(mark_id):

    mark = db.session.get(Marks, mark_id)

    if mark is None:
        return "Mark record not found.", 404

    try:
        db.session.delete(mark)
        db.session.commit()

        return redirect(url_for("admin_marks"))

    except Exception as error:

        db.session.rollback()

        print("DELETE MARKS ERROR:", error)

        return "Unable to delete marks.", 500


# ======================================
# EXPORT PROFESSIONAL PDF REPORT
# ======================================

@app.route("/export/pdf")
def export_pdf():

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle,
        Paragraph, Spacer, Image as RLImage
    )
    from reportlab.lib.units import mm

    marks = Marks.query.order_by(Marks.id.asc()).all()
    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm
    )

    styles = getSampleStyleSheet()

    college_style = ParagraphStyle(
        "CollegeHeading",
        parent=styles["Title"],
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#1C3F60"),
        alignment=1,
        spaceAfter=5
    )

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading2"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#6A5ACD"),
        alignment=1,
        spaceAfter=8
    )

    info_style = ParagraphStyle(
        "ReportInfo",
        parent=styles["Normal"],
        fontSize=9,
        leading=12
    )

    cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontSize=7,
        leading=9
    )

    header_style = ParagraphStyle(
        "TableHeader",
        parent=cell_style,
        textColor=colors.white,
        fontName="Helvetica-Bold",
        alignment=1
    )

    elements = []

    heading = [
        Paragraph("KINGS COLLEGE OF ENGINEERING", college_style),
        Paragraph("EXAM SCAN - STUDENT MARKS REPORT", title_style)
    ]

    logo_path = os.path.join(
        app.root_path, "static", "images", "kings_logo.png"
    )

    if os.path.exists(logo_path):
        logo = RLImage(logo_path, width=58, height=54)

        header = Table([[logo, heading]], colWidths=[75, 650])
        header.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)
        ]))
        elements.append(header)
    else:
        elements.extend(heading)

    generated_date = datetime.now().strftime("%d-%m-%Y %I:%M %p")

    elements.append(Paragraph(
        f"<b>Report Generated:</b> {generated_date}",
        info_style
    ))
    elements.append(Spacer(1, 12))

    data = [[
        Paragraph("Register No.", header_style),
        Paragraph("Student Name", header_style),
        Paragraph("Subject Code", header_style),
        Paragraph("Subject Name", header_style),
        Paragraph("Exam Type", header_style),
        Paragraph("Marks", header_style),
        Paragraph("Max Marks", header_style),
        Paragraph("Status", header_style)
    ]]

    for mark in marks:
        data.append([
            Paragraph(str(mark.student.register_number), cell_style),
            Paragraph(str(mark.student.student_name), cell_style),
            Paragraph(str(mark.subject.subject_code), cell_style),
            Paragraph(str(mark.subject.subject_name), cell_style),
            Paragraph(str(mark.examination.exam_type), cell_style),
            Paragraph(str(mark.marks_obtained), cell_style),
            Paragraph(str(mark.maximum_marks), cell_style),
            Paragraph(
                "Published" if mark.is_published else "Pending",
                cell_style
            )
        ])

    if not marks:
        data.append([
            Paragraph("No student records available.", cell_style),
            "", "", "", "", "", "", ""
        ])

    table = Table(
        data,
        repeatRows=1,
        colWidths=[82, 90, 65, 115, 70, 50, 55, 65]
    )

    table_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1C3F60")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white, colors.HexColor("#EAF4FF")
        ])
    ]

    for row_number, mark in enumerate(marks, start=1):
        status_color = (
            colors.HexColor("#DCFCE7")
            if mark.is_published
            else colors.HexColor("#FEF3C7")
        )

        table_styles.append((
            "BACKGROUND", (7, row_number),
            (7, row_number), status_color
        ))

    table.setStyle(TableStyle(table_styles))
    elements.append(table)

    def add_footer(canvas, doc):
        canvas.saveState()
        page_width, _ = landscape(A4)

        canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
        canvas.line(
            15 * mm, 12 * mm,
            page_width - 15 * mm, 12 * mm
        )

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(
            15 * mm, 7 * mm,
            "EXAM SCAN | Smart Examination Management System"
        )
        canvas.drawRightString(
            page_width - 15 * mm, 7 * mm,
            f"Page {doc.page}"
        )
        canvas.restoreState()

    document.build(
        elements,
        onFirstPage=add_footer,
        onLaterPages=add_footer
    )

    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="Exam_Scan_Professional_Report.pdf",
        mimetype="application/pdf"
    )


# ======================================
# RUN APPLICATION
# ======================================

if __name__ == "__main__":
    app.run(debug=True)