"""Builds docs/TECHNICAL.pdf (the 2-page technical description the submission form asks for) from TECHNICAL.md.
Role: member 4 (quality and domain: test cases, measurement, documentation).

  uv run --no-project --python 3.11 --with markdown --with pypdf python tools/make_tech_pdf.py

Markdown -> right-to-left HTML in the competition's look (dark purple banner, pixel accents, numbered sections) with the
bundled Arabic font -> PDF printed by a local Chrome or Edge (headless). Works offline. Fails loudly past 2 pages.
"""
import os, pathlib, re, shutil, subprocess, sys
import markdown
from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "TECHNICAL.md", ROOT / "docs" / "TECHNICAL.pdf"
FONT = (ROOT / "assets" / "fonts" / "NotoNaskhArabic.ttf").as_uri()

CSS = f"""
@font-face {{font-family: Naskh; src: url('{FONT}');}}
@page {{size: A4; margin: 9mm 10mm;}}
* {{-webkit-print-color-adjust: exact; print-color-adjust: exact; box-sizing: border-box;}}
:root {{--night:#160E2A; --deep:#2A1750; --violet:#7C3AED; --glow:#C084FC; --ink:#1E1530; --muted:#5B5070;
        --card:#FFFFFF; --paper:#F4F0FB; --line:#2A1A4A; --cream:#EDE6A6;}}
html, body {{background: var(--paper);}}
body {{direction: rtl; font-family: Naskh, 'Segoe UI', Arial, sans-serif; font-size: 9pt; line-height: 1.45; color: var(--ink); margin: 0;}}

/* banner, like the competition site: night sky, glow, pixel ground */
.hero {{position: relative; overflow: hidden; color: #fff; padding: 12pt 16pt 16pt; margin-bottom: 7pt;
        border: 2px solid var(--line); box-shadow: 4px 4px 0 var(--line);
        background:
          radial-gradient(1.2px 1.2px at 12% 22%, #fff 60%, transparent 61%),
          radial-gradient(1px 1px at 28% 64%, #e9d5ff 60%, transparent 61%),
          radial-gradient(1.4px 1.4px at 46% 18%, #fff 60%, transparent 61%),
          radial-gradient(1px 1px at 63% 48%, #fff 60%, transparent 61%),
          radial-gradient(1.2px 1.2px at 78% 26%, #e9d5ff 60%, transparent 61%),
          radial-gradient(1px 1px at 90% 70%, #fff 60%, transparent 61%),
          radial-gradient(ellipse 60% 120% at 15% 0%, rgba(192,132,252,.45), transparent 60%),
          radial-gradient(ellipse 50% 100% at 95% 10%, rgba(124,58,237,.55), transparent 60%),
          linear-gradient(160deg, var(--night) 0%, var(--deep) 100%);}}
.hero .ground {{position: absolute; left: 0; right: 0; bottom: 0; height: 7pt;
               background: repeating-linear-gradient(90deg, #4C1D95 0 7pt, #6D28D9 7pt 14pt, #3B0764 14pt 21pt, #7C3AED 21pt 28pt);}}
.badge {{display: inline-block; direction: ltr; font-family: 'Courier New', monospace; font-weight: 700; font-size: 7pt;
         letter-spacing: 2.5pt; color: #fff; border: 1.5px solid #fff; padding: 1.5pt 6pt; background: rgba(0,0,0,.35);}}
.hero h1 {{font-size: 18pt; line-height: 1.3; margin: 5pt 0 1pt; color: #fff; text-shadow: 2px 2px 0 #000;}}
.hero p {{margin: 0; color: #E9D5FF; font-size: 9.5pt;}}
.pix {{position: absolute; top: 12pt; left: 16pt; display: flex; gap: 2.5pt; align-items: flex-end;}}
.pix i {{display: block; width: 6pt; height: 16pt; background: var(--glow); box-shadow: 0 0 6pt rgba(192,132,252,.9);}}
.pix i.gap {{background: transparent; border: 1.5px dashed var(--glow); box-shadow: none;}}

/* numbered section cards */
section {{background: var(--card); border: 1.5px solid var(--line); box-shadow: 3px 3px 0 var(--line);
          padding: 5pt 10pt 6pt; margin: 0 0 7pt; break-inside: avoid;}}
h2 {{display: flex; align-items: center; gap: 6pt; font-size: 11pt; color: var(--deep); margin: 0 0 3pt;}}
h2 .num {{display: inline-flex; align-items: center; justify-content: center; width: 15pt; height: 15pt; font-size: 9.5pt;
          background: var(--cream); color: #000; border: 1.5px solid #000; box-shadow: 2px 2px 0 #000; font-family: 'Courier New', monospace; font-weight: 700;}}
p, li {{margin: 1.5pt 0;}}
ul, ol {{margin: 1.5pt 0; padding-inline-start: 15pt;}}
li::marker {{color: var(--violet);}}
table {{border-collapse: collapse; width: 100%; margin: 3pt 0; font-size: 8.5pt;}}
th, td {{border: 1px solid #CFC3E6; padding: 1.8pt 5pt; text-align: right; vertical-align: top;}}
th {{background: var(--deep); color: #fff;}}
tr:nth-child(even) td {{background: #F7F3FD;}}
code {{font-family: Consolas, monospace; font-size: 8pt; direction: ltr; unicode-bidi: isolate; background: #EFE8FB; padding: 0 2pt;}}
strong {{color: var(--deep);}}
"""


def browser():
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              shutil.which("chromium"), shutil.which("google-chrome"), shutil.which("msedge")):
        if p and os.path.exists(p):
            return p
    sys.exit("No Chrome or Edge found to print the PDF.")


def build_html(md_text):
    body = markdown.markdown(md_text, extensions=["tables", "fenced_code"])
    # the title and the team line become the banner
    title = re.search(r"<h1>(.*?)</h1>", body, re.S).group(1)
    body = re.sub(r"<h1>.*?</h1>\s*", "", body, count=1, flags=re.S)
    team = re.match(r"\s*<p>(.*?)</p>", body, re.S)
    sub = team.group(1) if team else ""
    body = body[team.end():] if team else body
    pix = "".join("<i class='gap'></i>" if k >= 10 else "<i></i>" for k in range(12))
    hero = (f"<header class='hero'><div class='pix'>{pix}</div><span class='badge'>PHASE 2 - PROTOTYPE</span>"
            f"<h1>{title}</h1><p>{sub}</p><div class='ground'></div></header>")
    # each "## N. title" and what follows it becomes a numbered card
    parts = re.split(r"(?=<h2>)", body)
    cards = []
    for part in parts:
        if not part.strip():
            continue
        part = re.sub(r"<h2>\s*(\d+)\.\s*(.*?)</h2>", r"<h2><span class='num'>\1</span>\2</h2>", part, count=1, flags=re.S)
        cards.append(f"<section>{part}</section>")
    return (f"<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><style>{CSS}</style></head>"
            f"<body>{hero}{''.join(cards)}</body></html>")


def main():
    html = ROOT / "docs" / "_technical.html"
    html.write_text(build_html(SRC.read_text(encoding="utf-8")), encoding="utf-8")
    subprocess.run([browser(), "--headless", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=5000",
                    f"--print-to-pdf={OUT}", html.as_uri()], check=True, capture_output=True, timeout=120)
    html.unlink()
    pages = len(PdfReader(OUT).pages)
    print(f"{OUT} : {pages} page(s)")
    if pages > 2:
        sys.exit("Longer than 2 pages: shorten TECHNICAL.md")


if __name__ == "__main__":
    main()
