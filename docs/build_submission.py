"""Build review-ready DOCX/PDF exports and a source/evidence submission copy.

Uses only Python's standard library and the already-installed Microsoft Edge
headless PDF printer. It does not install software or change the source runs.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
PDF_BROWSER_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
MAX_WIDTH_EMU = 5_900_000


def inline_html(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"\[([^]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def markdown_blocks(text: str):
    lines = text.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = re.match(r"^\s*(```+|~~~+)(.*)$", line)
        if fence:
            marker = fence.group(1)[0]
            lang = fence.group(2).strip()
            i += 1
            body = []
            while i < len(lines) and not re.match(rf"^\s*{re.escape(marker)}{{3,}}", lines[i]):
                body.append(lines[i])
                i += 1
            i += i < len(lines)
            yield ("code", lang, "\n".join(body))
            continue
        heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if heading:
            yield ("heading", len(heading.group(1)), heading.group(2))
            i += 1
            continue
        image = re.match(r"^!\[([^]]*)\]\(([^)]+)\)\s*$", line.strip())
        if image:
            yield ("image", image.group(1), image.group(2))
            i += 1
            continue
        if line.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            rows = [split_table_row(line)]
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            yield ("table", rows)
            continue
        if line.startswith(">"):
            body = []
            while i < len(lines) and lines[i].startswith(">"):
                body.append(lines[i].lstrip("> "))
                i += 1
            yield ("quote", " ".join(body))
            continue
        if re.match(r"^\s*[-*+]\s+", line) or re.match(r"^\s*\d+[.)]\s+", line):
            ordered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            items = []
            while i < len(lines):
                match = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.*)$", lines[i])
                if not match:
                    break
                items.append(match.group(1))
                i += 1
            yield ("list", ordered, items)
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^(#{1,6}\s|>|\s*[-*+]\s+|\s*\d+[.)]\s+|\s*\|)|^\s*(```+|~~~+)|^!\[", lines[i]
        ):
            para.append(lines[i].strip())
            i += 1
        yield ("paragraph", " ".join(para))


def resolve_image(md_path: Path, url: str) -> Path:
    if re.match(r"^[a-zA-Z]+://", url):
        raise ValueError(f"External image is not allowed in submission export: {url}")
    image = (md_path.parent / url.split("#", 1)[0]).resolve()
    if not image.is_file() or ROOT not in image.parents:
        raise FileNotFoundError(f"Missing or out-of-project image: {image}")
    return image


def make_html(md_path: Path, title: str) -> str:
    source = md_path.read_text(encoding="utf-8")
    blocks = list(markdown_blocks(source))
    toc = []
    for kind, *rest in blocks:
        if kind == "heading" and rest[0] in (1, 2):
            level, heading = rest
            if not (level == 1 and heading.startswith(("D1 ", "D4 "))):
                toc.append((level, heading))
    content = []
    used_heading_ids: dict[str, int] = {}
    for block in blocks:
        kind = block[0]
        if kind == "heading":
            _, level, text = block
            text = re.sub(r"\s+#+\s*$", "", text)
            anchor = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
            used_heading_ids[anchor] = used_heading_ids.get(anchor, 0) + 1
            if used_heading_ids[anchor] > 1:
                anchor += f"-{used_heading_ids[anchor]}"
            tag = "h1" if level == 1 else "h2" if level == 2 else "h3"
            if level == 1 and not content:
                content.append(f'<h1 class="document-title" id="{anchor}">{inline_html(text)}</h1>')
            else:
                content.append(f'<{tag} id="{anchor}">{inline_html(text)}</{tag}>')
        elif kind == "paragraph":
            text = block[1]
            content.append(f"<p>{inline_html(text)}</p>")
        elif kind == "quote":
            content.append(f'<blockquote><p>{inline_html(block[1])}</p></blockquote>')
        elif kind == "code":
            content.append(f'<pre><code>{html.escape(block[2])}</code></pre>')
        elif kind == "list":
            tag = "ol" if block[1] else "ul"
            content.append(f"<{tag}>" + "".join(f"<li>{inline_html(x)}</li>" for x in block[2]) + f"</{tag}>")
        elif kind == "table":
            rows = block[1]
            out = ["<table><thead><tr>"]
            out.extend(f"<th>{inline_html(c)}</th>" for c in rows[0])
            out.append("</tr></thead><tbody>")
            for row in rows[1:]:
                out.append("<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table>")
            content.append("".join(out))
        elif kind == "image":
            image_path = resolve_image(md_path, block[2])
            relative = os.path.relpath(image_path, md_path.parent).replace("\\", "/")
            content.append(f'<figure><img src="{html.escape(relative, quote=True)}" alt="{html.escape(block[1], quote=True)}"><figcaption>{inline_html(block[1])}</figcaption></figure>')

    toc_html = ""
    if title.startswith("D4"):
        toc_items = []
        for level, heading in toc:
            anchor = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-") or "section"
            toc_items.append(f'<li class="toc-level-{level}"><a href="#{anchor}">{inline_html(heading)}</a></li>')
        toc_html = '<nav class="toc"><h2>Contents</h2><ul>' + "".join(toc_items) + "</ul></nav>"

    css = r"""
