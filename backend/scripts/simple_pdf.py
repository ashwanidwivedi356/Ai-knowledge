"""A minimal, dependency-free PDF writer for text documents.

Used to generate the sample knowledge-base PDFs and the PDFs in the automated tests.
Each page is a list of lines; long lines are wrapped. Headings start with '# '.
"""

import textwrap

_PAGE_W, _PAGE_H, _MARGIN = 612, 792, 56


def _escape(line: str) -> bytes:
    raw = line.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _page_stream(lines: list[str]) -> bytes:
    out = [b"BT", f"{_MARGIN} {_PAGE_H - _MARGIN} Td".encode()]
    for line in lines:
        if line.startswith("# "):
            size, leading, text, width = 15, 22, line[2:], 60
        else:
            size, leading, text, width = 11, 15, line, 92
        wrapped = textwrap.wrap(text, width=width) or [""]
        for part in wrapped:
            out.append(f"/F{2 if size > 11 else 1} {size} Tf 0 -{leading} Td".encode())
            out.append(b"(" + _escape(part) + b") Tj")
    out.append(b"ET")
    return b"\n".join(out)


def build_pdf(pages: list[list[str]], title: str = "") -> bytes:
    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    catalog = add(b"")  # placeholder, filled below
    pages_obj = add(b"")
    font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    page_ids = []
    for lines in pages:
        stream = _page_stream(lines)
        content = add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        page_ids.append(add(
            f"<< /Type /Page /Parent {pages_obj} 0 R /MediaBox [0 0 {_PAGE_W} {_PAGE_H}] "
            f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> "
            f"/Contents {content} 0 R >>".encode()))
    kids = " ".join(f"{p} 0 R" for p in page_ids)
    objects[pages_obj - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_obj} 0 R >>".encode()
    info = add(b"<< /Title (" + _escape(title) + b") /Producer (simple_pdf) >>")

    body = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        body += f"{off:010d} 00000 n \n".encode()
    body += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\n"
             f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(body)
