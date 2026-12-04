from pathlib import Path
from textwrap import dedent

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Self-Healing_Autonomous_Text-to-SQL_Project_Report.docx"
ASSET_DIR = ROOT / ".report_assets"
ASSET_DIR.mkdir(exist_ok=True)

BLACK = "000000"
CHARCOAL = "333333"
MID_GRAY = "666666"
LIGHT_GRAY = "F2F2F2"
PALE_BLUE = "EAF2F8"
GREEN = "2E7D32"
WHITE = "FFFFFF"


def font_file(name: str):
    candidates = [
        Path("C:/Windows/Fonts") / name,
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/times.ttf"),
    ]
    return next((p for p in candidates if p.exists()), None)


def make_architecture_image(path: Path):
    width, height = 1700, 1000
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    pil_black = "#" + BLACK
    pil_charcoal = "#" + CHARCOAL
    pil_mid_gray = "#" + MID_GRAY
    title_font = ImageFont.truetype(str(font_file("arialbd.ttf")), 42) if font_file("arialbd.ttf") else ImageFont.load_default()
    label_font = ImageFont.truetype(str(font_file("arial.ttf")), 25) if font_file("arial.ttf") else ImageFont.load_default()
    small_font = ImageFont.truetype(str(font_file("arial.ttf")), 21) if font_file("arial.ttf") else ImageFont.load_default()

    draw.text((width // 2, 35), "Self-Healing Text-to-SQL Architecture", fill=pil_black, anchor="ma", font=title_font)

    def box(x, y, w, h, text, fill, outline=CHARCOAL):
        draw.rounded_rectangle((x, y, x + w, y + h), radius=20, fill="#" + fill, outline=pil_charcoal, width=3)
        draw.multiline_text((x + w / 2, y + h / 2), text, fill=pil_black, anchor="mm", align="center", spacing=5, font=label_font)

    def arrow(x1, y1, x2, y2, text=None, dashed=False):
        draw.line((x1, y1, x2, y2), fill=pil_charcoal, width=4)
        head = 14
        if x2 >= x1:
            draw.polygon([(x2, y2), (x2 - head, y2 - head // 2), (x2 - head, y2 + head // 2)], fill=pil_charcoal)
        else:
            draw.polygon([(x2, y2), (x2 + head, y2 - head // 2), (x2 + head, y2 + head // 2)], fill=pil_charcoal)
        if text:
            draw.text(((x1 + x2) / 2, (y1 + y2) / 2 - 25), text, fill=pil_mid_gray, anchor="mm", font=small_font)

    box(70, 175, 240, 105, "User\nquestion", PALE_BLUE)
    box(380, 175, 300, 105, "Streamlit UI\nor CLI", "E8F5E9")
    box(760, 145, 330, 165, "LangGraph\nStateGraph", "FFF3E0")
    box(1170, 90, 245, 105, "Inspect live\nschema", "EDE7F6")
    box(1170, 250, 245, 105, "Generate or\nrepair SQL", "EDE7F6")
    box(1170, 410, 245, 105, "Validate\nread-only SQL", "EDE7F6")
    box(1170, 570, 245, 105, "Execute in\nPostgreSQL", "EDE7F6")
    box(825, 710, 275, 115, "Error?\nRetry count < 2", "FFEBEE")
    box(430, 710, 280, 115, "Pydantic\nAgentResponse", "E0F2F1")
    box(70, 710, 240, 115, "Rows, SQL,\nexplanation", "E8F5E9")

    arrow(310, 228, 380, 228)
    arrow(680, 228, 760, 228)
    arrow(1090, 205, 1170, 142)
    arrow(1090, 228, 1170, 302)
    arrow(1090, 250, 1170, 462)
    arrow(1090, 275, 1170, 622)
    arrow(1292, 195, 1292, 250, "schema")
    arrow(1292, 355, 1292, 410, "candidate SQL")
    arrow(1292, 515, 1292, 570, "validated SQL")
    arrow(1170, 622, 1100, 765, "rows or error")
    arrow(825, 768, 710, 768, "success or limit")
    arrow(825, 740, 680, 300, "failed SQL + error")
    arrow(430, 768, 310, 768)
    draw.text((width // 2, 920), "A bounded repair loop keeps the agent useful without allowing infinite retries.", fill=pil_mid_gray, anchor="ma", font=small_font)
    img.save(path)


def set_run_font(run, name="Times New Roman", size=12, bold=False, italic=False, color=BLACK):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color="D9D9D9", size="8"):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        el = borders.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), size)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)


def keep_table_row_together(row):
    """Prevent Word from splitting a table row across pages."""
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def repeat_table_header(row):
    """Repeat the header row when a table continues onto another page."""
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))


def set_cell_text(cell, text, *, bold=False, color=BLACK, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(str(text))
    set_run_font(r, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_margins(cell)


def add_table(doc, headers, rows, widths=None, header_fill=CHARCOAL, font_size=10.5):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    repeat_table_header(table.rows[0])
    keep_table_row_together(table.rows[0])
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        set_cell_shading(cell, header_fill)
        set_cell_text(cell, header, bold=True, color=WHITE, size=font_size, align=WD_ALIGN_PARAGRAPH.CENTER)
        if widths:
            cell.width = Inches(widths[i])
    for ridx, row in enumerate(rows):
        cells = table.add_row().cells
        keep_table_row_together(table.rows[-1])
        for i, value in enumerate(row):
            if ridx % 2 == 1:
                set_cell_shading(cells[i], LIGHT_GRAY)
            align = WD_ALIGN_PARAGRAPH.CENTER if i == 0 and len(headers) > 2 else WD_ALIGN_PARAGRAPH.LEFT
            set_cell_text(cells[i], value, size=font_size, align=align)
            if widths:
                cells[i].width = Inches(widths[i])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_page_border(section):
    sect_pr = section._sectPr
    pg_borders = sect_pr.find(qn("w:pgBorders"))
    if pg_borders is None:
        pg_borders = OxmlElement("w:pgBorders")
        sect_pr.append(pg_borders)
    pg_borders.set(qn("w:offsetFrom"), "page")
    for edge in ("top", "left", "bottom", "right"):
        el = pg_borders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            pg_borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "8")
        el.set(qn("w:space"), "18")
        el.set(qn("w:color"), BLACK)


def add_field(paragraph, instruction):
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)
    set_run_font(run, size=9, color=MID_GRAY)


def add_header_footer(section):
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("SELF-HEALING AUTONOMOUS TEXT-TO-SQL AGENT")
    set_run_font(r, size=8.5, bold=True, color=MID_GRAY)
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("School of Computer Engineering, KIIT, BBSR   |   Page ")
    set_run_font(r, size=9, color=MID_GRAY)
    add_field(p, "PAGE")


def add_para(doc, text="", *, align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_line=True, space_after=6, line_spacing=1.12, size=12, bold=False, italic=False, color=BLACK):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing
    if first_line and align == WD_ALIGN_PARAGRAPH.JUSTIFY:
        p.paragraph_format.first_line_indent = Cm(0.7)
    r = p.add_run(text)
    set_run_font(r, size=size, bold=bold, italic=italic, color=color)
    return p


def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Cm(0.65 + level * 0.4)
    p.paragraph_format.first_line_indent = Cm(-0.25)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.08
    r = p.add_run(text)
    set_run_font(r, size=11.5)
    return p


def add_number(doc, text):
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.left_indent = Cm(0.7)
    p.paragraph_format.first_line_indent = Cm(-0.3)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.08
    r = p.add_run(text)
    set_run_font(r, size=11.5)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.style = f"Heading {level}"
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(10 if level == 1 else 7)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text)
    set_run_font(r, size=15 if level == 1 else 12.5, bold=True, color=BLACK)
    return p


def add_chapter_title(doc, number, title):
    if not number:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(22)
        p.paragraph_format.space_after = Pt(20)
        r = p.add_run(title.upper())
        set_run_font(r, size=16, bold=True)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(22)
    p.paragraph_format.space_after = Pt(18)
    r = p.add_run(f"CHAPTER {number}")
    set_run_font(r, size=16, bold=True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(20)
    r2 = p2.add_run(title.upper())
    set_run_font(r2, size=15, bold=True)


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(9)
    r = p.add_run(text)
    set_run_font(r, size=10, italic=True, color=MID_GRAY)


def add_code_block(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.right_indent = Cm(0.6)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.0
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "F7F7F7")
    pPr.append(shd)
    r = p.add_run(text)
    set_run_font(r, name="Consolas", size=9.3, color=CHARCOAL)
    return p


def add_front_matter(doc):
    # Cover page following the supplied format's centered academic layout.
    for _ in range(1):
        doc.add_paragraph()
    for text, size, bold in [
        ("A PROJECT REPORT", 18, True),
        ("on", 13, False),
        ("SELF-HEALING AUTONOMOUS TEXT-TO-SQL AGENT", 19, True),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(17 if text != "on" else 12)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold)
    for _ in range(1):
        doc.add_paragraph()
    for text, size, bold in [
        ("Submitted to", 13, False),
        ("KIIT Deemed to be University", 18, True),
        ("In Partial Fulfilment of the Requirement for the Award of", 12, True),
        ("BACHELOR'S DEGREE IN", 15, True),
        ("INFORMATION TECHNOLOGY", 15, True),
        ("BY", 13, True),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(9)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold)
    team = [
        ("Aayanur Rahaman SK", "235184"),
        ("Aarya", "2305183"),
        ("Vidya Rastogi", "23053176"),
        ("Simran Singh", "23051467"),
        ("Megha Muskan", "2305137"),
        ("Priyam Thakur", "2305872"),
    ]
    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table, color=BLACK, size="0")
    for name, roll in team:
        cells = table.add_row().cells
        for idx, value in enumerate((name, roll)):
            set_cell_text(cells[idx], value, bold=True, size=12.5, align=WD_ALIGN_PARAGRAPH.LEFT if idx == 0 else WD_ALIGN_PARAGRAPH.RIGHT)
            cells[idx].width = Inches(2.7)
    for _ in range(1):
        doc.add_paragraph()
    for text, size, bold in [
        ("UNDER THE GUIDANCE OF", 12, True),
        ("PROJECT GUIDE", 13, True),
        ("SCHOOL OF COMPUTER ENGINEERING", 12, True),
        ("KALINGA INSTITUTE OF INDUSTRIAL TECHNOLOGY", 15, True),
        ("BHUBANESWAR, ODISHA 751024", 11, True),
        ("2026", 12, True),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(7)
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold)
    doc.add_page_break()

    add_chapter_title(doc, "", "CERTIFICATE")
    add_para(doc, "This is to certify that the project report entitled \"Self-Healing Autonomous Text-to-SQL Agent\" is a record of the project work carried out by the student team listed in this report as part of the academic requirements of the Bachelor of Information Technology programme. The report presents the design and implementation of a PostgreSQL Text-to-SQL system with a LangGraph-based self-healing workflow.")
    add_para(doc, "The report has been prepared in the prescribed academic format and describes the project architecture, implementation, testing, safety controls, and individual contributions.")
    for _ in range(2):
        doc.add_paragraph()
    add_table(doc, ["Project Guide", "Project Coordinator", "Head of School"], [["Signature", "Signature", "Signature"], ["Date", "Date", "Date"]], widths=[2.0, 2.0, 2.0], header_fill="FFFFFF", font_size=10)
    doc.add_page_break()

    add_chapter_title(doc, "", "DECLARATION")
    add_para(doc, "We declare that the project report entitled \"Self-Healing Autonomous Text-to-SQL Agent\" is our original work prepared for academic submission. The report explains the implementation present in the project repository, including the LangGraph state machine, PostgreSQL integration, structured Pydantic contracts, read-only SQL validation, and bounded repair loop.")
    add_para(doc, "We have acknowledged the technical references and project materials used in preparing this report. The report is submitted for evaluation in partial fulfilment of the requirements for the Bachelor of Information Technology degree.")
    for _ in range(2):
        doc.add_paragraph()
    add_table(doc, ["Name", "Roll Number", "Signature"], [[n, r, ""] for n, r in [
        ("Aayanur Rahaman SK", "235184"), ("Aarya", "2305183"), ("Vidya Rastogi", "23053176"),
        ("Simran Singh", "23051467"), ("Megha Muskan", "2305137"), ("Priyam Thakur", "2305872")
    ]], widths=[2.2, 1.3, 2.1], font_size=10)
    doc.add_page_break()

    add_chapter_title(doc, "", "ACKNOWLEDGEMENT")
    add_para(doc, "We express our sincere gratitude to the School of Computer Engineering, KIIT, for providing the academic environment and resources needed to complete this project. We thank the faculty members and project coordinators for their guidance, reviews, and encouragement throughout the development process.")
    add_para(doc, "We also acknowledge the open-source technologies that made the implementation possible, including LangGraph for workflow orchestration, Pydantic for typed contracts, PostgreSQL for database execution, psycopg for connectivity, Groq for structured language-model generation, and Streamlit for the user interface.")
    add_para(doc, "Finally, we thank all team members for their collaboration across backend integration, quality assurance, database engineering, LangGraph self-healing, frontend development, and LLM contract design.")
    doc.add_page_break()

    add_chapter_title(doc, "", "ABSTRACT")
    add_para(doc, "Natural-language access to relational data is useful only when the generated SQL is both meaningful and safe to execute. This project presents a self-healing autonomous Text-to-SQL agent for PostgreSQL. The user asks a question in plain English through a Streamlit interface or command-line interface. The agent inspects the live database schema, gives the table and relationship context to a language model, validates the generated SQL, executes it in a read-only PostgreSQL session, and returns a structured response.")
    add_para(doc, "The central contribution is a LangGraph state machine that turns query generation into a controlled workflow. The graph contains schema inspection, SQL generation, SQL validation, SQL execution, and response-finalization nodes. When PostgreSQL rejects a query or a safety check fails, the failed SQL, database error, and current schema are sent back to the model as repair context. The graph can perform at most two repairs, so it can recover from common schema or syntax mistakes without entering an unbounded loop.")
    add_para(doc, "Safety is implemented in layers. A lexical and optional sqlglot-based guard permits only one read-only SELECT or WITH query, while the database connection uses PostgreSQL's default_transaction_read_only setting as defense in depth. Pydantic models define the accepted model output and the stable AgentResponse returned to the user. The result is a transparent system that exposes SQL, explanations, rows, attempts, errors, and repair history rather than hiding the recovery process.")
    add_para(doc, "Keywords: Text-to-SQL, LangGraph, self-healing agents, PostgreSQL, Pydantic, read-only SQL, LLM orchestration")
    doc.add_page_break()

    add_chapter_title(doc, "", "TABLE OF CONTENTS")
    toc = [
        "Certificate",
        "Declaration",
        "Acknowledgement",
        "Abstract",
        "Chapter 1  Introduction",
        "Chapter 2  Technology and Related Concepts",
        "Chapter 3  System Requirements and Design",
        "Chapter 4  LangGraph Self-Healing Workflow",
        "Chapter 5  Implementation Details",
        "Chapter 6  Testing and Results",
        "Chapter 7  Security and DevOps Considerations",
        "Chapter 8  Team Contributions",
        "Chapter 9  Conclusion and Future Scope",
        "References",
        "Appendix A  Repository Module Map",
        "Appendix B  Sample Structured Response",
        "Turnitin Plagiarism Report",
    ]
    for idx, item in enumerate(toc, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.6 if not item.startswith("Chapter") else 0.0)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(f"{idx:02d}   {item}")
        set_run_font(r, size=11.5, bold=item.startswith("Chapter"))
    doc.add_page_break()


def add_chapter_1(doc):
    add_chapter_title(doc, "1", "INTRODUCTION")
    add_heading(doc, "1.1 Background", 2)
    add_para(doc, "Relational databases contain highly structured information, but users often express their questions in natural language rather than SQL. A Text-to-SQL system translates a question such as \"How many customers are there?\" into an executable database query. In a production setting, translation alone is not enough: the system must understand the current schema, avoid unsafe statements, recover from database errors, and communicate what happened.")
    add_para(doc, "The project addresses this problem with a controlled agent architecture. The runtime is centered on a LangGraph StateGraph. Each graph node has one responsibility and the state records the question, schema, generated query, error, attempts, rows, and repair history. This separation makes the recovery process inspectable and testable.")
    add_heading(doc, "1.2 Problem Statement", 2)
    add_para(doc, "Language models can produce SQL that is syntactically plausible but incompatible with a particular database. A table or column may be missing, a join may be wrong, or the statement may violate the application's read-only policy. If the application simply returns the first failure, the user must understand SQL and repair the query manually. If it retries without controls, it may waste resources or repeat unsafe behavior.")
    add_para(doc, "The problem is therefore to design a Text-to-SQL agent that generates schema-aware PostgreSQL queries, validates them before execution, repairs actionable failures using database feedback, and terminates after a small bounded number of retries.")
    add_heading(doc, "1.3 Objectives", 2)
    for item in [
        "Accept natural-language questions through a Streamlit chat interface and an optional CLI.",
        "Inspect the live PostgreSQL schema and foreign-key relationships at request time.",
        "Generate a structured SQLGeneration response containing SQL, explanation, and confidence.",
        "Permit only a single read-only SELECT or WITH query before database execution.",
        "Use PostgreSQL errors as repair context and allow at most two repair retries.",
        "Return a stable Pydantic AgentResponse with rows, columns, attempts, errors, and repair history.",
    ]:
        add_bullet(doc, item)
    add_heading(doc, "1.4 Scope", 2)
    add_para(doc, "The implementation is designed for PostgreSQL and read-only analytical questions. The bundled Sakila database is used as a relational dataset for setup and validation. Database import is a separate setup operation; normal user questions use a PostgreSQL connection configured with read-only transaction behavior. The project does not attempt to write business data, manage arbitrary database engines, or provide unrestricted autonomous database administration.")
    add_heading(doc, "1.5 Organization of the Report", 2)
    add_para(doc, "The following chapters first describe the technologies and system design, then explain the LangGraph self-healing workflow in detail. The implementation, tests, safety controls, team contributions, limitations, and future improvements are presented after the design discussion.")


def add_chapter_2(doc):
    doc.add_page_break()
    add_chapter_title(doc, "2", "TECHNOLOGY AND RELATED CONCEPTS")
    add_heading(doc, "2.1 Text-to-SQL", 2)
    add_para(doc, "Text-to-SQL systems map a user's natural-language intent to a database query. The mapping is difficult because the model must identify entities, fields, metrics, filters, joins, grouping, and ordering. Schema grounding reduces hallucination by giving the model the table columns and relationships that are valid for the current database.")
    add_heading(doc, "2.2 Large Language Model Integration", 2)
    add_para(doc, "The project uses a Groq-compatible chat completion adapter. The system prompt describes the allowed SQL shape and safety rules. The user prompt includes the current schema, relationships, natural-language question, and, when applicable, the previous failed query and PostgreSQL error. The response is requested as JSON so it can be validated before it reaches the database.")
    add_heading(doc, "2.3 LangGraph", 2)
    add_para(doc, "LangGraph provides a graph abstraction for stateful agent workflows. In this project, StateGraph connects named nodes with conditional routing. The graph is compiled once when TextToSQLAgent is initialized and invoked with a fresh AgentState for every question. This gives the system explicit control over success, failure, repair, and finalization paths.")
    add_heading(doc, "2.4 PostgreSQL", 2)
    add_para(doc, "PostgreSQL is the target relational database. Schema discovery uses information_schema.columns for tables and columns and pg_catalog metadata for foreign-key relationships. The database driver is psycopg. PostgreSQL also supplies a transaction-level read-only setting that acts as a second barrier after application-side SQL validation.")
    add_heading(doc, "2.5 Pydantic", 2)
    add_para(doc, "Pydantic defines the boundary between model output and application logic. SQLGeneration accepts the SQL string, explanation, and confidence fields. AgentResponse standardizes the response returned to the UI or an API caller. RepairAttempt preserves the error and failed SQL needed to make the recovery process visible.")
    add_heading(doc, "2.6 Streamlit and Supporting Libraries", 2)
    add_para(doc, "Streamlit supplies the interactive chat interface, database selector, SQL viewer, row table, and expandable repair history. pandas formats returned rows for display. sqlglot is used when installed to parse the generated SQL more deeply after lexical checks. python-dotenv loads environment-backed configuration without placing credentials in source code.")
    add_table(doc, ["Technology", "Use in the project"], [
        ("LangGraph", "Stateful orchestration of inspection, generation, validation, execution, repair, and finish nodes."),
        ("Groq LLM adapter", "Structured SQL generation and error-aware repair prompts."),
        ("PostgreSQL and psycopg", "Live schema access, query execution, row retrieval, and transaction rollback."),
        ("Pydantic", "Typed SQLGeneration, RepairAttempt, and AgentResponse contracts."),
        ("Streamlit", "User-facing chat application and repair-history display."),
        ("sqlglot", "Optional parser-level validation for PostgreSQL SQL."),
    ], widths=[1.8, 4.2], font_size=10.5)


def add_chapter_3(doc):
    doc.add_page_break()
    add_chapter_title(doc, "3", "SYSTEM REQUIREMENTS AND DESIGN")
    add_heading(doc, "3.1 Functional Requirements", 2)
    add_table(doc, ["ID", "Requirement", "Design response"], [
        ("FR1", "Accept a natural-language question.", "Streamlit chat input and CLI prompt call TextToSQLAgent.run()."),
        ("FR2", "Use current schema information.", "Schema and foreign keys are read from PostgreSQL before generation."),
        ("FR3", "Generate executable PostgreSQL SQL.", "Groq adapter returns a SQLGeneration JSON object."),
        ("FR4", "Prevent unsafe statements.", "sql_guard.py checks one read-only SELECT/WITH statement."),
        ("FR5", "Recover from actionable failures.", "Failed SQL and error are sent back for bounded repair."),
        ("FR6", "Return transparent results.", "AgentResponse includes SQL, rows, explanation, attempts, and history."),
    ], widths=[0.55, 2.3, 3.15], font_size=9.8)
    add_heading(doc, "3.2 Non-Functional Requirements", 2)
    for item in [
        "Safety: user questions must not write or alter database data.",
        "Reliability: a failed transaction is rolled back before another attempt.",
        "Boundedness: retries are capped at two by the workflow configuration.",
        "Traceability: SQL and repair history are visible in the response.",
        "Maintainability: each graph node, contract, and guard has a focused responsibility.",
        "Configurability: PostgreSQL and LLM settings are loaded from environment variables.",
    ]:
        add_bullet(doc, item)
    add_heading(doc, "3.3 High-Level Architecture", 2)
    add_para(doc, "The user-facing applications are thin clients. They select a database, create TextToSQLAgent, and display the response. The agent owns the graph and the database connection. The graph owns state transitions. The model is used only for structured generation and repair; it does not receive permission to execute commands directly.")
    doc.add_picture(str(ASSET_DIR / "architecture.png"), width=Inches(6.45))
    add_caption(doc, "Figure 3.1  High-level architecture of the self-healing agent")
    add_heading(doc, "3.4 Data and Configuration Flow", 2)
    add_code_block(doc, dedent("""\n        .env -> config.py -> db.py -> psycopg connection -> PostgreSQL\n                                      |-> information_schema / pg_catalog\n        question + live schema -> llm.py -> SQLGeneration\n        SQLGeneration -> sql_guard.py -> PostgreSQL\n        PostgreSQL result/error -> AgentResponse -> Streamlit or CLI\n    """).strip())


def add_chapter_4(doc):
    doc.add_page_break()
    add_chapter_title(doc, "4", "LANGGRAPH SELF-HEALING WORKFLOW")
    add_heading(doc, "4.1 Why the Workflow Is Self-Healing", 2)
    add_para(doc, "The self-healing property does not mean that the system silently changes its objective. It means that the workflow observes a concrete failure, preserves the failed SQL and database error, and asks the model to produce a corrected candidate under the same schema and safety rules. The repair is bounded and revalidated, so every new candidate must pass through the same controls as the first candidate.")
    add_heading(doc, "4.2 AgentState", 2)
    add_para(doc, "AgentState is a TypedDict that carries the working memory of one request through the graph. The main fields are:")
    add_table(doc, ["Field", "Purpose"], [
        ("question", "The user's natural-language request."),
        ("schema", "Tables, columns, and foreign-key relationships discovered from PostgreSQL."),
        ("query", "The current SQL candidate."),
        ("error", "The latest generation, validation, or PostgreSQL error."),
        ("attempts", "Number of SQL-generation calls made for the request."),
        ("retry_count", "Number of recorded failures used to enforce the retry budget."),
        ("columns / rows", "The normalized result returned by PostgreSQL."),
        ("repair_history", "RepairAttempt objects containing failed SQL and error text."),
        ("response", "The final AgentResponse produced by the finish node."),
    ], widths=[1.55, 4.45], font_size=10.2)
    add_heading(doc, "4.3 Graph Nodes", 2)
    add_table(doc, ["Node", "Responsibility", "Failure route"], [
        ("inspect_schema", "Reads tables, columns, and foreign-key relationships; stores a live schema snapshot.", "finish if schema inspection fails."),
        ("generate_sql", "Calls the LLM with the question, schema, and optional repair context.", "retry while the repair budget remains."),
        ("validate_sql", "Checks one read-only SELECT or WITH query before execution.", "retry on unsafe or malformed SQL."),
        ("execute_sql", "Runs the validated query, fetches rows, and normalizes them to dictionaries.", "rollback, record PostgreSQL error, and retry."),
        ("finish", "Builds the final Pydantic AgentResponse.", "returns success or structured error."),
    ], widths=[1.25, 3.4, 1.35], font_size=9.5)
    add_heading(doc, "4.4 Conditional Routing", 2)
    add_para(doc, "The graph starts at inspect_schema and reaches generate_sql only when schema data is available. A successful generation flows to validate_sql. A successful validation flows to execute_sql. A successful execution flows to finish. Generation, validation, and execution failures call _record_failure, increment retry_count, append a RepairAttempt, and route back to generate_sql if retry_count is within the configured maximum.")
    add_code_block(doc, dedent("""\n        START -> inspect_schema\n        inspect_schema -> generate_sql | finish\n        generate_sql -> validate_sql | retry(generate_sql) | finish\n        validate_sql -> execute_sql | retry(generate_sql) | finish\n        execute_sql -> finish | retry(generate_sql)\n        finish -> END\n    """).strip())
    add_heading(doc, "4.5 Repair Context", 2)
    add_para(doc, "When a repair is required, llm.py adds a REPAIR CONTEXT section containing the previous failed query and the PostgreSQL error. The model is explicitly instructed to fix the specific failure and not repeat it. The repaired output must still satisfy SQLGeneration validation and then pass sql_guard before execution.")
    add_heading(doc, "4.6 Bounded Self-Healing Sequence", 2)
    add_number(doc, "Inspect the live schema and relationships.")
    add_number(doc, "Generate a structured SQL candidate from the question and schema.")
    add_number(doc, "Validate the candidate as a single read-only PostgreSQL query.")
    add_number(doc, "Execute the validated query in the read-only session.")
    add_number(doc, "If PostgreSQL reports an error, record the failed SQL and error.")
    add_number(doc, "Regenerate once or twice with repair context, then stop with success or a structured error.")
    add_para(doc, "The key design decision is that repair is not a separate unsafe shortcut. It is another pass through the same generation and validation gates.")


def add_chapter_5(doc):
    doc.add_page_break()
    add_chapter_title(doc, "5", "IMPLEMENTATION DETAILS")
    add_heading(doc, "5.1 Schema Extraction", 2)
    add_para(doc, "schema_extractor.py queries information_schema.columns and groups the result by table. Each column is represented with its name and data type. A second query reads pg_catalog constraints and maps child columns to referenced parent columns. The result is passed as data to the LLM rather than being hard-coded for one database.")
    add_heading(doc, "5.2 Structured LLM Generation", 2)
    add_para(doc, "llm.py constructs a schema text block, appends the user question, and optionally appends repair context. The system prompt requires one PostgreSQL SELECT statement, optionally beginning with WITH, and disallows writes, DDL, transaction control, locks, and invented schema objects. The adapter requests JSON mode and parses strict or fenced JSON before validating it with SQLGeneration.")
    add_code_block(doc, dedent("""\n        {\n          \"sql\": \"SELECT COUNT(*) FROM customer\",\n          \"explanation\": \"Counts rows in customer.\",\n          \"confidence\": 0.92\n        }\n    """).strip())
    add_heading(doc, "5.3 SQL Safety Guard", 2)
    add_para(doc, "sql_guard.py first masks quoted literals and comments so blocked words inside user data are not mistaken for commands. It then rejects multiple statements, write and DDL keywords, transaction commands, locking clauses, and SELECT INTO. The first executable token must be SELECT or WITH, and the optional sqlglot parser provides a stronger PostgreSQL syntax check when available.")
    add_heading(doc, "5.4 Execution and Recovery", 2)
    add_para(doc, "The execute_sql node creates a cursor, executes the validated query, fetches all rows, and converts them into dictionaries using cursor.description. If the driver raises an exception, the connection is rolled back before the next repair attempt. This matters because psycopg marks the transaction as failed after a statement error; a repair cannot run reliably until the connection is returned to a clean state.")
    add_heading(doc, "5.5 Response Contract", 2)
    add_para(doc, "The finish node constructs AgentResponse with status, SQL, explanation, columns, rows, attempts, retries, error, and repair_history. This predictable shape lets the Streamlit interface show the query and results on success and show repair history when a request is corrected or ultimately fails.")
    add_heading(doc, "5.6 User Interfaces", 2)
    add_para(doc, "The Streamlit interface provides runtime database selection, a chat input, a success message with SQL and result rows, and an expandable repair-history section. The CLI provides the same agent through a terminal loop and allows database switching. Both interfaces call the same TextToSQLAgent implementation, so safety and repair behavior remain centralized.")
    add_heading(doc, "5.7 Additional Repository Modules", 2)
    add_para(doc, "The repository also contains supporting modules for intent parsing, query mapping, semantic response formatting, query storage, learner corrections, Sakila import, benchmarking, and focused unit tests. These modules support experimentation and integration work; the primary runtime path for the current self-healing application is agent_workflow.py together with schema_extractor.py, llm.py, sql_guard.py, contracts.py, db.py, and the UI entry points.")


def add_chapter_6(doc):
    doc.add_page_break()
    add_chapter_title(doc, "6", "TESTING AND RESULTS")
    add_heading(doc, "6.1 Testing Strategy", 2)
    add_para(doc, "Testing focuses on the boundaries where an autonomous query generator can cause harm or become unreliable: SQL safety, error-aware repair, schema relationship extraction, response formatting, and execution retry behavior. The repository uses Python unittest-style tests and mocks database cursors and LLM calls where a live service is not required.")
    add_table(doc, ["Area", "Covered behavior", "Evidence in repository"], [
        ("SQL guard", "Allows SELECT/WITH and rejects writes, multiple statements, and locking.", "test_sql_guard.py"),
        ("Repair prompt", "Includes failed SQL and PostgreSQL error in the next model prompt.", "test_agent_safety.py"),
        ("Bounded repair", "Retries a failed execution once in the fixture and returns corrected SQL.", "test_agent_safety.py"),
        ("Schema relationships", "Preserves single, multiple, and cross-table foreign keys.", "test_schema_extractor.py"),
        ("Semantic response", "Returns clarification questions and stable response keys.", "test_semantic_response.py"),
    ], widths=[1.25, 3.2, 1.8], font_size=9.8)
    add_heading(doc, "6.2 Safety Test Cases", 2)
    for item in [
        "SELECT 1 is accepted.",
        "A WITH query containing SELECT is accepted.",
        "A string literal containing the words DROP TABLE is not treated as a write command.",
        "DROP, UPDATE, INSERT, and SELECT ... FOR UPDATE are rejected.",
        "Two statements separated by a semicolon are rejected.",
        "A failed query is repaired using a callback only after the first execution fails and the repaired query is validated again.",
    ]:
        add_bullet(doc, item)
    add_heading(doc, "6.3 Example Repair Scenario", 2)
    add_para(doc, "Suppose the model generates SELECT missing_col FROM users and PostgreSQL responds that the column does not exist. The execution node rolls back the transaction and records the failed SQL and error. The next generation prompt contains both values. The model can then return SELECT id FROM users. The new query passes the same read-only guard, executes, and is returned with attempts and repair history.")
    add_code_block(doc, dedent("""\n        Attempt 1: SELECT missing_col FROM users\n        Error:    column missing_col does not exist\n        Repair:   SELECT id FROM users\n        Outcome:  success with repair_history length 1\n    """).strip())
    add_heading(doc, "6.4 Results and Observations", 2)
    add_para(doc, "The implementation demonstrates the intended control loop: generation is separated from execution, failures become structured state, and a repaired candidate cannot bypass validation. The UI exposes the final SQL and repair history, which makes the agent's behavior easier to review than a system that returns only an answer sentence.")
    add_heading(doc, "6.5 Current Limitations", 2)
    for item in [
        "The quality of a repair depends on the language model's ability to interpret the PostgreSQL error.",
        "Only schema information available from the active PostgreSQL schema is supplied to the model.",
        "The project supports read-only analytical questions rather than database mutation workflows.",
        "The retry budget is intentionally small; some complex queries may require human correction.",
        "Live end-to-end accuracy depends on the configured PostgreSQL instance, data, model, and credentials.",
    ]:
        add_bullet(doc, item)


def add_chapter_7(doc):
    doc.add_page_break()
    add_chapter_title(doc, "7", "SECURITY AND DEVOPS CONSIDERATIONS")
    add_heading(doc, "7.1 Defense in Depth", 2)
    add_para(doc, "The project places two independent controls around database writes. First, sql_guard.py rejects unsafe or malformed statements before execution. Second, config.py sets default_transaction_read_only=on in the normal application connection. If an application-side validation defect were ever introduced, the PostgreSQL session would still reject write operations in the user-query path.")
    add_heading(doc, "7.2 Credential and Configuration Handling", 2)
    add_para(doc, "Database settings and the Groq API key are loaded from environment variables through python-dotenv. The .env.example file documents the expected configuration shape without storing live credentials. A production deployment should keep .env outside source control, use a secret manager, rotate keys, and restrict the database account to the minimum read privileges needed by the application.")
    add_heading(doc, "7.3 Observability", 2)
    add_para(doc, "AgentResponse and repair_history provide a useful application-level audit trail for each request. A deployment can extend this with structured logs containing request identifiers, node transitions, latency, retry count, and sanitized error categories. Raw secrets and sensitive row values should not be written to logs.")
    add_heading(doc, "7.4 Deployment Workflow", 2)
    add_table(doc, ["Stage", "Recommended activity"], [
        ("Development", "Run unit tests with mocked cursors and LLM calls; use a local PostgreSQL database."),
        ("Integration", "Exercise schema extraction, real read-only queries, and repair behavior against a controlled dataset."),
        ("Release", "Pin dependency versions, validate environment variables, and verify database read-only configuration."),
        ("Operations", "Monitor error rate, retry rate, latency, and model failures without logging sensitive payloads."),
    ], widths=[1.5, 4.5], font_size=10.2)
    add_heading(doc, "7.5 Safe Extension Principles", 2)
    for item in [
        "Keep every new execution path behind the same validation gate.",
        "Do not allow model-generated SQL to choose credentials, transaction settings, or filesystem operations.",
        "Preserve a finite retry budget and surface exhausted repairs to the user.",
        "Add tests before enabling new SQL constructs or database capabilities.",
        "Keep import and data-loading utilities separate from the normal read-only query path.",
    ]:
        add_bullet(doc, item)


def add_chapter_8(doc):
    doc.add_page_break()
    add_chapter_title(doc, "8", "TEAM CONTRIBUTIONS")
    add_para(doc, "The project was developed as a six-member team. The roles below reflect the responsibilities supplied for the project and align them with the repository components and the self-healing LangGraph focus.")
    rows = [
        ("Aayanur Rahaman SK", "235184", "Backend and Integration Lead", "Integrated the agent runtime, database connection flow, UI entry points, and cross-module execution path."),
        ("Aarya", "2305183", "QA, Security and DevOps Engineer", "Designed safety checks, test coverage, configuration safeguards, and deployment-oriented review of the read-only path."),
        ("Vidya Rastogi", "23053176", "PostgreSQL and Database Engineer", "Worked on PostgreSQL connectivity, schema and foreign-key discovery, Sakila data setup, and database-side safety."),
        ("Simran Singh", "23051467", "LangGraph and Self-Healing Engineer", "Designed the StateGraph nodes, conditional routing, retry budget, repair context, rollback behavior, and repair history."),
        ("Megha Muskan", "2305137", "Frontend Developer", "Built the Streamlit chat experience, database selector, SQL and row display, and repair-history presentation."),
        ("Priyam Thakur", "2305872", "LLM and Pydantic Engineer", "Defined structured model prompts, JSON parsing, SQLGeneration, RepairAttempt, AgentResponse, and response validation."),
    ]
    add_table(doc, ["Name", "Roll Number", "Role", "Contribution"], rows, widths=[1.35, 0.9, 1.65, 2.1], font_size=8.8)
    add_heading(doc, "8.1 Shared Contribution to the Self-Healing Feature", 2)
    add_para(doc, "Although the LangGraph state machine is the central implementation owned by the LangGraph and self-healing engineer, the feature is cross-functional. Backend integration connects the graph to the application, database engineering supplies live schema and relationship metadata, LLM and Pydantic engineering defines the repair contract, frontend engineering exposes repair history to the user, and QA, security, and DevOps engineering verifies that retries remain bounded and read-only.")


def add_chapter_9(doc):
    doc.add_page_break()
    add_chapter_title(doc, "9", "CONCLUSION AND FUTURE SCOPE")
    add_heading(doc, "9.1 Conclusion", 2)
    add_para(doc, "This project implements a controlled PostgreSQL Text-to-SQL agent whose distinguishing capability is bounded self-healing. LangGraph provides the explicit workflow state and conditional routing needed to distinguish inspection, generation, validation, execution, repair, and finish. The model is grounded in live schema information, the generated SQL is validated before execution, and PostgreSQL errors are converted into repair context rather than being discarded.")
    add_para(doc, "The result is a more dependable interaction model for natural-language database questions: the system can recover from common query mistakes while remaining transparent about the SQL used, the number of attempts, and the error history. Safety remains central because both the application guard and PostgreSQL session configuration restrict the normal query path to read-only behavior.")
    add_heading(doc, "9.2 Future Scope", 2)
    for item in [
        "Add a human approval step for low-confidence SQL or queries that scan very large tables.",
        "Introduce query cost estimation and timeout policies before execution.",
        "Add richer schema descriptions, column semantics, and sample-value metadata with privacy controls.",
        "Persist anonymized repair patterns to improve recurring corrections without storing sensitive rows.",
        "Add evaluation dashboards for exact-match accuracy, execution success, repair success, latency, and safety rejection rate.",
        "Support additional PostgreSQL analytical constructs only after extending the validation and test suite.",
    ]:
        add_bullet(doc, item)


def add_back_matter(doc):
    doc.add_page_break()
    add_chapter_title(doc, "", "REFERENCES")
    refs = [
        "LangGraph documentation and StateGraph workflow concepts.",
        "PostgreSQL documentation for information_schema, pg_catalog, transactions, and read-only sessions.",
        "Pydantic documentation for BaseModel, Field, and model validation.",
        "psycopg documentation for PostgreSQL connections, cursors, rollback, and result handling.",
        "Streamlit documentation for chat inputs, session state, database selection, and dataframes.",
        "sqlglot documentation for SQL parsing and PostgreSQL dialect support.",
        "Project source files: README.md, ARCHITECTURE.md, agent_workflow.py, llm.py, sql_guard.py, contracts.py, schema_extractor.py, db.py, and test_*.py.",
    ]
    for i, ref in enumerate(refs, 1):
        add_para(doc, f"[{i}] {ref}", align=WD_ALIGN_PARAGRAPH.LEFT, first_line=False, space_after=7, size=11.5)

    doc.add_page_break()
    add_chapter_title(doc, "", "APPENDIX A  REPOSITORY MODULE MAP")
    add_table(doc, ["Module", "Role in the project"], [
        ("agent_workflow.py", "LangGraph nodes, routing, retry budget, execution, and final response."),
        ("schema_extractor.py", "Live tables, columns, and foreign-key discovery."),
        ("llm.py", "Structured Groq generation, JSON parsing, and repair prompts."),
        ("sql_guard.py", "Single-statement, read-only SQL validation."),
        ("contracts.py", "Pydantic contracts for generation, repair, and response."),
        ("db.py / config.py", "PostgreSQL connection and environment-backed settings."),
        ("app.py / main.py", "Streamlit and CLI interfaces."),
        ("executor.py", "Reusable bounded execution helper for integrations and tests."),
        ("import_sakila_postgres.py", "Separate Sakila setup and import utility."),
        ("query_store.py / learner.py", "Supporting cache, repair memory, and user-correction utilities."),
        ("intent_parser.py / query_mapper.py / semantic_response.py", "Supporting intent and response utilities present in the repository."),
        ("test_*.py", "Unit tests for safety, schema handling, parsing, mapping, and response behavior."),
    ], widths=[2.1, 3.9], font_size=9.8)

    doc.add_page_break()
    add_chapter_title(doc, "", "APPENDIX B  SAMPLE STRUCTURED RESPONSE")
    add_para(doc, "The following example is the response shape documented by the project. The row value is illustrative of the contract and is not presented as a live database measurement.")
    add_code_block(doc, dedent("""\n        {\n          \"question\": \"How many customers are there?\",\n          \"status\": \"success\",\n          \"sql\": \"SELECT COUNT(*) FROM customer\",\n          \"explanation\": \"Counts rows in customer.\",\n          \"columns\": [\"count\"],\n          \"rows\": [{\"count\": 599}],\n          \"attempts\": 1,\n          \"retries\": 0,\n          \"error\": null,\n          \"repair_history\": []\n        }\n    """).strip())
    add_heading(doc, "Repair response fields", 2)
    add_table(doc, ["Field", "Meaning"], [
        ("attempts", "Total generation calls for the request."),
        ("retries", "Recorded failures used for the bounded repair budget."),
        ("error", "Final error when the request cannot be completed."),
        ("repair_history", "Each failed SQL candidate and corresponding error."),
    ], widths=[1.55, 4.45], font_size=10.2)

    doc.add_page_break()
    add_chapter_title(doc, "", "TURNITIN PLAGIARISM REPORT")
    add_para(doc, "Attach the final Turnitin similarity report here before submission. The supplied report format identifies this as a mandatory project-report component and specifies that the similarity should remain below 25%.", align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False, space_after=15, size=12)
    for _ in range(12):
        doc.add_paragraph()
    add_para(doc, "Similarity percentage: ____________________", align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False, space_after=12, size=12)
    add_para(doc, "Report date: ______________________________", align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False, space_after=12, size=12)


def configure_document(doc):
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)
    add_page_border(section)
    add_header_footer(section)
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
    normal.font.size = Pt(12)
    for name, size in (("Heading 1", 15), ("Heading 2", 12.5), ("Title", 20)):
        style = styles[name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(BLACK)


def main():
    make_architecture_image(ASSET_DIR / "architecture.png")
    doc = Document()
    configure_document(doc)
    add_front_matter(doc)
    add_chapter_1(doc)
    add_chapter_2(doc)
    add_chapter_3(doc)
    add_chapter_4(doc)
    add_chapter_5(doc)
    add_chapter_6(doc)
    add_chapter_7(doc)
    add_chapter_8(doc)
    add_chapter_9(doc)
    add_back_matter(doc)
    doc.core_properties.title = "Self-Healing Autonomous Text-to-SQL Agent Project Report"
    doc.core_properties.subject = "LangGraph self-healing PostgreSQL Text-to-SQL project report"
    doc.core_properties.author = "Project Team"
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