@page { size: A4; margin: 18mm 17mm 18mm 17mm;
  @bottom-center { content: "Computer Networks — Assignment 3  |  Page " counter(page); color:#526174; font: 8pt Arial; }
}
* { box-sizing: border-box; }
body { font-family: Arial, Calibri, sans-serif; color:#1f2937; font-size:10pt; line-height:1.32; }
.document-title { font-size:20pt; color:#143454; margin:0 0 7pt; padding-bottom:7pt; border-bottom:2px solid #2878a5; }
h1 { font-size:15pt; color:#143454; margin:15pt 0 6pt; break-after:avoid; }
h2 { font-size:11.5pt; color:#205f7c; margin:12pt 0 4pt; break-after:avoid; }
h3 { font-size:10pt; color:#205f7c; margin:9pt 0 3pt; break-after:avoid; }
p { margin:3pt 0 6pt; orphans:2; widows:2; }
blockquote { margin:6pt 0; padding:5pt 9pt; border-left:3px solid #4b8da5; background:#f1f6f8; color:#384a5c; }
blockquote p { margin:0; }
table { border-collapse:collapse; width:100%; margin:6pt 0 10pt; font-size:7.7pt; break-inside:auto; }
thead { display:table-header-group; }
tr { break-inside:avoid; }
th { background:#173d5c; color:white; text-align:left; font-weight:bold; }
td, th { border:0.5pt solid #98aaba; padding:3pt 4pt; vertical-align:top; }
tbody tr:nth-child(even) { background:#f1f5f8; }
ul, ol { margin:3pt 0 7pt 16pt; padding:0; }
li { margin:1.5pt 0; }
pre { background:#f2f4f6; border:0.5pt solid #ccd3db; padding:6pt; font-size:8pt; white-space:pre-wrap; }
code { font-family:Consolas, monospace; font-size:0.92em; }
a { color:#145d8b; text-decoration:none; }
figure { margin:7pt auto 9pt; text-align:center; break-inside:avoid; }
figure img { max-width:100%; max-height:105mm; object-fit:contain; }
figure img[src*="audit_"] { max-height:75mm; }
figcaption { margin-top:3pt; font-size:8pt; font-style:italic; color:#4b5867; }
.toc { border:1px solid #cad6df; background:#f7fafc; padding:7pt 12pt; margin:9pt 0 15pt; }
.toc h2 { margin:0 0 4pt; }
.toc ul { columns:2; column-gap:18pt; margin:0 0 0 14pt; font-size:8pt; }
.toc li { break-inside:avoid; margin:2pt 0; }
.toc-level-2 { margin-left:10pt; list-style-type:circle; }
"""
    if title.startswith("D4"):
        # Keep the expanded evidence, environment profile, and precise
        # references within the handout's 12-15 page report limit. Start the
        # references together so the final page is not limited to a short tail.
        css = css.replace("margin: 18mm 17mm 18mm 17mm;",
                          "margin: 14mm 17mm 14mm 17mm;")
        css = css.replace("font-size:10pt; line-height:1.32;",
                          "font-size:9.5pt; line-height:1.22;")
        css += '\nh2[id="references"] { break-before: page; }\n'
    elif title.startswith("D1"):
        # Keep the evaluation, risk and work-allocation sections together on
        # the proposal's last page instead of stranding one risk row there.
        css += '\nh2[id="4-evaluation-plan"] { break-before: page; }\n'
    title_html = ""
    if toc_html and content and content[0].startswith('<h1 class="document-title"'):
        title_html = content.pop(0)
    return "<!doctype html><html><head><meta charset='utf-8'><title>" + html.escape(title) + "</title><style>" + css + "</style></head><body>" + title_html + toc_html + "".join(content) + "</body></html>"


def xml_text(s: str) -> str:
    return escape(s, {"\"": "&quot;"})


def parse_inline_runs(text: str) -> str:
    parts = re.split(r"(`[^`]+`|\*\*.+?\*\*|(?<!\*)\*[^*]+\*(?!\*))", text)
    out = []
    for part in parts:
        if not part:
            continue
        props = ""
        value = part
        if part.startswith("**") and part.endswith("**"):
            props = "<w:b/>"
            value = part[2:-2]
        elif part.startswith("*") and part.endswith("*"):
            props = "<w:i/>"
            value = part[1:-1]
        elif part.startswith("`") and part.endswith("`"):
            props = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:color w:val="40566D"/>'
            value = part[1:-1]
        value = re.sub(r"\[([^]]+)\]\(([^)]+)\)", r"\1 (\2)", value)
        out.append(f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{xml_text(value)}</w:t></w:r>')
    return "".join(out)


def docx_paragraph(text: str, style: str | None = None, align: str | None = None) -> str:
    ppr = f'<w:pStyle w:val="{style}"/>' if style else ""
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    return f"<w:p><w:pPr>{ppr}</w:pPr>{parse_inline_runs(text)}</w:p>"


def image_drawing(rel_id: str, name: str, cx: int, cy: int, doc_id: int) -> str:
    return f'''<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{doc_id}" name="{xml_text(name)}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="{xml_text(name)}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'''


def make_docx(md_path: Path, target: Path, document_title: str) -> None:
    source = md_path.read_text(encoding="utf-8")
    blocks = list(markdown_blocks(source))
    body = []
    media: list[tuple[Path, str]] = []
    image_relations = []
    image_id = 1
    for block in blocks:
        kind = block[0]
        if kind == "heading":
            _, level, text = block
            text = re.sub(r"\s+#+\s*$", "", text)
            style = "Title" if level == 1 and not body else f"Heading{min(level, 3)}"
            body.append(docx_paragraph(text, style))
        elif kind == "paragraph":
            body.append(docx_paragraph(block[1]))
        elif kind == "quote":
            body.append(docx_paragraph(block[1], "Quote"))
        elif kind == "code":
            body.append(docx_paragraph(block[2], "CodeBlock"))
        elif kind == "list":
            for item in block[2]:
                body.append(docx_paragraph(("1. " if block[1] else "• ") + item, "ListParagraph"))
        elif kind == "table":
            rows = block[1]
            body.append('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="5000" w:type="pct"/><w:tblLayout w:type="autofit"/></w:tblPr><w:tblGrid>')
            cols = max(len(row) for row in rows)
            body.append("".join('<w:gridCol w:w="1200"/>' for _ in range(cols)))
            body.append("</w:tblGrid>")
            for ri, row in enumerate(rows):
                body.append("<w:tr>")
                for cell in row:
                    shade = '<w:shd w:fill="173D5C"/>' if ri == 0 else ""
                    color = '<w:rPr><w:color w:val="FFFFFF"/><w:b/></w:rPr>' if ri == 0 else ""
                    run = f'<w:r>{color}<w:t xml:space="preserve">{xml_text(cell)}</w:t></w:r>'
                    body.append(f'<w:tc><w:tcPr><w:tcW w:w="1200" w:type="dxa"/>{shade}</w:tcPr><w:p><w:pPr><w:spacing w:after="40"/></w:pPr>{run}</w:p></w:tc>')
                body.append("</w:tr>")
            body.append("</w:tbl>")
        elif kind == "image":
            img = resolve_image(md_path, block[2])
            rel_id = f"rId{image_id}"
            suffix = img.suffix.lower()
            if suffix not in (".png", ".jpg", ".jpeg"):
                raise ValueError(f"Unsupported image format for DOCX: {img}")
            image_relations.append((rel_id, f"media/image{image_id}{suffix}"))
            media.append((img, f"word/media/image{image_id}{suffix}"))
            import struct
            if suffix == ".png":
                with img.open("rb") as stream:
                    header = stream.read(24)
                width, height = struct.unpack(">II", header[16:24])
            else:
                width, height = 1200, 650
            cx = MAX_WIDTH_EMU
            cy = round(cx * height / max(width, 1))
            max_height = 5_000_000
            if cy > max_height:
                cx = round(cx * max_height / cy)
                cy = max_height
            body.append(image_drawing(rel_id, img.name, cx, cy, image_id))
            image_id += 1

    if document_title.startswith("D4"):
        toc = [docx_paragraph("Contents", "Heading1")]
        for block in blocks:
            if block[0] == "heading" and block[1] in (1, 2):
                text = re.sub(r"\s+#+\s*$", "", block[2])
                if block[1] == 2:
                    toc.append(docx_paragraph("    " + text, "TOC1"))
                elif text != document_title:
                    toc.append(docx_paragraph(text, "TOC0"))
        body = toc + body

    sect = '''<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/><w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="850" w:right="900" w:bottom="900" w:left="900" w:header="450" w:footer="450" w:gutter="0"/></w:sectPr>'''
    document = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>{''.join(body)}{sect}</w:body></w:document>'''
    styles = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Aptos" w:hAnsi="Aptos"/><w:sz w:val="20"/><w:color w:val="1F2937"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="110" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:color w:val="143454"/><w:sz w:val="36"/></w:rPr><w:pPr><w:spacing w:after="220"/></w:pPr></w:style><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="260" w:after="100"/></w:pPr><w:rPr><w:b/><w:color w:val="143454"/><w:sz w:val="28"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="70"/></w:pPr><w:rPr><w:b/><w:color w:val="205F7C"/><w:sz w:val="23"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/></w:pPr><w:rPr><w:b/><w:color w:val="205F7C"/><w:sz w:val="21"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:pPr><w:ind w:left="240"/><w:spacing w:before="90" w:after="90"/></w:pPr><w:rPr><w:color w:val="384A5C"/><w:i/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="CodeBlock"><w:name w:val="Code Block"/><w:pPr><w:spacing w:before="80" w:after="80"/></w:pPr><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:sz w:val="16"/><w:color w:val="40566D"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="Caption"/><w:pPr><w:jc w:val="center"/><w:spacing w:after="140"/></w:pPr><w:rPr><w:i/><w:color w:val="4B5867"/><w:sz w:val="16"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:pPr><w:ind w:left="360"/><w:spacing w:after="60"/></w:pPr></w:style><w:style w:type="paragraph" w:styleId="TOC0"><w:name w:val="TOC 0"/><w:rPr><w:b/><w:color w:val="143454"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="TOC 1"/><w:pPr><w:ind w:left="260"/></w:pPr></w:style></w:styles>'''
    rels = ['<Relationship Id="rIdHeader" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header.xml"/>', '<Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer.xml"/>']
    rels.extend(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="{target}"/>' for rid, target in image_relations)
    relationships = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>"
    header = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="4" w:color="9CB5C5" w:space="3"/></w:pBdr></w:pPr><w:r><w:rPr><w:color w:val="526174"/><w:sz w:val="16"/></w:rPr><w:t>Computer Networks — Assignment 3</w:t></w:r></w:p></w:hdr>'''
    footer = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:color w:val="526174"/><w:sz w:val="16"/></w:rPr><w:t>Page </w:t></w:r><w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>'''
    content_types = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>', '<Default Extension="xml" ContentType="application/xml"/>', '<Default Extension="png" ContentType="image/png"/>', '<Default Extension="jpg" ContentType="image/jpeg"/>', '<Default Extension="jpeg" ContentType="image/jpeg"/>', '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>', '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>', '<Override PartName="/word/header.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>', '<Override PartName="/word/footer.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>']
    ct_xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' + "".join(content_types) + "</Types>"
    root_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'''
    settings = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:updateFields w:val="true"/></w:settings>'''
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct_xml)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/settings.xml", settings)
        z.writestr("word/_rels/document.xml.rels", relationships)
        z.writestr("word/header.xml", header)
        z.writestr("word/footer.xml", footer)
        for src, target_name in media:
            z.write(src, target_name)


def pdf_page_count(path: Path) -> int:
    data = path.read_bytes()
    return len(re.findall(rb"/Type\s*/Page(?:\s|>)", data))


def pdf_browser() -> Path:
    for path in PDF_BROWSER_CANDIDATES:
        if path.is_file():
            return path
    raise FileNotFoundError("An existing Chrome or Edge installation was not found; no renderer will be installed.")


def export_pdf(browser: Path, html_path: Path, pdf_path: Path) -> int:
    html_url = html_path.resolve().as_uri()
    profile = ROOT / "tmp" / "pdf-browser-profile"
    command = [str(browser), "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-gpu-sandbox", "--disable-software-rasterizer", "--disable-features=VizDisplayCompositor", "--disable-extensions", "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile}", "--no-pdf-header-footer", f"--print-to-pdf={pdf_path.resolve()}", html_url]
    env = os.environ.copy()
    env["TEMP"] = str(ROOT / "tmp")
    env["TMP"] = str(ROOT / "tmp")
    subprocess.run(command, check=True, timeout=180, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not pdf_path.is_file() or pdf_path.stat().st_size < 10_000:
        raise RuntimeError(f"PDF export failed or produced a small file: {pdf_path}")
    return pdf_page_count(pdf_path)


def copy_project(destination: Path) -> None:
    ignore = shutil.ignore_patterns(
        "__pycache__", "*.pyc", "tmp", ".pytest_cache", ".mypy_cache",
        "fontlist-*.json", ".env*", "*.pem", "*.p12", "*.pfx", "*.key",
    )
    for name in ("analysis", "config", "experiments", "labnet", "loadgen", "server", "tests", "results"):
        shutil.copytree(ROOT / name, destination / name, ignore=ignore)
    (destination / "data").mkdir()
    for exam in (ROOT / "data").glob("*.json"):
        shutil.copy2(exam, destination / "data" / exam.name)
    for name in ("README.md", "run_all.ps1", "run_all.sh", ".gitignore"):
        shutil.copy2(ROOT / name, destination / name)
    shutil.copytree(ROOT / "docs", destination / "docs", ignore=ignore)


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python docs/build_submission.py submission/final-assignment-audit-YYYYMMDD", file=sys.stderr)
        return 2
    destination = (ROOT / sys.argv[1]).resolve()
    if ROOT not in destination.parents:
        raise ValueError("Submission output must stay inside the D: project directory.")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing submission folder: {destination}")
    statement_paths = (ROOT / "docs/Statement.pdf", ROOT / "docs/Statement (1).pdf")
    statement_path = next((path for path in statement_paths if path.is_file()), None)
    if statement_path is None:
        print("NOTICE: no docs/Statement*.pdf handout was found; exact rubric review remains pending.")
    else:
        print(f"Assignment handout included: {statement_path.relative_to(ROOT)}")
    browser = pdf_browser()
    export_dir = destination / "documents"
    export_dir.mkdir(parents=True)
    # The PDF renderer needs the packaged result figures before printing.
    copy_project(destination)
    (ROOT / "tmp").mkdir(exist_ok=True)
    outputs = []
    for stem, title in (("proposal", "D1 Proposal"), ("report", "D4 Technical Report")):
        md = ROOT / "docs" / f"{stem}.md"
        html_path = export_dir / f"{stem}.html"
        # Use the same figure files for the Markdown and HTML deliverables.
        html_content = make_html(md, title).replace('src="figures/', 'src="../docs/figures/')
        html_path.write_text(html_content, encoding="utf-8")
        docx_path = export_dir / f"{stem}.docx"
        make_docx(md, docx_path, title)
        pdf_path = export_dir / f"{stem}.pdf"
        pages = export_pdf(browser, html_path, pdf_path)
        outputs.append((stem, pages, pdf_path.stat().st_size))
    proposal_pages = next(p for n, p, _ in outputs if n == "proposal")
    report_pages = next(p for n, p, _ in outputs if n == "report")
    if not (2 <= proposal_pages <= 3):
        raise RuntimeError(f"Proposal export is {proposal_pages} pages; requested range is 2–3.")
    if not (12 <= report_pages <= 15):
        raise RuntimeError(f"Report export is {report_pages} pages; requested range is 12–15.")
    package_readme = """# Assignment 3 submission package\n\nThis package contains a copy of the project source, tests, Windows and Linux runner scripts, documentation, and archived and current experimental evidence. The source `results/` tree was copied; it was not moved, cleared, or overwritten.\n\n## Review order\n\n1. `docs/final_audit.md` — exact F1–F10, E1–E8, D1–D6, and C1–C10 criteria from `docs/Statement (1).pdf`, evidence status, and remaining work. The matrix is an evidence audit, not an instructor score.\n2. `documents/proposal.pdf` and `documents/report.pdf` — 2–3-page proposal and 12–15-page report review drafts; matching DOCX and HTML print sources are alongside them. DOCX may repaginate in Word.\n3. `docs/experimental_evidence.md` and `results/README.md` — provenance and descriptions for genuine results. Earlier preliminary runs, corrected results, failed smoke attempts, and local audit runs remain separately labeled.\n4. `docs/demo_guide.md`, `docs/diagrams.md`, and `docs/contribution_and_ethics.md` — demo, figures, AI declaration, and blank group-completion fields.\n\n## Reproduction\n\nUse the existing Python environment. From PowerShell in this folder, run `python -m unittest discover -s tests -t . -v`. See the direct Python reproduction commands in README.md. Run them in fresh result directories. No software was installed for this package.\n\n## Limits\n\nThe Windows scale campaign and its limits are recorded in `docs/windows_scale_validation.md`. It tests the local workload separately from the archived smoke repetitions. See `docs/timer_validation_followup.md` for the timer diagnosis, original failed-trial review, fresh independent repetitions and updated confidence intervals. E7 and Linux-specific measurements remain pending instructor-supervised laboratory work. Group members must fill in only their genuine contributions, personal details, and signatures. AI assistance is declared in `docs/contribution_and_ethics.md`.\n"""
    (destination / "SUBMISSION_README.md").write_text(package_readme, encoding="utf-8")
    for stem, pages, size in outputs:
        print(f"{stem}: {pages} pages; PDF {size:,} bytes; DOCX and HTML included")
    print(f"Submission folder created: {destination}")
    print("Source and all existing results were copied; original results were not moved or overwritten.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
