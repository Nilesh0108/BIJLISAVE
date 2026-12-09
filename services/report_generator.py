import io
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape


def _col_letter(idx: int) -> str:
    """Convert 1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    res = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res = chr(65 + rem) + res
    return res


def generate_excel_report(title: str, sheets: dict[str, tuple[list[str], list[list]]]) -> bytes:
    """
    Generate a valid .xlsx workbook in memory.
    Uses openpyxl if available, otherwise writes a clean OOXML .xlsx zip archive.
    `sheets` maps sheet_name -> (headers, rows).
    """
    try:
        import openpyxl
        from openpyxl.styles import Font

        wb = openpyxl.Workbook()
        first = True
        for sheet_name, (headers, rows) in sheets.items():
            ws = wb.active if first else wb.create_sheet()
            first = False
            ws.title = sheet_name[:31]
            ws.append([title])
            ws["A1"].font = Font(bold=True, size=13)
            ws.append([f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"])
            ws.append([])
            ws.append(headers)
            for cell in ws[4]:
                cell.font = Font(bold=True)
            for r in rows:
                ws.append([("" if v is None else v) for v in r])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    except ImportError:
        return _generate_xlsx_fallback(title, sheets)


def _generate_xlsx_fallback(title: str, sheets: dict[str, tuple[list[str], list[list]]]) -> bytes:
    """Pure-Python OOXML .xlsx generator fallback."""
    buf = io.BytesIO()
    sheet_items = list(sheets.items())

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        content_types = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        ]
        wb_sheets = []
        wb_rels = []

        for idx, (s_name, (headers, rows)) in enumerate(sheet_items, start=1):
            safe_name = escape(s_name[:31])
            content_types.append(
                f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            wb_sheets.append(f'<sheet name="{safe_name}" sheetId="{idx}" r:id="rId{idx}"/>')
            wb_rels.append(
                f'<Relationship Id="rId{idx}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{idx}.xml"/>'
            )

            all_rows = [
                [title],
                [f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"],
                [],
                headers,
                *rows,
            ]
            row_xml = []
            for r_idx, r_vals in enumerate(all_rows, start=1):
                cells_xml = []
                for c_idx, val in enumerate(r_vals, start=1):
                    ref = f"{_col_letter(c_idx)}{r_idx}"
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        cells_xml.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        txt = escape("" if val is None else str(val))
                        cells_xml.append(f'<c r="{ref}" t="inlineStr"><is><t>{txt}</t></is></c>')
                row_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(row_xml)}</sheetData>'
                '</worksheet>'
            )
            z.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)

        content_types.append("</Types>")
        z.writestr("[Content_Types].xml", "".join(content_types))

        z.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        )
        z.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(wb_sheets)}</sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(wb_rels)}</Relationships>',
        )

    return buf.getvalue()


def generate_pdf_report(title: str, subtitle: str, sections: list[tuple[str, list[str], list[list]]]) -> bytes:
    """
    Generate a clean PDF report in memory.
    Uses ReportLab if installed, otherwise uses a built-in pure-Python PDF 1.4 writer.
    """
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(title, styles["Title"]),
            Paragraph(subtitle, styles["Normal"]),
            Spacer(1, 12),
        ]
        for sec_title, headers, rows in sections:
            story.append(Paragraph(sec_title, styles["Heading2"]))
            table_data = [headers] + [[str("" if v is None else v) for v in r] for r in rows[:40]]
            tbl = Table(table_data, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ]))
            story.append(tbl)
            story.append(Spacer(1, 14))
        doc.build(story)
        return buf.getvalue()
    except ImportError:
        return _generate_pdf_fallback(title, subtitle, sections)


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _generate_pdf_fallback(title: str, subtitle: str, sections: list[tuple[str, list[str], list[list]]]) -> bytes:
    """Pure-Python valid PDF 1.4 generator using standard Helvetica font."""
    lines = [title, subtitle, f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", ""]
    for sec_title, headers, rows in sections:
        lines.append(f"=== {sec_title} ===")
        lines.append(" | ".join(str(h) for h in headers))
        lines.append("-" * 85)
        for r in rows[:35]:
            lines.append(" | ".join(str("" if v is None else v)[:22] for v in r))
        lines.append("")

    # Split lines across pages (48 lines per page)
    page_size = 48
    pages_lines = [lines[i : i + page_size] for i in range(0, max(1, len(lines)), page_size)]

    objects = []
    # 1: Catalog, 2: Pages, 3: Font
    objects.append("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_ids = []
    next_id = 4
    content_objs = []

    for p_lines in pages_lines:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_cmds = ["BT", "/F1 9 Tf", "40 800 Td", "14 TL"]
        for line in p_lines:
            safe = _pdf_escape(line[:110])
            stream_cmds.append(f"({safe}) Tj T*")
        stream_cmds.append("ET")
        stream_data = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        content_objs.append((
            page_id,
            content_id,
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n",
            f"{content_id} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n",
        ))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>\nendobj\n")
    objects.append("3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]

    for obj_str in objects:
        offsets.append(len(out))
        out.extend(obj_str.encode("latin-1"))

    for _, _, page_str, content_bytes in content_objs:
        offsets.append(len(out))
        out.extend(page_str.encode("latin-1"))
        offsets.append(len(out))
        out.extend(content_bytes)

    xref_pos = len(out)
    total_objs = len(offsets)
    out.extend(f"xref\n0 {total_objs}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)
