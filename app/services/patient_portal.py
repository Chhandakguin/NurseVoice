"""Allowlisted patient-facing view shared by the portal and its PDF report."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.models import ClinicalRecord, Visit
from app.services.handover import measurements, verified


def released_visits(db, patient_id):
    return db.query(Visit).join(ClinicalRecord).filter(
        Visit.patient_id == patient_id, Visit.status == "finalized",
        ClinicalRecord.verification_status == "finalized", ClinicalRecord.confirmed_by_nurse.is_(True)
    ).order_by(Visit.visit_date.desc(), Visit.id.desc())


def documented_items(items, keys):
    return [" · ".join(str(item[key]) for key in keys if item.get(key)) for item in verified(items)]


def patient_visit(visit):
    record = visit.clinical_record
    return {
        "id": visit.id, "date": visit.visit_date.strftime("%Y-%m-%d"),
        "measurements": [row for row in measurements(record) if row["status"] == "Verified"],
        "sections": {
            "Symptoms": documented_items(record.symptoms, ("description", "severity")),
            "Observations": documented_items(record.observations, ("text",)),
            "Procedures": documented_items(record.procedures, ("name", "notes")),
            "Medication given": documented_items(record.medications_administered, ("name", "dosage", "route", "time_given")),
            "Medication instructions": documented_items(record.medication_instructions, ("name", "dosage", "frequency", "timing_notes")),
            "Care instructions": [t.description + (f" (due {t.due_date})" if t.due_date else "")
                                  for t in visit.care_tasks if t.is_verified],
        }
    }


def trends(visits):
    series = {}
    for visit in reversed(visits):
        for row in visit["measurements"]:
            if row["unit"] and (row["label"] != "Blood Glucose" or row["context"]):
                key = (row["label"], row["unit"], row["context"])
                series.setdefault(key, []).append(f"{visit['date']} — {row['display']}")
    return [(key[0], points) for key, points in series.items() if len(points) >= 2]


def patient_pdf(name, visit):
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    content = [Paragraph("NurseVoice visit report", styles["Title"]),
               Paragraph(escape(name) + " — " + visit["date"], styles["Heading2"])]
    sections = {"Verified measurements": [r["label"] + ": " + r["display"] for r in visit["measurements"]],
                **visit["sections"]}
    for heading, lines in sections.items():
        if lines:
            content.append(Paragraph(heading, styles["Heading2"]))
            content.extend(Paragraph(escape(line), styles["BodyText"]) for line in lines)
    SimpleDocTemplate(buffer, title="NurseVoice finalized visit").build(content)
    return buffer.getvalue()

