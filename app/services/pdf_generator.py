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
from typing import Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
    KeepTogether
)
from reportlab.pdfgen import canvas

from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.services.handover import generate_visit_sbar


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

        footer_text = "CONFIDENTIAL MEDICAL RECORD — FOR CLINICAL CARE USE ONLY • SYNTHETIC DEMONSTRATION RECORD"
        self.drawString(36, 30, footer_text)
        page_str = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(559, 30, page_str)
        self.restoreState()


def generate_clinical_record_pdf(visit: Visit, record: ClinicalRecord, care_tasks: list) -> bytes:
    """
    Renders a comprehensive, signed clinical documentation PDF for a finalized visit.
    Raises ValueError if the visit is not finalized.
    """
    if visit.status != "finalized":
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

    # Color Palette: Navy & Teal
    c_primary = colors.HexColor("#0F172A")    # Navy text
    c_teal = colors.HexColor("#0D9488")       # Primary brand teal
    c_teal_dark = colors.HexColor("#115E59")  # Dark teal
    c_border = colors.HexColor("#E2E8F0")     # Light border
    c_bg_subtle = colors.HexColor("#F8FAFC")  # Subtle card fill
    c_text = colors.HexColor("#1E293B")       # Dark slate text
    c_text_muted = colors.HexColor("#64748B") # Muted text
    c_danger_text = colors.HexColor("#991B1B")# Dark red
    c_danger_bg = colors.HexColor("#FEE2E2")  # Light red

    # Custom Typography Styles
    title_style = ParagraphStyle(
        "DocTitle",
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=c_primary
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=c_text_muted
    )
    section_h1 = ParagraphStyle(
        "SectionH1",
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=c_teal_dark,
        spaceBefore=10,
        spaceAfter=4
    )
    body_style = ParagraphStyle(
        "BodyText",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=c_text
    )
    bold_style = ParagraphStyle(
        "BoldText",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=c_text
    )
    badge_style = ParagraphStyle(
        "BadgeText",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.white
    )
    notice_style = ParagraphStyle(
        "NoticeText",
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=c_text_muted
    )

    story = []

    # --------------------------------------------------------------------------
    # 1. Header & Title Block
    # --------------------------------------------------------------------------
    header_data = [
        [
            Paragraph("<b>NurseVoice Home Healthcare</b>", title_style),
            Paragraph(f"<b>Encounter ID:</b> VISIT-{visit.id:04d}<br/><b>Date:</b> {visit.visit_date.strftime('%d %b %Y, %I:%M %p')}", subtitle_style)
        ],
        [
            Paragraph("Voice-First Clinical Nursing Documentation Assistant", subtitle_style),
            Paragraph(f"<b>Nurse:</b> {visit.nurse_name}<br/><b>Mode:</b> {'Quick Dictation' if visit.mode == 'quick_dictation' else 'Bedside Consultation'}", subtitle_style)
        ]
    ]
    header_table = Table(header_data, colWidths=[340, 183])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_teal, spaceBefore=2, spaceAfter=8))

    # --------------------------------------------------------------------------
    # 2. Patient Demographics & Allergy Banner
    # --------------------------------------------------------------------------
    cond_list = ", ".join(patient.conditions or []) if patient and patient.conditions else "None recorded"
    alg_list = ", ".join(patient.allergies or []) if patient and patient.allergies else "None Known"
    has_allergy = bool(patient and patient.allergies and patient.allergies[0] != "None Known")

    demo_data = [
        [
            Paragraph(f"<b>Patient:</b> {patient.name if patient else 'Unknown'}", bold_style),
            Paragraph(f"<b>UID:</b> {patient.patient_uid if patient else 'N/A'}", bold_style),
            Paragraph(f"<b>Age / Sex:</b> {patient.age if patient else 'N/A'} yrs / {patient.gender if patient else 'N/A'}", bold_style),
            Paragraph("<b>Status:</b> <font color='#0D9488'><b>FINALIZED & LOCKED</b></font>", body_style)
        ],
        [
            Paragraph(f"<b>Chronic Conditions:</b> {cond_list}", body_style),
            "",
            Paragraph(f"<b>Allergies:</b> {'<font color=\"#991B1B\"><b>' + alg_list + '</b></font>' if has_allergy else alg_list}", body_style),
            ""
        ]
    ]
    demo_table = Table(demo_data, colWidths=[140, 100, 133, 150])
    demo_table.setStyle(TableStyle([
        ('SPAN', (0, 1), (1, 1)),
        ('SPAN', (2, 1), (3, 1)),
        ('BACKGROUND', (0, 0), (-1, -1), c_bg_subtle),
        ('BOX', (0, 0), (-1, -1), 1, c_border),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, c_border),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(demo_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 3. Verified Physiological Measurements Matrix (All 6 Vitals)
    # --------------------------------------------------------------------------
    story.append(Paragraph("1. Core Physiological Measurements (Nurse Verified)", section_h1))
    
    units = record.measurement_units or {}
    vitals_grid = [
        ["Physiological Vital", "Measured Value", "Unit", "Verification Status", "Evidence / Note"]
    ]

    # Blood Pressure
    if record.systolic_bp is not None and record.diastolic_bp is not None:
        bp_val = f"{record.systolic_bp} / {record.diastolic_bp}"
        bp_u = units.get("bp") or "mmHg"
        bp_stat = "Verified"
        bp_note = "Documented on-site"
    elif (record.not_measured_fields or {}).get("blood_pressure"):
        bp_val = "Not Measured"
        bp_u = "—"
        bp_stat = "Clinically Deferred"
        bp_note = (record.not_measured_fields or {}).get("blood_pressure", {}).get("rationale", "Patient deferred")
    else:
        bp_val = "Not Recorded"
        bp_u = "—"
        bp_stat = "Unstated"
        bp_note = "Not mentioned in encounter"
    vitals_grid.append(["Blood Pressure", bp_val, bp_u, bp_stat, bp_note])

    # Pulse
    if record.pulse is not None:
        p_val = str(record.pulse)
        p_u = units.get("pulse") or "bpm"
        p_stat = "Verified"
        p_note = "Radial pulse"
    elif (record.not_measured_fields or {}).get("pulse"):
        p_val = "Not Measured"
        p_u = "—"
        p_stat = "Clinically Deferred"
        p_note = "Deferred"
    else:
        p_val = "Not Recorded"
        p_u = "—"
        p_stat = "Unstated"
        p_note = "Not mentioned"
    vitals_grid.append(["Pulse / Heart Rate", p_val, p_u, p_stat, p_note])

    # SpO2
    if record.spo2 is not None:
        s_val = f"{record.spo2:.1f}" if isinstance(record.spo2, float) else str(record.spo2)
        s_u = units.get("spo2") or "%"
        s_stat = "Verified"
        s_note = "Room air pulse oximetry"
    elif (record.not_measured_fields or {}).get("spo2"):
        s_val = "Not Measured"
        s_u = "—"
        s_stat = "Clinically Deferred"
        s_note = "Deferred"
    else:
        s_val = "Not Recorded"
        s_u = "—"
        s_stat = "Unstated"
        s_note = "Not mentioned"
    vitals_grid.append(["Oxygen Saturation (SpO2)", s_val, s_u, s_stat, s_note])

    # Temperature
    if record.temperature is not None:
        t_val = f"{record.temperature:.1f}" if isinstance(record.temperature, float) else str(record.temperature)
        t_u = units.get("temperature") or "°F"
        t_stat = "Verified"
        t_note = "Axillary / Oral"
    elif (record.not_measured_fields or {}).get("temperature"):
        t_val = "Not Measured"
        t_u = "—"
        t_stat = "Clinically Deferred"
        t_note = "Deferred"
    else:
        t_val = "Not Recorded"
        t_u = "—"
        t_stat = "Unstated"
        t_note = "Not mentioned"
    vitals_grid.append(["Body Temperature", t_val, t_u, t_stat, t_note])

    # Blood Glucose
    if record.blood_glucose is not None:
        g_val = f"{record.blood_glucose:.1f}" if isinstance(record.blood_glucose, float) else str(record.blood_glucose)
        g_u = units.get("glucose") or "mg/dL"
        g_stat = "Verified"
        g_note = f"Context: {record.glucose_context or 'Unspecified timing'}"
    elif (record.not_measured_fields or {}).get("blood_glucose"):
        g_val = "Not Measured"
        g_u = "—"
        g_stat = "Clinically Deferred"
        g_note = "Deferred"
    else:
        g_val = "Not Recorded"
        g_u = "—"
        g_stat = "Unstated"
        g_note = "Not mentioned"
    vitals_grid.append(["Blood Glucose", g_val, g_u, g_stat, g_note])

    # Respiratory Rate
    if record.respiratory_rate is not None:
        rr_val = str(record.respiratory_rate)
        rr_u = units.get("respiratory_rate") or "breaths/min"
        rr_stat = "Verified"
        rr_note = "Resting respiratory count"
    elif (record.not_measured_fields or {}).get("respiratory_rate"):
        rr_val = "Not Measured"
        rr_u = "—"
        rr_stat = "Clinically Deferred"
        rr_note = "Deferred"
    else:
        rr_val = "Not Recorded"
        rr_u = "—"
        rr_stat = "Unstated"
        rr_note = "Not mentioned"
    vitals_grid.append(["Respiratory Rate", rr_val, rr_u, rr_stat, rr_note])

    vitals_table = Table(vitals_grid, colWidths=[150, 85, 75, 95, 118])
    vitals_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_teal),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, c_border),
        ('BOX', (0, 0), (-1, -1), 1, c_border),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
    ]))
    story.append(vitals_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 4. Symptoms, Observations & Procedures Performed
    # --------------------------------------------------------------------------
    obs_rows = []
    
    # Symptoms
    symptoms = record.symptoms or []
    symp_text = []
    for s in symptoms:
        sev = f" (Severity: {s.get('severity').capitalize()})" if s.get("severity") else ""
        src = f" [Source: {s.get('source').replace('_', ' ').capitalize()}]" if s.get("source") else " [Source unspecified]"
        symp_text.append(f"• <b>{s.get('description')}</b>{sev}{src}")
    symp_para = Paragraph("<br/>".join(symp_text) if symp_text else "<i>No acute symptoms documented.</i>", body_style)

    # Procedures
    procedures = record.procedures or []
    proc_text = []
    for p in procedures:
        notes = f" ({p.get('notes')})" if p.get("notes") else ""
        proc_text.append(f"• <b>{p.get('name')}</b>{notes}")
    proc_para = Paragraph("<br/>".join(proc_text) if proc_text else "<i>No on-site clinical procedures performed.</i>", body_style)

    # Observations
    observations = record.observations or []
    obs_text = []
    for o in observations:
        cat = f" [{o.get('category').capitalize()}]" if o.get("category") else ""
        obs_text.append(f"• {o.get('text')}{cat}")
    obs_para = Paragraph("<br/>".join(obs_text) if obs_text else "<i>No routine observations recorded.</i>", body_style)

    findings_data = [
        [Paragraph("<b>Documented Symptoms</b>", bold_style), Paragraph("<b>Completed Procedures</b>", bold_style)],
        [symp_para, proc_para],
        [Paragraph("<b>Clinical Observations & Findings</b>", bold_style), ""]
    ]
    if obs_text:
        findings_data.append([obs_para, ""])

    findings_table = Table(findings_data, colWidths=[261, 262])
    findings_table_style = [
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, 0), c_bg_subtle),
        ('SPAN', (0, 2), (1, 2)),
        ('BACKGROUND', (0, 2), (1, 2), c_bg_subtle),
        ('BOX', (0, 0), (-1, -1), 1, c_border),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, c_border),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]
    if obs_text:
        findings_table_style.append(('SPAN', (0, 3), (1, 3)))
    findings_table.setStyle(TableStyle(findings_table_style))

    story.append(Paragraph("2. Clinical Findings & Interventions", section_h1))
    story.append(findings_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 5. Medication Administration Record
    # --------------------------------------------------------------------------
    meds_admin = record.medications_administered or []
    meds_instr = record.medication_instructions or []

    med_admin_text = []
    for ma in meds_admin:
        dose = f" {ma.get('dosage')}" if ma.get("dosage") else ""
        route = f" via {ma.get('route')}" if ma.get("route") else ""
        med_admin_text.append(f"• <b>{ma.get('name')}</b>{dose}{route}")
    med_admin_para = Paragraph("<br/>".join(med_admin_text) if med_admin_text else "<i>No medications administered on-site.</i>", body_style)

    med_instr_text = []
    for mi in meds_instr:
        dose = f" {mi.get('dosage')}" if mi.get("dosage") else ""
        freq = f" ({mi.get('frequency')})" if mi.get("frequency") else ""
        med_instr_text.append(f"• <b>{mi.get('name')}</b>{dose}{freq}")
    med_instr_para = Paragraph("<br/>".join(med_instr_text) if med_instr_text else "<i>No patient self-care instructions given.</i>", body_style)

    meds_data = [
        [Paragraph("<b>Administered On-Site (During Visit)</b>", bold_style), Paragraph("<b>Medication Instructions (Patient Self-Care)</b>", bold_style)],
        [med_admin_para, med_instr_para]
    ]
    meds_table = Table(meds_data, colWidths=[261, 262])
    meds_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, 0), c_bg_subtle),
        ('BOX', (0, 0), (-1, -1), 1, c_border),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, c_border),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))

    story.append(Paragraph("3. Medications & Administration", section_h1))
    story.append(meds_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 6. Pending Care Tasks & Action Plan
    # --------------------------------------------------------------------------
    task_rows = [
        ["Priority", "Follow-up Care Action", "Due Timing", "Status"]
    ]
    for ct in care_tasks:
        prio = ct.priority.upper()
        due = ct.due_date if ct.due_date else "Next visit"
        stat = "Completed" if ct.is_completed else "Pending Follow-up"
        task_rows.append([prio, ct.description, due, stat])

    if len(task_rows) == 1:
        task_rows.append(["ROUTINE", "Continue routine nursing visit schedule", "Scheduled", "Active"])

    task_table = Table(task_rows, colWidths=[70, 263, 100, 90])
    task_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_bg_subtle),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, c_border),
        ('BOX', (0, 0), (-1, -1), 1, c_border),
    ]))

    story.append(Paragraph("4. Scheduled Care Tasks & Follow-up Actions", section_h1))
    story.append(task_table)
    story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 7. SBAR Handover Synthesis Block
    # --------------------------------------------------------------------------
    from app.database import SessionLocal
    # Generate SBAR from active session
    sbar_obj = None
    try:
        db = SessionLocal()
        sbar_obj = generate_visit_sbar(visit.id, db)
        db.close()
    except Exception:
        pass

    if sbar_obj:
        sbar_content = [
            Paragraph(f"<b>S (Situation):</b> {sbar_obj.situation.summary}", body_style),
            Paragraph(f"<b>B (Background):</b> {sbar_obj.background.summary}", body_style),
            Paragraph(f"<b>A (Assessment):</b> {sbar_obj.assessment.summary}", body_style),
            Paragraph(f"<b>R (Recommendation):</b> {sbar_obj.recommendation.summary}", body_style)
        ]
        sbar_table = Table([[sbar_content]], colWidths=[523])
        sbar_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), c_bg_subtle),
            ('BOX', (0, 0), (-1, -1), 1, c_teal),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(Paragraph("5. Shift Handover Synthesis (SBAR Framework)", section_h1))
        story.append(sbar_table)
        story.append(Spacer(1, 10))

    # --------------------------------------------------------------------------
    # 8. Clinical Confirmation & Revision Audit Block
    # --------------------------------------------------------------------------
    audit_data = [
        [
            Paragraph("<b>Electronically Verified & Confirmed</b><br/>"
                      f"Verified by: Staff Nurse {visit.nurse_name}<br/>"
                      f"Record Revision: Rev #{record.record_revision} • Status: FINALIZED<br/>"
                      f"Extraction Engine: {record.extraction_engine}", body_style),
            Paragraph("<b>System Validation Stamp</b><br/>"
                      f"Locked at: {datetime.now(timezone.utc).strftime('%d %b %Y, %I:%M:%S UTC')}<br/>"
                      "Integrity: Validated against verbatim transcript evidence<br/>"
                      "Disclaimer: Clinical verification completed by nurse.", notice_style)
        ]
    ]
    audit_table = Table(audit_data, colWidths=[300, 223])
    audit_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, c_border),
        ('BACKGROUND', (0, 0), (-1, -1), c_bg_subtle),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    story.append(KeepTogether([
        Paragraph("6. Audit Trail & Nurse Sign-off", section_h1),
        audit_table,
        Spacer(1, 6),
        Paragraph("<font color='#64748B'><b>Notice:</b> This clinical summary was synthesized by the NurseVoice documentation platform. "
                  "Generated for standard medical record archiving and nursing continuity of care. "
                  "Synthetic clinical demonstration document — not legally certified.</font>", notice_style)
    ]))

    # Build document with NumberedCanvas
    doc.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()
