"""
Professional Clinical Visit Summary PDF Generator.
Uses ReportLab Platypus engine.
Formatted for A4 printing with running headers, footers, page numbering,
confidentiality warnings, patient demographics, verified measurements matrix,
symptoms, procedures, medications, care tasks, and SBAR handover summary.
Strictly blocks export of unfinalized clinical documentation.
"""

import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    HRFlowable,
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.pdfgen import canvas

from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.services.handover import allergy_text, finalized_task_states, measurements, task_detail, verified


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to calculate total page count and draw running header/footer.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_header_footer(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_header_footer(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))  # Slate-500

        # Running Header (pages > 1)
        if self._pageNumber > 1:
            self.drawString(36, 806, "NurseVoice Home Healthcare — Clinical Documentation Record")
            self.setStrokeColor(colors.HexColor("#CBD5E1"))
            self.setLineWidth(0.5)
            self.line(36, 800, 559, 800)

        # Running Footer (all pages)
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(36, 42, 559, 42)

        footer_text = "NurseVoice  |  Confidential  |  Synthetic demonstration record"
        self.drawString(36, 30, footer_text)
        page_str = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(559, 30, page_str)
        self.restoreState()


def generate_clinical_record_pdf(visit: Visit, record: ClinicalRecord, sbar) -> bytes:
    """
    Renders a comprehensive, clinical documentation PDF for a finalized visit.
    Raises ValueError if the visit is not finalized.
    """
    if visit.status != "finalized" or not record.confirmed_by_nurse or record.verification_status != "finalized":
        raise ValueError(f"Cannot generate official clinical PDF for unfinalized Visit #{visit.id}. Record must be finalized.")

    patient = visit.patient
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=48,
        bottomMargin=54
    )

    styles = getSampleStyleSheet()

    # Color Palette: Navy & Teal (NurseVoice Premium)
    c_navy = colors.HexColor("#0F172A")       # Deep Navy
    c_teal = colors.HexColor("#0D9488")       # Primary Teal
    c_teal_light = colors.HexColor("#F0FDFA")  # Very Light Teal BG
    c_border = colors.HexColor("#E2E8F0")     # Slate-200
    c_text = colors.HexColor("#1E293B")       # Slate-800
    c_text_muted = colors.HexColor("#64748B") # Slate-500
    c_danger = colors.HexColor("#991B1B")     # Dark Red
    c_danger_bg = colors.HexColor("#FEF2F2")  # Light Red BG

    # Custom Typography Styles
    title_style = ParagraphStyle(
        "DocTitle",
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=c_navy
    )
    h1_style = ParagraphStyle(
        "SectionH1",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=c_navy,
        spaceBefore=12,
        spaceAfter=6,
        leftIndent=0
    )
    label_style = ParagraphStyle(
        "LabelText",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=c_text_muted,
        textTransform='uppercase'
    )
    body_style = ParagraphStyle(
        "BodyText",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=c_text
    )
    body_bold = ParagraphStyle(
        "BodyBold",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=c_text
    )
    vital_value_style = ParagraphStyle(
        "VitalValue",
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=14,
        textColor=c_teal,
        alignment=1 # Center
    )
    vital_label_style = ParagraphStyle(
        "VitalLabel",
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=8,
        textColor=c_text_muted,
        alignment=1,
        textTransform='uppercase'
    )
    allergy_style = ParagraphStyle(
        "AllergyText",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.white,
        alignment=1
    )
    footer_style = ParagraphStyle(
        "FooterText",
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        textColor=c_text_muted
    )

    story = []

    # --------------------------------------------------------------------------
    # 1. Branded Header
    # --------------------------------------------------------------------------
    header_data = [
        [
            Paragraph("NurseVoice", title_style),
            Paragraph(f"<b>Encounter:</b> VISIT-{visit.id:04d}", body_style)
        ],
        [
            Paragraph("Professional Clinical Documentation", body_style),
            Paragraph(f"<b>Date:</b> {visit.visit_date.strftime('%d %b %Y, %H:%M')}", body_style)
        ]
    ]
    header_table = Table(header_data, colWidths=[380, 143])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
    ]))
    story.append(header_table)
    story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceBefore=4, spaceAfter=8))

    # --------------------------------------------------------------------------
    # 2. Patient Profile & Allergy Warning
    # --------------------------------------------------------------------------
    alg_list = allergy_text(patient)
    allergy_data = [[Paragraph(f"ALLERGIES: {escape(alg_list)}", allergy_style)]]
    allergy_table = Table(allergy_data, colWidths=[523])
    allergy_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), c_danger),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(allergy_table)
    story.append(Spacer(1, 6))

    patient_data = [
        [
            Paragraph("Patient Name", label_style),
            Paragraph("Patient UID", label_style),
            Paragraph("Age / Gender", label_style),
            Paragraph("Document Status", label_style)
        ],
        [
            Paragraph(escape(patient.name), body_bold),
            Paragraph(escape(patient.patient_uid), body_bold),
            Paragraph(f"{patient.age if patient else 'N/A'}Y / {escape(patient.gender)}", body_bold),
            Paragraph("FINALIZED", body_bold)
        ]
    ]
    patient_table = Table(patient_data, colWidths=[180, 120, 110, 113])
    patient_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 1), (-1, 1), 6),
        ('LINEBELOW', (0, 1), (-1, 1), 0.5, c_border),
    ]))
    story.append(patient_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 3. Vital Signs (3x2 Card Layout)
    # --------------------------------------------------------------------------
    story.append(Paragraph("1. Vital Measurements", h1_style))

    def make_vital_card(label, value, unit):
        return Table([
            [Paragraph(label, vital_label_style)],
            [Paragraph(f"{value}<font size='8'> {unit}</font>", vital_value_style)]
        ], colWidths=[174])

    cards = [make_vital_card(row["label"], escape(row["display"]),
                            "Verified" if row["status"] == "Verified" else "")
             for row in measurements(record)]
    vitals_grid = [cards[:3], cards[3:]]
    vitals_table = Table(vitals_grid, colWidths=[174, 174, 174])
    vitals_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('BACKGROUND', (0, 0), (-1, -1), c_teal_light),
    ]))
    story.append(vitals_table)
    story.append(Spacer(1, 12))

    # --------------------------------------------------------------------------
    # 4. Clinical Findings & Interventions
    # --------------------------------------------------------------------------
    story.append(Paragraph("2. Clinical Findings", h1_style))
    
    findings_data = []
    for label, items, fields in (
        ("Reported symptoms", record.symptoms, ("description", "severity", "source")),
        ("Nursing observations", record.observations, ("text", "category")),
        ("Procedures", record.procedures, ("name", "notes")),
        ("Administered medications", record.medications_administered, ("name", "dosage", "route", "time_given", "time")),
        ("Medication instructions", record.medication_instructions, ("name", "dosage", "route", "frequency", "timing_notes", "time", "instructions")),
    ):
        for item in verified(items):
            detail = " · ".join(str(item[key]) for key in fields if item.get(key))
            findings_data.append([Paragraph(label, label_style), Paragraph(escape(detail), body_style)])
    for task, completed in finalized_task_states(visit):
        findings_data.append([Paragraph("Care task at finalization", label_style),
                              Paragraph(escape(task_detail(task, completed)), body_style)])
    if not findings_data:
        findings_data.append([Paragraph("Clinical findings", label_style), Paragraph("Not recorded", body_style)])
    findings_table = Table(findings_data, colWidths=[150, 373], splitInRow=1)
    findings_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, c_border),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(findings_table)

    # --------------------------------------------------------------------------
    # 5. SBAR Handover (Separated Sections)
    # --------------------------------------------------------------------------
    story.append(Paragraph("3. SBAR Handover Synthesis", h1_style))
    
    for section in (sbar.situation, sbar.background, sbar.assessment, sbar.recommendation):
        story.append(Paragraph(f"<b>{escape(section.title)}:</b> {escape(section.summary)}", body_style))
    event = next((event for event in reversed(visit.audit_logs)
                  if event.action == "finalized" and event.revision == record.record_revision), None)
    finalized = event.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC") if event else "unavailable"
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    story.append(Spacer(1, 5))
    story.append(Paragraph(f"Documenting nurse: {escape(visit.nurse_name)} · Revision {record.record_revision}"
                           f" · Engine: {escape(record.extraction_engine or 'unavailable')}<br/>"
                           f"Finalization time: {finalized} · PDF generated: {generated}", footer_style))

    # Build document with NumberedCanvas
    doc.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()
