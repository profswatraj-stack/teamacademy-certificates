import csv
import json
import hashlib
import datetime
import io
from pathlib import Path

import qrcode
import fitz
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth

BASE_URL = "https://profswatraj-stack.github.io/teamacademy-certificates/"
DATE_FORMAT = "%d %B %Y"  # Example: 23 November 2026

# ---------- CERTIFICATE LAYOUT ----------
# Coordinates are fractions of the page. For text, y is the baseline from the top.
FIELDS = {
    "name": dict(x=0.106, y=0.339, size=28, font="Times-Bold"),
    "date": dict(x=0.108, y=0.654, size=16, font="Times-Roman"),
    "cert_no": dict(x=0.889, y=0.665, size=16, font="Times-Roman"),
}
NAME_MAX_WIDTH = 0.55

COURSE = dict(
    x=0.106, y=0.521, size=28, min_size=16, font="Times-Bold",
    max_width=0.60, leading=1.10, max_lines=2
)

# White masks hide the text already printed in the base certificate artwork.
COVERS = [
    (0.100, 0.300, 0.555, 0.052),  # printed name placeholder
    (0.100, 0.482, 0.600, 0.110),  # printed course title
    (0.1045, 0.600, 0.285, 0.085), # printed award date
    (0.625, 0.600, 0.285, 0.115),  # printed certificate number
]

# The generic badge is part of certificate.jpg. When a course badge exists,
# this area is covered and the matching badge is drawn in its place.
GENERIC_BADGE_COVER = (0.720, 0.290, 0.205, 0.310)
COURSE_BADGE_BOX = dict(x=0.750, top=0.290, width=0.155, height=0.170)

# Existing QR placement is retained when no course-specific badge is available.
DEFAULT_QR = dict(x=0.780, top=0.450, size=85, label_x=0.830, label_y=0.600)
# With a course badge, the QR is placed below the badge rather than over it.
BADGE_QR = dict(x=0.785, top=0.475, size=75, label_x=0.832, label_y=0.630)
# ----------------------------------------

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "docs/data/certificates.json"
COURSES_FILE = ROOT / "courses.json"
CSV_FILE = ROOT / "input/completions.csv"
TEMPLATE_FILE = ROOT / "certificate.jpg"
PDF_DIR = ROOT / "docs/pdf"
IMG_DIR = ROOT / "docs/img"

PDF_DIR.mkdir(parents=True, exist_ok=True)
IMG_DIR.mkdir(parents=True, exist_ok=True)


def load_courses():
    if not COURSES_FILE.exists():
        raise FileNotFoundError(f"Course catalogue not found: {COURSES_FILE}")
    data = json.loads(COURSES_FILE.read_text(encoding="utf-8"))
    courses = data.get("courses", {})
    if not courses:
        raise ValueError("courses.json must contain a non-empty 'courses' object.")
    return {str(code).strip().upper(): details for code, details in courses.items()}


def find_template(code):
    """Use a course-specific template if present; otherwise use certificate.jpg."""
    for ext in (".jpg", ".jpeg", ".png"):
        candidate = ROOT / "templates" / f"{code}{ext}"
        if candidate.exists():
            return candidate
    if TEMPLATE_FILE.exists():
        return TEMPLATE_FILE
    raise FileNotFoundError("No certificate template found. Add certificate.jpg to the repository root.")


def find_badge(badge_value):
    """Return the configured course badge if it exists; otherwise None."""
    if not badge_value:
        return None
    candidate = (ROOT / badge_value).resolve()
    # Prevent paths in courses.json from escaping the repository.
    if ROOT.resolve() not in candidate.parents and candidate != ROOT.resolve():
        raise ValueError(f"Badge path must be inside the repository: {badge_value}")
    if candidate.is_file():
        return candidate
    return None


def wrap(text, font, size, max_w):
    lines, current = [], ""
    for word in text.split():
        trial = (current + " " + word).strip()
        if stringWidth(trial, font, size) <= max_w or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_badge(c, badge_path, page_width, page_height):
    """Cover the printed generic badge and place the matching course badge."""
    fx, top, fw, fh = GENERIC_BADGE_COVER
    c.setFillColorRGB(1, 1, 1)
    c.rect(page_width * fx, page_height * (1 - top - fh),
           page_width * fw, page_height * fh, stroke=0, fill=1)
    c.setFillColorRGB(0, 0, 0)

    box = COURSE_BADGE_BOX
    c.drawImage(
        ImageReader(str(badge_path)),
        page_width * box["x"],
        page_height * (1 - box["top"] - box["height"]),
        width=page_width * box["width"],
        height=page_height * box["height"],
        preserveAspectRatio=True,
        anchor="c",
        mask="auto",
    )


