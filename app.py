import threading, os, re, shutil, subprocess, tempfile, uuid, glob
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask
import pymupdf as fitz
from pdf2docx import Converter
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.environ.get("TESSDATA_PREFIX") or os.path.join(HERE, "tessdata")
ENV = dict(os.environ, TESSDATA_PREFIX=TD)
app = FastAPI()
LOCK = threading.Semaphore(1)
ARABIC = re.compile(r'[\u0600-\u06FF]')

def is_scanned(pdf):
    d = fitz.open(pdf); n = len(d); good = 0
    for p in d:
        if len(p.get_text().strip()) > 30: good += 1
    return good < max(1, n) * 0.5

def ocr_to_docx(pdf, out):
    d = fitz.open(pdf); doc = Document()
    for i, page in enumerate(d):
        img = os.path.join(os.path.dirname(out), f"p{i}.png")
        page.get_pixmap(dpi=250).save(img)
        r = subprocess.run(["tesseract", img, "stdout", "-l", "ara+eng", "--tessdata-dir", TD, "--psm", "6"],
                           capture_output=True, text=True, env=ENV, timeout=300)
        for para in re.split(r'\n\s*\n', r.stdout.strip()):
            para = para.strip()
            if not para: continue
            p = doc.add_paragraph(); run = p.add_run(para.replace("\n", "\u000b") if False else para)
            ar = len(ARABIC.findall(para)) > len(para) * 0.3
            if ar:
                pPr = p._p.get_or_add_pPr(); b = OxmlElement('w:bidi'); pPr.append(b)
                rPr = run._r.get_or_add_rPr(); rt = OxmlElement('w:rtl'); rPr.append(rt)
                run.font.name = "Noto Naskh Arabic"
                rPr.rFonts.set(qn('w:cs'), "Noto Naskh Arabic")
                run.font.size = Pt(14)
        if i < len(d) - 1: doc.add_page_break()
    doc.save(out)

def fix_pdf_rtl_note(): pass

@app.post("/convert")
def convert(file: UploadFile = File(...), mode: str = Form("auto")):
    LOCK.acquire()
    tmp = tempfile.mkdtemp()
    cleanup = BackgroundTask(lambda: (shutil.rmtree(tmp, True), LOCK.release()))
    try:
        name = os.path.basename(file.filename or "file")
        base, ext = os.path.splitext(name); ext = ext.lower()
        src = os.path.join(tmp, "in" + ext)
        with open(src, "wb") as f: f.write(file.file.read())
        if ext == ".pdf":
            out = os.path.join(tmp, "out.docx")
            if mode == "ocr" or (mode == "auto" and is_scanned(src)):
                ocr_to_docx(src, out)
            else:
                cv = Converter(src); cv.convert(out); cv.close()
            return FileResponse(out, filename=base + ".docx", background=cleanup,
                headers={"X-Mode": "ocr" if mode == "ocr" or (mode=="auto" and is_scanned(src)) else "digital"})
        elif ext in (".doc", ".docx", ".odt", ".rtf", ".txt"):
            subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp}/lo", "--convert-to", "pdf", "--outdir", tmp, src],
                           capture_output=True, timeout=180)
            out = os.path.join(tmp, "in.pdf")
            if not os.path.exists(out): raise HTTPException(500, "Conversion failed")
            return FileResponse(out, filename=base + ".pdf", background=cleanup)
        else:
            raise HTTPException(400, "Unsupported file type")
    except HTTPException:
        shutil.rmtree(tmp, True); LOCK.release(); raise
    except Exception as e:
        shutil.rmtree(tmp, True); LOCK.release(); raise HTTPException(500, "Conversion failed: " + str(e)[:200])

@app.get("/", response_class=HTMLResponse)
def index(): return open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
