"""Joins the guide parts, fills in the contents page numbers and prints the PDF with Chrome (twice: the first pass finds the page numbers)."""
import re, subprocess, sys, tempfile
from pathlib import Path
import pymupdf
HERE = Path(__file__).parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = HERE.parent / "How Indigo Assist works.pdf"
html = "".join((HERE / f"{p}.part").read_text(encoding="utf-8") for p in "abc")
heads = [(m.start(), m[1], m[2]) for m in re.finditer(r'<h1 id="(\w+)"[^>]*>(.*?)</h1>', html)]
parts = [(m.start(), m[1]) for m in re.finditer(r'<div class="part"><b>(.*?)</b>', html)]
number = {i: n for n, (_, i, _) in enumerate(heads, 1)}
html = re.sub(r'(<h1 id="(\w+)"[^>]*>)', lambda m: f"{m[1]}<small>Chapter {number[m[2]]}</small>", html)


def toc(pages):
    rows = [(p, f'<li class="h">{t}</li>') for p, t in parts] + [(p, f'<li><a href="#{i}">{t}</a><span>{pages.get(i, "00")}</span></li>') for p, i, t in heads]
    return '<ul class="toc">' + "".join(r for _, r in sorted(rows)) + "</ul>"


def render(pages, tmp):
    src = HERE / "guide.html"; src.write_text(html.replace("@@TOC@@", toc(pages)), encoding="utf-8")
    raw = Path(tmp) / "raw.pdf"; raw.unlink(missing_ok=True)
    subprocess.run([CHROME, "--headless", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={raw}", src.as_uri()], check=True, capture_output=True, timeout=120)
    return pymupdf.open(stream=raw.read_bytes(), filetype="pdf")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    doc, pages = render({}, tmp), {}
    for n, page in enumerate(doc, 1):
        for c in re.findall(r"^Chapter (\d+)\s*$", page.get_text(), re.M): pages[heads[int(c) - 1][1]] = n
    assert len(pages) == len(heads), (len(pages), len(heads))
    doc = render(pages, tmp)
for n, page in enumerate(doc, 1):
    if n > 1: page.insert_textbox(pymupdf.Rect(0, page.rect.height - 38, page.rect.width, page.rect.height - 18), str(n), fontsize=9, align=1, color=(.29, .34, .45))
doc.set_metadata({"title": "How Indigo Assist works", "subject": "The complete chatbot explained in simple English"})
doc.save(OUT, garbage=4, deflate=True)
(HERE / "guide.html").unlink()
print(len(doc), "pages", round(OUT.stat().st_size / 1e6, 2), "MB")