def build(row, certificate_id, issued_date, template_path, badge_path=None):
    image_width, image_height = Image.open(template_path).size
    page_width = 842.0
    page_height = page_width * image_height / image_width

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(page_width, page_height))
    pdf.drawImage(str(template_path), 0, 0, page_width, page_height)

    # Hide printed placeholders in the template.
    pdf.setFillColorRGB(1, 1, 1)
    for fx, top, fw, fh in COVERS:
        pdf.rect(page_width * fx, page_height * (1 - top - fh),
                 page_width * fw, page_height * fh, stroke=0, fill=1)
    pdf.setFillColorRGB(0, 0, 0)

    # Student name.
    name_field = FIELDS["name"]
    name_size = name_field["size"]
    while stringWidth(row["student"], name_field["font"], name_size) > page_width * NAME_MAX_WIDTH and name_size > 12:
        name_size -= 1
    pdf.setFont(name_field["font"], name_size)
    pdf.drawString(page_width * name_field["x"], page_height * (1 - name_field["y"]), row["student"])

    # Course title.
    course_size = COURSE["size"]
    while True:
        lines = wrap(row["course_name"], COURSE["font"], course_size, page_width * COURSE["max_width"])
        if len(lines) <= COURSE["max_lines"] or course_size <= COURSE["min_size"]:
            break
        course_size -= 1
    pdf.setFont(COURSE["font"], course_size)
    for index, line in enumerate(lines[:COURSE["max_lines"]]):
        pdf.drawString(
            page_width * COURSE["x"],
            page_height * (1 - COURSE["y"]) - index * course_size * COURSE["leading"],
            line,
        )

    # Date and certificate number.
    date_field = FIELDS["date"]
    pdf.setFont(date_field["font"], date_field["size"])
    pdf.drawString(page_width * date_field["x"], page_height * (1 - date_field["y"]),
                   "Awarded on " + issued_date.strftime(DATE_FORMAT))

    number_field = FIELDS["cert_no"]
    pdf.setFont(number_field["font"], number_field["size"])
    pdf.drawRightString(page_width * number_field["x"], page_height * (1 - number_field["y"]),
                        "Certificate No: " + certificate_id)

    # Replace the generic badge only when the configured course badge exists.
    if badge_path:
        draw_badge(pdf, badge_path, page_width, page_height)
        qr_layout = BADGE_QR
    else:
        qr_layout = DEFAULT_QR

    qr_buffer = io.BytesIO()
    qrcode.make(f"{BASE_URL}?id={certificate_id}").save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    qr_size = qr_layout["size"]
    pdf.drawImage(
        ImageReader(qr_buffer),
        page_width * qr_layout["x"],
        page_height * (1 - qr_layout["top"]) - qr_size,
        qr_size,
        qr_size,
    )
    pdf.setFont("Helvetica", 8)
    pdf.drawCentredString(page_width * qr_layout["label_x"],
                          page_height * (1 - qr_layout["label_y"]), "Scan to verify")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def course_code_from_record(record):
    code = (record.get("course_code") or "").strip().upper()
    if code:
        return code
    # Backward compatibility for older registry entries such as TA-2026-MSO-0001.
    parts = str(record.get("id", "")).split("-")
    return parts[2].upper() if len(parts) >= 4 else ""


def generate_one(student, course_code, course_name, certificate_id, issued_date, course_info):
    normalized_row = {"student": student, "course_name": course_name}
    template_path = find_template(course_code)
    badge_path = find_badge(course_info.get("badge"))
    if course_info.get("badge") and not badge_path:
        print(f"WARNING: Badge not found for {course_code}: {course_info['badge']}. Using the template badge.")

    pdf_data = build(normalized_row, certificate_id, issued_date, template_path, badge_path)
    (PDF_DIR / f"{certificate_id}.pdf").write_bytes(pdf_data)
    with fitz.open(stream=pdf_data, filetype="pdf") as document:
        document[0].get_pixmap(dpi=110).save(str(IMG_DIR / f"{certificate_id}.jpg"))

    return {
        "id": certificate_id,
        "student": student,
        "course": course_name,
        "course_code": course_code,
        "issued": issued_date.isoformat(),
        "sha256": hashlib.sha256(pdf_data).hexdigest(),
    }


def main():
    courses = load_courses()
    registry = json.loads(REG.read_text(encoding="utf-8")) if REG.exists() else []
    today = datetime.date.today()

    if not CSV_FILE.exists():
        raise FileNotFoundError(f"Input CSV not found: {CSV_FILE}")

    # First regenerate every certificate already in the public registry.
    # This means uploading/replacing a badge also updates previously issued certificates,
    # even if their original CSV rows have since been removed.
    registered_keys = set()
    for record in registry:
        student = (record.get("student") or "").strip()
        certificate_id = record.get("id", "")
        course_code = course_code_from_record(record)
        if not student or not certificate_id:
            continue
        if course_code not in courses:
            print(f"WARNING: Cannot regenerate {certificate_id}; course code '{course_code}' is not in courses.json.")
            continue

        course_info = courses[course_code]
        course_name = (course_info.get("name") or record.get("course") or "").strip()
        try:
            issued_date = datetime.date.fromisoformat(record.get("issued", ""))
        except (TypeError, ValueError):
            issued_date = today

        record.update(generate_one(student, course_code, course_name, certificate_id,
                                   issued_date, course_info))
        registered_keys.add((student.casefold(), course_code))
        print("Regenerated", certificate_id)

    # Then issue certificates for CSV rows not already represented in the registry.
    with CSV_FILE.open(newline="", encoding="utf-8-sig") as csv_file:
        rows = list(csv.DictReader(csv_file))

    for row in rows:
        student = (row.get("student") or "").strip()
        if not student:
            continue

        course_code = (row.get("course_code") or "").strip().upper()
        if course_code not in courses:
            allowed = ", ".join(courses.keys())
            raise ValueError(
                f"Unsupported course_code '{course_code}'. Add it to courses.json. "
                f"Supported codes: {allowed}"
            )

        course_info = courses[course_code]
        course_name = (course_info.get("name") or row.get("course_name") or "").strip()
        if not course_name:
            raise ValueError(f"No course name configured for course_code '{course_code}' in courses.json")

        key = (student.casefold(), course_code)
        if key in registered_keys:
            continue

        sequence = sum(1 for item in registry if f"-{course_code}-" in item.get("id", "")) + 1
        certificate_id = f"TA-{today.year}-{course_code}-{sequence:04d}"
        record = generate_one(student, course_code, course_name, certificate_id, today, course_info)
        registry.append(record)
        registered_keys.add(key)
        print("Issued", certificate_id)

    REG.parent.mkdir(parents=True, exist_ok=True)
    REG.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
