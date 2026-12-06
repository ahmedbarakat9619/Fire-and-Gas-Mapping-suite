"""Write the study into ANY company Word document used as a template.

Kept from the template: cover page, title block, header/footer frames, page borders, styles and numbering.
Removed: the old body (everything from the table of contents / first Heading 1 to the end) and the header images the
user un-ticks (other companies' logos). Replaced: cover / title-block / header texts through a find->replace map, and
optionally the cover picture.

The new body reuses the template's own formatting, captured from the old body before it is dropped: the paragraph
properties of its first Heading 1/2/3, body text, bullet (with its list numbering), caption and table style. The
table of contents, list of figures and list of tables are real Word fields (Word refreshes them on opening); their
cached page numbers are computed by a two-pass LibreOffice render when LibreOffice is available.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
IMG_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
KEEP_REL_TYPES = ("styles", "numbering", "settings", "theme", "fontTable", "webSettings", "footnotes", "endnotes",
                  "customXml", "glossaryDocument", "people", "commentsExtended")


# ----------------------------------------------------------------------------- package helpers
class Package:
    def __init__(self, path: str):
        self.dir = tempfile.mkdtemp(prefix="fgs_tpl_")
        with zipfile.ZipFile(path) as z:
            z.extractall(self.dir)

    def p(self, name):
        return os.path.join(self.dir, name)

    def read(self, name):
        with open(self.p(name), encoding="utf8") as fh:
            return fh.read()

    def write(self, name, txt):
        os.makedirs(os.path.dirname(self.p(name)), exist_ok=True)
        with open(self.p(name), "w", encoding="utf8") as fh:
            fh.write(txt)

    def exists(self, name):
        return os.path.exists(self.p(name))

    def save(self, out: str):
        if os.path.exists(out):
            os.remove(out)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            ct = "[Content_Types].xml"
            z.write(self.p(ct), ct)
            for root, _, files in os.walk(self.dir):
                for f in files:
                    full = os.path.join(root, f)
                    arc = os.path.relpath(full, self.dir).replace(os.sep, "/")
                    if arc != ct:
                        z.write(full, arc)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def _rels_name(part: str) -> str:
    d, f = os.path.split(part)
    return f"{d}/_rels/{f}.rels"


def _para_text(p: str) -> str:
    return "".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p))


def _unescape(s: str) -> str:
    return s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&")


# ----------------------------------------------------------------------------- inspection (for the UI)
@dataclass
class HeaderImage:
    part: str  # word/header1.xml
    name: str  # docPr name
    index: int  # n-th drawing in the part
    target: str  # media path or "" (shape without picture)


@dataclass
class TemplateInfo:
    texts: list = field(default_factory=list)  # distinct non-empty paragraph texts of cover + headers/footers
    header_images: list = field(default_factory=list)
    cover_images: list = field(default_factory=list)  # (rId, target)
    styles: dict = field(default_factory=dict)  # captured style names found
    has_toc: bool = False


def _split(doc: str):
    """(head, prefix, old_body, sectprs) - prefix = cover/title block before the TOC or first Heading 1."""
    b = doc.find("<w:body>") + len("<w:body>")
    th = doc.find('w:val="TOCHeading"')
    cut = -1
    if th > 0:
        sdt = doc.rfind("<w:sdt>", b, th)
        cut = sdt if sdt > 0 and doc.rfind("</w:sdt>", b, th) < sdt else doc.rfind("<w:p ", b, th)
        if cut < 0:
            cut = doc.rfind("<w:p>", b, th)
    if cut < 0:
        h1 = doc.find('w:val="Heading1"', b)
        if h1 > 0:
            cut = max(doc.rfind("<w:p ", b, h1), doc.rfind("<w:p>", b, h1))
    if cut < 0:
        cut = doc.rfind("<w:sectPr", b)
    end = doc.rfind("</w:body>")
    last_sect = doc.rfind("<w:sectPr", cut, end)
    old_body = doc[cut:last_sect] if last_sect > 0 else doc[cut:end]
    sects = re.findall(r"<w:sectPr\b.*?</w:sectPr>", doc, re.S)
    return doc[:b], doc[b:cut], old_body, sects, th > 0


def inspect(path: str) -> TemplateInfo:
    pk = Package(path)
    try:
        doc = pk.read("word/document.xml")
        head, prefix, old, sects, has_toc = _split(doc)
        info = TemplateInfo(has_toc=has_toc)
        seen = set()

        def add_texts(xml):
            for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
                t = _unescape(_para_text(p)).strip()
                if t and t not in seen:
                    seen.add(t)
                    info.texts.append(t)
        add_texts(prefix)
        rels = pk.read("word/_rels/document.xml.rels")
        for part in _header_footer_parts(pk, rels):
            x = pk.read(part)
            add_texts(x)
            prels = pk.read(_rels_name(part)) if pk.exists(_rels_name(part)) else ""
            for i, m in enumerate(re.finditer(r"<wp:docPr [^>]*name=\"([^\"]*)\"", x)):
                seg = x[m.start(): x.find("</w:drawing>", m.start())]
                rid = re.search(r'r:embed="([^"]+)"', seg)
                tgt = ""
                if rid:
                    t = re.search(rf'Id="{rid.group(1)}"[^>]*Target="([^"]+)"', prels) or \
                        re.search(rf'Target="([^"]+)"[^>]*Id="{rid.group(1)}"', prels)
                    tgt = t.group(1) if t else ""
                info.header_images.append(HeaderImage(part, m.group(1), i, tgt))
        big = largest_image_rel(prefix)
        rids = re.findall(r'r:embed="([^"]+)"', prefix)
        rids = ([big] if big else []) + [r for r in rids if r != big]
        for rid in rids:
            t = re.search(rf'Id="{rid}"[^>]*Target="([^"]+)"', rels) or re.search(rf'Target="([^"]+)"[^>]*Id="{rid}"', rels)
            if t and (rid, t.group(1)) not in info.cover_images:
                info.cover_images.append((rid, t.group(1)))
        info.styles = {k: bool(v) for k, v in capture_formats(old).items()}
        return info
    finally:
        pk.cleanup()


def largest_image_rel(xml: str) -> str:
    """rId of the largest inline/anchored picture (by extent) - the cover picture by default."""
    best, area = "", -1
    for m in re.finditer(r"<w:drawing>.*?</w:drawing>", xml, re.S):
        d = m.group(0)
        ext = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', d)
        rid = re.search(r'r:embed="([^"]+)"', d)
        if ext and rid and int(ext.group(1)) * int(ext.group(2)) > area:
            best, area = rid.group(1), int(ext.group(1)) * int(ext.group(2))
    return best


def _header_footer_parts(pk: Package, rels: str) -> list:
    out = []
    for t in re.findall(r'Target="((?:header|footer)\d+\.xml)"', rels):
        if pk.exists("word/" + t):
            out.append("word/" + t)
    return sorted(set(out))


MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December|"
          "Jan\\.?|Feb\\.?|Mar\\.?|Apr\\.?|Jun\\.?|Jul\\.?|Aug\\.?|Sept?\\.?|Oct\\.?|Nov\\.?|Dec\\.?")


def suggest_mapping(info: TemplateInfo, project=None) -> list:
    """Pre-filled find/replace rows: dates -> this month; everything else left for the engineer to fill."""
    import datetime as _dt
    today = _dt.date.today()
    rows = []
    for t in info.texts:
        m = re.search(rf"\b({MONTHS})\s*(\d{{4}})\b", t)
        if m:
            abbrev = m.group(1).endswith(".") or len(m.group(1).rstrip(".")) <= 4
            new = today.strftime("%b. %Y" if abbrev else "%B %Y")
            rows.append((m.group(0), new))
        elif project is not None and len(t) > 15 and t.upper() == t and any(w in t.upper() for w in
                                                                           ("REPORT", "ASSESSMENT", "STUDY")):
            rows.append((t, "FIRE & GAS MAPPING STUDY"))
    out, seen = [], set()
    for a, b in rows:
        if a not in seen:
            seen.add(a)
            out.append((a, b))
    return out


def extract_media(path: str, target: str, out_dir: str) -> str | None:
    """Copy one media file of the template (e.g. a header logo) for preview."""
    with zipfile.ZipFile(path) as z:
        name = "word/" + target if not target.startswith("word/") else target
        if name not in z.namelist():
            return None
        dst = os.path.join(out_dir, os.path.basename(target))
        with z.open(name) as src, open(dst, "wb") as fh:
            fh.write(src.read())
        return dst


# ----------------------------------------------------------------------------- formats captured from the old body
def capture_formats(old: str) -> dict:
    paras = re.findall(r"<w:p[ >].*?</w:p>", old, re.S)

    def first(pred):
        for p in paras:
            ppr = re.search(r"<w:pPr>.*?</w:pPr>", p, re.S)
            ppr = ppr.group(0) if ppr else ""
            if pred(p, ppr):
                rpr = re.search(r"<w:r[ >](?:(?!</w:r>).)*?(<w:rPr>.*?</w:rPr>)", p, re.S)
                return {"pPr": ppr, "rPr": rpr.group(1) if rpr else ""}
        return None

    def style(name):
        return lambda p, ppr: f'w:pStyle w:val="{name}"' in ppr
    out = {
        "h1": first(style("Heading1")),
        "h2": first(style("Heading2")),
        "h3": first(style("Heading3")),
        "body": first(lambda p, ppr: ('w:val="BodyText"' in ppr or 'w:val="Normal"' in ppr or "w:pStyle" not in ppr)
                      and len(_para_text(p)) > 80 and "<w:numPr>" not in ppr),
        "bullet": first(lambda p, ppr: ("<w:numPr>" in ppr or re.search(r'w:pStyle w:val="List[^"]*"', ppr))
                        and "Heading" not in ppr and "TOC" not in ppr and len(_para_text(p)) > 10),
        "caption": first(lambda p, ppr: re.match(r"\s*(Figure|Table|Fig\.)\s*\d", _unescape(_para_text(p)) or "")
                         is not None and len(_para_text(p)) < 200),
    }
    tbl = re.search(r'<w:tblStyle w:val="([^"]+)"', old)
    out["table_style"] = {"name": tbl.group(1)} if tbl else None
    return out


# ----------------------------------------------------------------------------- XML builders
class Builder:
    def __init__(self, fmt: dict, pk: Package):
        self.fmt, self.pk = fmt, pk
        self.toc, self.figs, self.tabs = [], [], []
        self.bm = 9000
        self.pic = 6000
        self.rels_add = []
        self.media = []

    def _ppr(self, key, fallback_style, extra=""):
        f = self.fmt.get(key)
        if f and f["pPr"]:
            ppr = f["pPr"]
            ppr = re.sub(r"<w:pageBreakBefore/>", "", ppr)
            if extra:
                ppr = ppr.replace("</w:pPr>", extra + "</w:pPr>") if "<w:rPr>" not in ppr else \
                    ppr.replace("<w:rPr>", extra + "<w:rPr>", 1)
            return ppr
        return f'<w:pPr><w:pStyle w:val="{fallback_style}"/>{extra}</w:pPr>'

    def _rpr(self, key, bold=False):
        f = self.fmt.get(key)
        r = f["rPr"] if f and f.get("rPr") else ""
        if bold:
            r = r.replace("</w:rPr>", "<w:b/><w:bCs/></w:rPr>") if r else "<w:rPr><w:b/><w:bCs/></w:rPr>"
        return r

    def run(self, text, key="body", bold=False):
        return f'<w:r>{self._rpr(key, bold)}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'

    def runs(self, content, key="body"):
        items = content if isinstance(content, list) else [content]
        out = []
        for it in items:
            if isinstance(it, tuple):
                out.append(self.run(it[1], key, True))
            else:
                out.append(self.run(str(it), key))
        return "".join(out)

    def heading(self, level, text, page_break=False):
        self.bm += 1
        self.toc.append((level, text, f"_TocFG{self.bm}"))
        key = f"h{level}"
        ppr = self._ppr(key, f"Heading{level}", "<w:pageBreakBefore/>" if page_break else "")
        return (f'<w:p>{ppr}<w:bookmarkStart w:id="{self.bm}" w:name="_TocFG{self.bm}"/>{self.run(text, key)}'
                f'<w:bookmarkEnd w:id="{self.bm}"/></w:p>')

    def para(self, content):
        return f'<w:p>{self._ppr("body", "BodyText")}{self.runs(content)}</w:p>'

    def bullet(self, content):
        if self.fmt.get("bullet"):
            return f'<w:p>{self._ppr("bullet", "ListParagraph")}{self.runs(content, "bullet")}</w:p>'
        return f'<w:p><w:pPr><w:pStyle w:val="ListParagraph"/></w:pPr>{self.runs(["• "] + ([content] if isinstance(content, str) else content))}</w:p>'

    def caption(self, kind, text):
        lst = self.figs if kind == "Figure" else self.tabs
        lst.append(text)
        n = len(lst)
        self.bm += 1
        lst[-1] = (text, f"_TocFG{self.bm}")
        ppr = self._ppr("caption", "Caption", "<w:keepNext/>" if kind == "Table" else "")
        rk = "caption"
        return (f'<w:p>{ppr}<w:bookmarkStart w:id="{self.bm}" w:name="_TocFG{self.bm}"/>'
                f'{self.run(kind + " ", rk)}'
                f'<w:r>{self._rpr(rk)}<w:fldChar w:fldCharType="begin"/></w:r>'
                f'<w:r>{self._rpr(rk)}<w:instrText xml:space="preserve"> SEQ {kind} \\* ARABIC </w:instrText></w:r>'
                f'<w:r>{self._rpr(rk)}<w:fldChar w:fldCharType="separate"/></w:r>{self.run(str(n), rk)}'
                f'<w:r>{self._rpr(rk)}<w:fldChar w:fldCharType="end"/></w:r>{self.run(" " + text, rk)}'
                f'<w:bookmarkEnd w:id="{self.bm}"/></w:p>')

    def table(self, headers, rows, widths=None):
        n = len(headers)
        widths = widths or [int(9600 / n)] * n
        st = (self.fmt.get("table_style") or {}).get("name", "TableGrid")
        grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)

        def cell(text, w, hdr=False):
            shd = '<w:shd w:val="clear" w:color="auto" w:fill="D9D9D9"/>' if hdr else ""
            return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shd}<w:vAlign w:val="center"/></w:tcPr>'
                    f'<w:p><w:pPr><w:spacing w:before="40" w:after="40"/><w:jc w:val="{"center" if hdr else "left"}"/>'
                    f'</w:pPr><w:r><w:rPr>{"<w:b/><w:bCs/>" if hdr else ""}<w:sz w:val="18"/><w:szCs w:val="18"/>'
                    f'</w:rPr><w:t xml:space="preserve">{escape(str(text))}</w:t></w:r></w:p></w:tc>')
        x = (f'<w:tbl><w:tblPr><w:tblStyle w:val="{st}"/><w:tblW w:w="0" w:type="auto"/><w:jc w:val="center"/>'
             '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" '
             f'w:noVBand="1"/></w:tblPr><w:tblGrid>{grid}</w:tblGrid>')
        x += '<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' + "".join(
            cell(h, widths[i], True) for i, h in enumerate(headers)) + "</w:tr>"
        for r in rows:
            x += '<w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(
                cell("" if c is None else c, widths[i]) for i, c in enumerate(r)) + "</w:tr>"
        return x + '</w:tbl><w:p><w:pPr><w:spacing w:before="0" w:after="60"/></w:pPr></w:p>'

    def image(self, path, width_in=6.0):
        from PIL import Image
        ext = os.path.splitext(path)[1].lower().lstrip(".") or "png"
        self.pic += 1
        name = f"fg_{self.pic}.{ext}"
        shutil.copy(path, self.pk.p("word/media/" + name))
        rid = f"rIdFG{self.pic}"
        self.rels_add.append(f'<Relationship Id="{rid}" Type="{IMG_REL}" Target="media/{name}"/>')
        self.media.append(ext)
        w, h = Image.open(path).size
        cx = int(width_in * 914400)
        cy = int(cx * h / max(w, 1))
        i = self.pic
        return ('<w:p><w:pPr><w:keepNext/><w:spacing w:before="120" w:after="0"/><w:jc w:val="center"/></w:pPr>'
                '<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{i}" name="Picture {i}"/>'
                '<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/'
                '2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic '
                'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:nvPicPr><pic:cNvPr id="{i}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
                f'<a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm>'
                f'<a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
                '</a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')

    # -- indexes (real fields with cached results)
    def _toc_line(self, style, text, page, anchor, ind):
        return (f'<w:pPr><w:pStyle w:val="{style}"/><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9580"/>'
                f'</w:tabs><w:spacing w:after="40"/><w:ind w:left="{ind}"/></w:pPr>'
                f'<w:hyperlink w:anchor="{anchor}" w:history="1"><w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
                f'<w:r><w:tab/></w:r><w:r><w:t>{page}</w:t></w:r></w:hyperlink>')

    def _field_block(self, instr, lines):
        if not lines:
            lines = [("TOC1", "(update field)", "", "_none", 0)]
        out = []
        for i, (style, text, page, anchor, ind) in enumerate(lines):
            body = self._toc_line(style, text, page, anchor, ind)
            pre = ""
            if i == 0:
                pre = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                       f'<w:r><w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
                       '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
            post = '<w:r><w:fldChar w:fldCharType="end"/></w:r>' if i == len(lines) - 1 else ""
            ppr_end = body.find("</w:pPr>") + len("</w:pPr>")
            out.append(f"<w:p>{body[:ppr_end]}{pre}{body[ppr_end:]}{post}</w:p>")
        return "".join(out)

    def title(self, text):
        return (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="120" w:after="120"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/>'
                f'<w:color w:val="1F3864"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr><w:t>{escape(text)}</w:t></w:r></w:p>')

    def indexes(self, pages: dict, labels: dict) -> str:
        pb = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
        toc = [(f"TOC{lvl}", txt, pages.get(a, ""), a, (lvl - 1) * 300) for lvl, txt, a in self.toc]
        figs = [("TableofFigures", f"Figure {i} {t}", pages.get(a, ""), a, 0) for i, (t, a) in enumerate(self.figs, 1)]
        tabs = [("TableofFigures", f"Table {i} {t}", pages.get(a, ""), a, 0) for i, (t, a) in enumerate(self.tabs, 1)]
        x = self.title(labels.get("toc", "Contents")) + self._field_block('TOC \\o "1-3" \\h \\z \\u', toc) + pb
        if figs:
            x += self.title(labels.get("lof", "List of Figures")) + self._field_block('TOC \\h \\z \\c "Figure"', figs)
        if tabs:
            x += self.title(labels.get("lot", "List of Tables")) + self._field_block('TOC \\h \\z \\c "Table"', tabs)
        return x + pb


# ----------------------------------------------------------------------------- text replacement & headers
def replace_texts(xml: str, mapping: list) -> str:
    """Paragraph-level find/replace; the paragraph keeps the formatting of its first run."""
    if not mapping:
        return xml

    def fix(m):
        p = m.group(0)
        txt = _unescape(_para_text(p))
        new = txt
        for old, rep in mapping:
            if old and old in new:
                new = new.replace(old, rep)
        if new == txt:
            return p
        first = [True]

        def sub(mm):
            if first[0]:
                first[0] = False
                return f'{mm.group(1)}{escape(new)}</w:t>'
            return f"{mm.group(1)}</w:t>"
        p2 = re.sub(r"(<w:t(?: [^>]*)?>)[^<]*</w:t>", sub, p)
        return p2.replace("<w:t>", '<w:t xml:space="preserve">', 1) if first[0] is False else p2
    return re.sub(r"<w:p[ >].*?</w:p>", fix, xml, flags=re.S)


def strip_drawings(xml: str, indexes: set) -> str:
    """Remove the n-th drawings (by docPr order) of a header/footer part, with their mc:AlternateContent wrapper."""
    spans = []
    for i, m in enumerate(re.finditer(r"<wp:docPr ", xml)):
        if i not in indexes:
            continue
        s = m.start()
        a = xml.rfind("<mc:AlternateContent>", 0, s)
        a2 = xml.rfind("</mc:AlternateContent>", 0, s)
        if a > a2 >= -1 and a >= 0:
            e = xml.find("</mc:AlternateContent>", s) + len("</mc:AlternateContent>")
        else:
            a = xml.rfind("<w:drawing>", 0, s)
            e = xml.find("</w:drawing>", s) + len("</w:drawing>")
        spans.append((a, e))
    for a, e in sorted(set(spans), reverse=True):
        xml = xml[:a] + xml[e:]
    return xml


# ----------------------------------------------------------------------------- main entry
@dataclass
class TemplateOptions:
    mapping: list = field(default_factory=list)  # [(find, replace)]
    remove_header_images: list = field(default_factory=list)  # [(part, index)]
    cover_image: str = ""  # new picture for the cover
    cover_rel: str = ""  # rId of the cover picture to replace ("" = first cover image)
    section_from: str = "first"  # final sectPr taken from the template's "first" (cover) or "last" section
    labels: dict = field(default_factory=dict)
    page_offset: int = 0  # displayed page = PDF page - offset
    two_pass: bool = True


def build(template: str, blocks: list, out: str, opt: TemplateOptions | None = None, progress=None) -> dict:
    """blocks: ('h1'|'h2'|'h3', text) ('p', text|runs) ('bul', text) ('table', caption, headers, rows, widths)
    ('fig', path, caption, width_in) ('pagebreak',)."""
    opt = opt or TemplateOptions()
    pages = {}
    info = {}
    for pass_no in (1, 2):
        info = _build_once(template, blocks, out, opt, pages)
        if not opt.two_pass or pass_no == 2:
            break
        if progress:
            progress(50)
        pages = _page_numbers(out, info["anchors"], opt.page_offset)
        if not pages:
            break
    if progress:
        progress(100)
    info["pages_resolved"] = bool(pages)
    return info


def _build_once(template, blocks, out, opt, pages):
    pk = Package(template)
    try:
        doc = pk.read("word/document.xml")
        head, prefix, old, sects, _ = _split(doc)
        fmt = capture_formats(old)
        b = Builder(fmt, pk)
        os.makedirs(pk.p("word/media"), exist_ok=True)
        body = []
        first_h1 = True
        for blk in blocks:
            t = blk[0]
            if t in ("h1", "h2", "h3"):
                lvl = int(t[1])
                body.append(b.heading(lvl, blk[1], page_break=(lvl == 1 and not first_h1)))
                if lvl == 1:
                    first_h1 = False
            elif t == "p":
                body.append(b.para(blk[1]))
            elif t == "bul":
                body.append(b.bullet(blk[1]))
            elif t == "table":
                _, cap, hd, rows, widths = blk
                if cap:
                    body.append(b.caption("Table", cap))
                body.append(b.table(hd, rows, widths))
            elif t == "fig":
                _, path, cap, w = blk
                if path and os.path.exists(path):
                    body.append(b.image(path, w))
                    body.append(b.caption("Figure", cap))
            elif t == "pagebreak":
                body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        idx = b.indexes(pages, opt.labels)
        new_prefix = replace_texts(prefix, opt.mapping)
        sect = (sects[0] if opt.section_from == "first" else sects[-1]) if sects else ""
        new_doc = head + new_prefix + idx + "".join(body) + sect + "</w:body></w:document>"
        rels = pk.read("word/_rels/document.xml.rels")
        # cover picture
        if opt.cover_image and os.path.exists(opt.cover_image):
            rid = opt.cover_rel or largest_image_rel(new_prefix)
            if rid:
                ext = os.path.splitext(opt.cover_image)[1].lower().lstrip(".")
                name = f"fg_cover.{ext}"
                shutil.copy(opt.cover_image, pk.p("word/media/" + name))
                b.media.append(ext)
                rels = re.sub(rf'(<Relationship Id="{rid}"[^>]*Target=")[^"]+(")', rf"\1media/{name}\2", rels)
        rels = rels.replace("</Relationships>", "".join(b.rels_add) + "</Relationships>")
        pk.write("word/document.xml", new_doc)
        # headers / footers: texts + removed images
        rem = {}
        for part, i in opt.remove_header_images:
            rem.setdefault(part, set()).add(int(i))
        for part in _header_footer_parts(pk, rels):
            x = pk.read(part)
            if part in rem:
                x = strip_drawings(x, rem[part])
            x = replace_texts(x, opt.mapping)
            pk.write(part, x)
        # prune relationships / parts / media
        used = set(re.findall(r'r:(?:embed|id|link|pict)="([^"]+)"', new_doc))

        def keep(m):
            s = m.group(0)
            rid = re.search(r'Id="([^"]+)"', s).group(1)
            return s if rid in used or any(f"/{k}" in s or f'"{k}' in s for k in KEEP_REL_TYPES) else ""
        rels = re.sub(r"<Relationship [^>]*/>", keep, rels)
        pk.write("word/_rels/document.xml.rels", rels)
        _prune_parts(pk, rels, b.media)
        _settings_update_fields(pk)
        pk.save(out)
        anchors = {a: ("H", lvl, t) for lvl, t, a in b.toc}
        anchors.update({a: ("F", i, t) for i, (t, a) in enumerate(b.figs, 1)})
        anchors.update({a: ("T", i, t) for i, (t, a) in enumerate(b.tabs, 1)})
        return {"headings": len(b.toc), "figures": len(b.figs), "tables": len(b.tabs), "anchors": anchors,
                "formats": {k: bool(v) for k, v in fmt.items()}}
    finally:
        pk.cleanup()


def _prune_parts(pk: Package, rels: str, media_exts: list):
    ct = pk.read("[Content_Types].xml")
    targets = set(re.findall(r'Target="([^"]+)"', rels))
    wdir = pk.p("word")
    for f in os.listdir(wdir):
        if re.match(r"(header|footer)\d+\.xml$", f) and f not in targets:
            os.remove(os.path.join(wdir, f))
            rp = os.path.join(wdir, "_rels", f + ".rels")
            if os.path.exists(rp):
                os.remove(rp)
            ct = re.sub(rf'<Override PartName="/word/{f}"[^>]*/>', "", ct)
    referenced = set()
    for root, _, files in os.walk(os.path.join(wdir, "_rels")):
        for f in files:
            with open(os.path.join(root, f), encoding="utf8") as fh:
                referenced |= set(re.findall(r'Target="media/([^"]+)"', fh.read()))
    mdir = os.path.join(wdir, "media")
    if os.path.isdir(mdir):
        for f in os.listdir(mdir):
            if f not in referenced:
                os.remove(os.path.join(mdir, f))
    for ext in set(media_exts):
        mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
                "bmp": "image/bmp"}.get(ext, f"image/{ext}")
        if f'Extension="{ext}"' not in ct:
            ct = re.sub(r"(<Types [^>]*>)", rf'\1<Default Extension="{ext}" ContentType="{mime}"/>', ct, count=1)
    pk.write("[Content_Types].xml", ct)


def _settings_update_fields(pk: Package):
    if not pk.exists("word/settings.xml"):
        return
    s = pk.read("word/settings.xml")
    if "<w:updateFields" not in s:
        s = re.sub(r"(<w:settings[^>]*>)", r'\1<w:updateFields w:val="true"/>', s, count=1)
        pk.write("word/settings.xml", s)


# ----------------------------------------------------------------------------- page numbers (two-pass render)
def soffice() -> str | None:
    for c in ("soffice", "libreoffice", r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        p = shutil.which(c) or (c if os.path.exists(c) else None)
        if p:
            return p
    return None


def _page_numbers(docx: str, anchors: dict, offset: int) -> dict:
    exe = soffice()
    if not exe:
        return {}
    tmp = tempfile.mkdtemp(prefix="fgs_pdf_")
    try:
        subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, docx], capture_output=True,
                       timeout=240)
        pdf = os.path.join(tmp, os.path.splitext(os.path.basename(docx))[0] + ".pdf")
        if not os.path.exists(pdf):
            return {}
        pages = _pdf_pages_text(pdf)
        if not pages:
            return {}
        norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
        lines = [[norm(l) for l in p.splitlines()] for p in pages]
        # body starts after the last index page (titles appear there with dotted leaders)
        start = 0
        for i, p in enumerate(pages):
            if re.search(r"\.{5,}\s*\d*", p):
                start = i + 1
        out, cur = {}, start
        for a, (kind, n, t) in anchors.items():
            key = t if kind == "H" else f"{'Figure' if kind == 'F' else 'Table'} {n} {t}"
            rng = range(cur, len(lines)) if kind == "H" else range(start, len(lines))
            for i in rng:
                if any((l.endswith(key) and len(l) <= len(key) + 8) if kind == "H" else l.startswith(key[:40])
                       for l in lines[i]):
                    out[a] = str(i + 1 - offset)
                    if kind == "H":
                        cur = i
                    break
        return out
    except Exception:  # noqa: BLE001 - page numbers are a convenience
        return {}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _pdf_pages_text(pdf: str) -> list:
    if shutil.which("pdftotext"):
        n = 0
        info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", info)
        n = int(m.group(1)) if m else 0
        return [subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), "-layout", pdf, "-"], capture_output=True,
                               text=True).stdout for i in range(1, n + 1)]
    try:
        from pypdf import PdfReader
        return [p.extract_text() or "" for p in PdfReader(pdf).pages]
    except Exception:  # noqa: BLE001
        return []
