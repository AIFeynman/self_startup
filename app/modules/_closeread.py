"""精读（Close Reading）：将一篇论文/文章（PDF、网页链接、本地文件或直接粘贴文本）拆分为章节与自然段，
供前端左栏展示原文、右栏逐段展示「中文翻译 + 深度解读 + 适当背景 + 具体例子/类比」。
"""
from __future__ import annotations

import html
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import httpx

MAX_PARAS_PER_SECTION = 24  # 单个章节超过此段数时拆分为 (1/2) 等子节，避免单次 LLM 调用过长

# 学术论文/技术报告的章节标题模式（如 "1. Introduction", "2.1. MiniMax Sparse Attention 2", "Abstract"）
_SEC_HEAD_RE = re.compile(
    r"^(?:"
    r"(\d+(?:\.\d+){0,2})\.?\s+([A-Z][^\n]{2,90})"
    r"|(Abstract|Introduction|Conclusion|Limitations|References|Appendix)"
    r")$"
)
_MD_HEAD_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_PAGE_NUM_RE = re.compile(r"^\s*\d{1,3}\s*$")
_RUNNING_HEAD_RE = re.compile(r"^[A-Z][\w\s:\-–—]{10,80}$")


def normalize_source(src: str) -> str:
    s = (src or "").strip()
    if s.startswith("file://"):
        parsed = urlparse(s)
        return unquote(parsed.path)
    # arXiv / AlphaXiv 链接或编号自动转为 PDF 直链，直接享受完整 PDF 原页精读
    if m := re.search(r"arxiv\.org/(?:abs|html)/(\d{4}\.\d{4,5}(?:v\d+)?)", s, re.I):
        return f"https://arxiv.org/pdf/{m.group(1)}.pdf"
    if m := re.fullmatch(r"(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)", s, re.I):
        return f"https://arxiv.org/pdf/{m.group(1)}.pdf"
    if m := re.search(r"alphaxiv\.org/(?:abs|overview)/(\d{4}\.[\w-]+)", s, re.I):
        return f"https://www.alphaxiv.org/abs/{m.group(1)}.pdf"
    return s


def _strip_html(raw: str, base_url: str = "") -> tuple[str, str]:
    """轻量 HTML 正文提取：取 <title>、保留插图 URL、去掉脚本导航后按块级标签切段。"""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    title = html.unescape(re.sub(r"\s+", " ", title_m.group(1)).strip()) if title_m else ""
    body_m = re.search(r"<article[^>]*>(.*?)</article>", raw, re.I | re.S) or re.search(r"<main[^>]*>(.*?)</main>", raw, re.I | re.S) or re.search(r"<body[^>]*>(.*?)</body>", raw, re.I | re.S)
    body = body_m.group(1) if body_m else raw
    body = re.sub(r"<(script|style|noscript|svg|nav|footer|header|aside)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    # 保留博客插图（转成绝对链接）
    def _img_repl(m):
        tag = m.group(0)
        src_m = re.search(r'\b(?:src|data-src)\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if not src_m:
            return ""
        u = html.unescape(src_m.group(1).strip())
        if not u or u.startswith("data:"):
            return ""
        if base_url:
            u = urljoin(base_url, u)
        alt_m = re.search(r'\balt\s*=\s*["\']([^"\']*)["\']', tag, re.I)
        alt = html.unescape(alt_m.group(1).strip()) if alt_m else ""
        return f"\n\n![{alt}]({u})\n\n"
    body = re.sub(r"<img\b[^>]*>", _img_repl, body, flags=re.I)
    # 标题转成 Markdown # 便于分节
    for lv in range(1, 5):
        body = re.sub(rf"<h{lv}\b[^>]*>(.*?)</h{lv}>", lambda m, n=lv: f"\n\n{'#' * n} {re.sub(r'<[^>]+>', '', m.group(1)).strip()}\n\n", body, flags=re.I | re.S)
    body = re.sub(r"</?(?:p|div|li|blockquote|pre|tr|section|br|figure|figcaption)\b[^>]*>", "\n\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", "", body)
    text = html.unescape(body)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return title, text.strip()


def extract_pdf_text(pdf: Path) -> tuple[str, str]:
    """用 pdftotext 提取 PDF 文本，返回 (title, full_text)。"""
    title = ""
    try:
        import pypdf  # noqa: PLC0415
        r = pypdf.PdfReader(str(pdf))
        title = str((r.metadata or {}).get("/Title") or "").strip()
    except Exception:  # noqa: BLE001
        pass
    out = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
        capture_output=True,
        timeout=300,
        check=False,
    ).stdout.decode("utf-8", errors="replace")
    return title, out


def pdf_page_count(pdf: Path) -> int:
    """获取 PDF 总页数（优先 pdfinfo，回退 pypdf）。"""
    try:
        out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, timeout=15, check=False).stdout.decode("utf-8", errors="replace")
        if m := re.search(r"^Pages:\s*(\d+)", out, re.M):
            return int(m.group(1))
    except Exception:  # noqa: BLE001
        pass
    try:
        import pypdf  # noqa: PLC0415
        return len(pypdf.PdfReader(str(pdf)).pages)
    except Exception:  # noqa: BLE001
        return 0


def render_pdf_page(pdf: Path, page_num: int, cache_dir: Path, dpi: int = 200) -> Path:
    """按需将 PDF 第 page_num 页（1-based）渲染为高清晰 PNG 并缓存到磁盘。"""
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_png = cache_dir / f"p{page_num}_{dpi}.png"
    if out_png.is_file() and out_png.stat().st_size > 0:
        return out_png
    prefix = cache_dir / f"p{page_num}_{dpi}"
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-f", str(page_num), "-l", str(page_num), "-singlefile", str(pdf), str(prefix)],
        capture_output=True,
        timeout=60,
        check=True,
    )
    if not out_png.is_file():
        raise RuntimeError(f"渲染 PDF 第 {page_num} 页失败")
    return out_png


def _norm_tok(s: str) -> str:
    return re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", s).lower()


def _page_words_bbox(pdf: Path, page_num: int) -> tuple[float, list[tuple[str, float, float]]]:
    """用 pdftotext -bbox 提取单页所有词的 (norm_word, yMin, yMax) 与页面高度。"""
    out = subprocess.run(
        ["pdftotext", "-bbox", "-f", str(page_num), "-l", str(page_num), str(pdf), "-"],
        capture_output=True,
        timeout=30,
        check=False,
    ).stdout.decode("utf-8", errors="replace")
    h_m = re.search(r'<page[^>]*height="([\d.]+)"', out)
    height = float(h_m.group(1)) if h_m else 842.0
    words: list[tuple[str, float, float]] = []
    for m in re.finditer(r'<word[^>]*yMin="([\d.]+)"[^>]*yMax="([\d.]+)"[^>]*>(.*?)</word>', out):
        w = _norm_tok(html.unescape(m.group(3)))
        if w:
            words.append((w, float(m.group(1)), float(m.group(2))))
    return height, words


def locate_paragraphs_on_pdf(pdf: Path, paragraphs: list[dict]) -> list[dict]:
    """为每个带 page 的段落计算其在 PDF 该页上的精确纵向区间 bbox: {top, bottom}（0~1 归一化）。"""
    pages_needed = sorted({int(p["page"]) for p in paragraphs if p.get("page")})
    cache: dict[int, tuple[float, list[tuple[str, float, float]]]] = {}
    for pno in pages_needed:
        try:
            cache[pno] = _page_words_bbox(pdf, pno)
        except Exception:  # noqa: BLE001
            cache[pno] = (842.0, [])

    out = []
    for p in paragraphs:
        item = dict(p)
        pno = int(item.get("page") or 0)
        if pno and pno in cache and cache[pno][1]:
            height, words = cache[pno]
            ptoks = [_norm_tok(t) for t in re.split(r"\s+", item.get("text") or "") if _norm_tok(t)]
            if len(ptoks) >= 3:
                wlist = [w[0] for w in words]
                n = len(wlist)
                # 匹配开头 4 词定位起行
                head_len = min(4, len(ptoks))
                start_i = None
                for i in range(n - head_len + 1):
                    if wlist[i:i + head_len] == ptoks[:head_len]:
                        start_i = i
                        break
                if start_i is None and len(ptoks) >= 2:
                    for i in range(n - 1):
                        if wlist[i] == ptoks[0] and wlist[i + 1] == ptoks[1]:
                            start_i = i
                            break
                if start_i is not None:
                    # 在 start_i 之后匹配结尾 3 词定位末行
                    tail_len = min(3, len(ptoks))
                    tail = ptoks[-tail_len:]
                    end_i = min(n - 1, start_i + len(ptoks))
                    for j in range(start_i + 1, min(n - tail_len + 1, start_i + len(ptoks) + 40)):
                        if wlist[j:j + tail_len] == tail:
                            end_i = j + tail_len - 1
                            break
                    y_min = min(words[k][1] for k in range(start_i, end_i + 1))
                    y_max = max(words[k][2] for k in range(start_i, end_i + 1))
                    item["bbox"] = {
                        "top": round(max(0.0, (y_min - 3.0) / height), 4),
                        "bottom": round(min(1.0, (y_max + 4.0) / height), 4),
                    }
        out.append(item)
    return out


def fetch_content(source: str, text: str, dest: Path) -> tuple[str, str, str]:
    """获取原文内容，返回 (source_type, detected_title, raw_text)。"""
    dest.mkdir(parents=True, exist_ok=True)
    if text and text.strip():
        raw = text.strip()
        (dest / "source.txt").write_text(raw, "utf-8")
        first_line = raw.splitlines()[0].lstrip("#").strip()[:100]
        return "text", first_line, raw

    src = normalize_source(source)
    p = Path(src).expanduser()
    if p.is_file():
        data = p.read_bytes()
        if data[:5] == b"%PDF-" or p.suffix.lower() == ".pdf":
            pdf_path = dest / "source.pdf"
            pdf_path.write_bytes(data)
            title, raw = extract_pdf_text(pdf_path)
            return "pdf", title or p.stem, raw
        raw = data.decode("utf-8", errors="replace")
        (dest / "source.txt").write_text(raw, "utf-8")
        first_line = next((ln.lstrip("#").strip() for ln in raw.splitlines() if ln.strip()), p.stem)[:100]
        return "text", first_line, raw

    if re.match(r"^https?://", src, re.I):
        with httpx.Client(
            timeout=httpx.Timeout(90.0, connect=15.0),
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (self-startup closeread)"},
        ) as c:
            r = c.get(src)
            r.raise_for_status()
            ctype = (r.headers.get("content-type") or "").lower()
            if r.content[:5] == b"%PDF-" or "application/pdf" in ctype or src.lower().split("?")[0].endswith(".pdf"):
                pdf_path = dest / "source.pdf"
                pdf_path.write_bytes(r.content)
                title, raw = extract_pdf_text(pdf_path)
                return "pdf", title or Path(urlparse(src).path).stem or src[:60], raw
            title, raw = _strip_html(r.text, base_url=str(r.url))
            (dest / "source.txt").write_text(raw, "utf-8")
            return "url", title or src[:60], raw

    raise ValueError("请提供有效的文章链接、本地文件路径（PDF/TXT/MD）或直接粘贴文章正文")


def _clean_pdf_pages_with_num(raw: str) -> list[tuple[int, str]]:
    """清理 PDF 页眉、页码、连字符断词，保留每页 1-based 页码。"""
    pages = raw.split("\f")
    first_lines: dict[str, int] = {}
    for pg in pages:
        lns = [ln.strip() for ln in pg.splitlines() if ln.strip()]
        if lns:
            first_lines[lns[0]] = first_lines.get(lns[0], 0) + 1
    running_headers = {ln for ln, cnt in first_lines.items() if cnt >= 3 and len(ln) < 100}

    cleaned: list[tuple[int, str]] = []
    for pno, pg in enumerate(pages, 1):
        out_lines: list[str] = []
        for ln in pg.splitlines():
            s = ln.strip()
            if not s:
                out_lines.append("")
                continue
            if s in running_headers or _PAGE_NUM_RE.match(s):
                continue
            out_lines.append(s)
        text = "\n".join(out_lines)
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text).replace("\ufffd", "")
        if text.strip():
            cleaned.append((pno, text))
    return cleaned


def _reflow_paragraphs(block: str) -> list[str]:
    """把一段块级文本切分成自然段，过滤过短的噪声碎片。"""
    paras: list[str] = []
    for chunk in re.split(r"\n\s*\n", block):
        lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
        if not lines:
            continue
        merged = " ".join(lines)
        merged = re.sub(r"\s{2,}", " ", merged).strip()
        if len(merged) < 25:
            continue
        paras.append(merged)
    return paras


def parse_sections(raw: str, source_type: str = "text") -> list[dict]:
    """将原文切分为结构化章节列表：[{idx, title, paragraphs: [{idx, text, page?}]}]"""
    raw_sections: list[tuple[str, list[dict]]] = []
    cur_title = "正文 / 摘要"
    cur_chunks: list[tuple[int | None, list[str]]] = []

    def flush():
        nonlocal cur_chunks
        paras: list[dict] = []
        for pno, lines in cur_chunks:
            for ptxt in _reflow_paragraphs("\n".join(lines)):
                item = {"text": ptxt}
                if pno is not None:
                    item["page"] = pno
                paras.append(item)
        if paras:
            raw_sections.append((cur_title, paras))
        cur_chunks = []

    if source_type == "pdf":
        for pno, pg_text in _clean_pdf_pages_with_num(raw):
            buf: list[str] = []
            stop_all = False
            for ln in pg_text.splitlines():
                s = ln.strip()
                if not s:
                    buf.append("")
                    continue
                sec_m = _SEC_HEAD_RE.match(s)
                if sec_m and len(s) <= 95 and not s.endswith(".") and "...." not in s and ". . ." not in s:
                    if buf:
                        cur_chunks.append((pno, buf))
                        buf = []
                    if re.match(r"^(References|Appendix)\b", s, re.I):
                        flush()
                        stop_all = True
                        break
                    flush()
                    cur_title = s
                    continue
                buf.append(s)
            if buf:
                cur_chunks.append((pno, buf))
            if stop_all:
                break
        flush()
    else:
        text = raw.replace("\r\n", "\n")
        buf = []
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                buf.append("")
                continue
            md_m = _MD_HEAD_RE.match(s)
            if md_m:
                if buf:
                    cur_chunks.append((None, buf))
                    buf = []
                flush()
                cur_title = md_m.group(2).strip()[:90]
                continue
            buf.append(s)
        if buf:
            cur_chunks.append((None, buf))
        flush()

    if not raw_sections:
        paras = [{"text": p} for p in _reflow_paragraphs(raw)]
        if not paras and raw.strip():
            paras = [{"text": raw.strip()}]
        raw_sections = [("全文", paras)]

    sections: list[dict] = []
    for title, paras in raw_sections:
        if len(paras) <= MAX_PARAS_PER_SECTION:
            sections.append({
                "idx": len(sections),
                "title": title,
                "paragraphs": [{"idx": i, **p} for i, p in enumerate(paras)],
            })
        else:
            parts = [paras[i:i + MAX_PARAS_PER_SECTION] for i in range(0, len(paras), MAX_PARAS_PER_SECTION)]
            for k, part in enumerate(parts, 1):
                sections.append({
                    "idx": len(sections),
                    "title": f"{title} ({k}/{len(parts)})",
                    "paragraphs": [{"idx": i, **p} for i, p in enumerate(part)],
                })
    return sections


def parse_pdf_blocks(pdf: Path) -> list[dict]:
    """用 pdftotext -bbox-layout 按 PDF 真实版面块精确拆出每个自然段及精确 bbox。"""
    xml_bytes = subprocess.run(
        ["pdftotext", "-bbox-layout", str(pdf), "-"],
        capture_output=True,
        timeout=180,
        check=True,
    ).stdout
    xml_bytes = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", xml_bytes)
    root = ET.fromstring(xml_bytes)
    ns = {"x": "http://www.w3.org/1999/xhtml"}
    pages_el = root.findall(".//x:page", ns)

    # 先扫一遍识别高频页眉（前 9% 高度且出现 >= 3 页）
    header_counts: dict[str, int] = {}
    parsed_pages: list[tuple[int, float, float, list[dict]]] = []
    for pno, pg in enumerate(pages_el, 1):
        pw = float(pg.attrib.get("width", 595.0))
        ph = float(pg.attrib.get("height", 842.0))
        blks = []
        for blk in pg.findall(".//x:block", ns):
            x0, y0 = float(blk.attrib["xMin"]), float(blk.attrib["yMin"])
            x1, y1 = float(blk.attrib["xMax"]), float(blk.attrib["yMax"])
            lines_txt = []
            for ln in blk.findall("./x:line", ns):
                wtxt = " ".join((w.text or "") for w in ln.findall("./x:word", ns)).strip()
                if wtxt:
                    lines_txt.append(wtxt)
            if not lines_txt:
                continue
            # 合并软换行并修复断词连字符
            merged = lines_txt[0]
            for nxt in lines_txt[1:]:
                if merged.endswith("-") and nxt and nxt[0].islower():
                    merged = merged[:-1] + nxt
                else:
                    merged += " " + nxt
            merged = re.sub(r"\s{2,}", " ", merged).replace("\ufffd", "").strip()
            if not merged:
                continue
            if y0 < ph * 0.09 and len(merged) < 110:
                header_counts[merged] = header_counts.get(merged, 0) + 1
            blks.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "text": merged})
        parsed_pages.append((pno, pw, ph, blks))

    running_headers = {t for t, c in header_counts.items() if c >= 3}

    raw_sections: list[tuple[str, list[dict]]] = []
    cur_title = "Abstract（摘要）"
    cur_paras: list[dict] = []

    def flush():
        nonlocal cur_paras
        if cur_paras:
            raw_sections.append((cur_title, cur_paras))
            cur_paras = []

    stop_all = False
    for pno, pw, ph, blks in parsed_pages:
        if stop_all:
            break
        # 跳过纯目录页（Contents）
        if pno <= 4 and any(b["text"] == "Contents" and b["y0"] < ph * 0.22 for b in blks):
            continue
        for b in blks:
            txt = b["text"]
            w_ratio = (b["x1"] - b["x0"]) / pw
            # 跳过页眉、页码、脚注版权
            if txt in running_headers or (b["y0"] < ph * 0.085 and len(txt) < 100):
                continue
            if b["y0"] > ph * 0.90 and (len(txt) <= 6 or txt.startswith("©") or re.match(r"^\d+\s", txt)):
                continue
            # 检测章节标题
            if (
                _SEC_HEAD_RE.match(txt)
                and len(txt) <= 95
                and not txt.endswith(".")
                and "...." not in txt
                and ". . ." not in txt
                and not re.match(r"^\d+\s+(Experts|GPUs|layers|tokens)\b", txt, re.I)
            ):
                if re.match(r"^(References|Appendix)\b", txt, re.I):
                    flush()
                    stop_all = True
                    break
                flush()
                cur_title = txt
                continue
            # 过滤图表内部零散 OCR 文字（窄块且短）及图表标题 / 脚注
            if len(txt) < 75:
                continue
            if w_ratio < 0.52 and len(txt) < 180:
                continue
            if re.match(r"^(Figure|Table)\s+\d+\s*\|", txt):
                continue
            if b["y0"] > ph * 0.84 and re.match(r"^\d+[A-Z]", txt):  # 脚注如 "1Please send..."
                continue
            cur_paras.append({
                "text": txt,
                "page": pno,
                "bbox": {
                    "top": round(max(0.0, (b["y0"] - 3.0) / ph), 4),
                    "bottom": round(min(1.0, (b["y1"] + 3.0) / ph), 4),
                },
            })
    flush()

    sections: list[dict] = []
    for title, paras in raw_sections:
        if len(paras) <= MAX_PARAS_PER_SECTION:
            sections.append({
                "idx": len(sections),
                "title": title,
                "paragraphs": [{"idx": i, **p} for i, p in enumerate(paras)],
            })
        else:
            parts = [paras[i:i + MAX_PARAS_PER_SECTION] for i in range(0, len(paras), MAX_PARAS_PER_SECTION)]
            for k, part in enumerate(parts, 1):
                sections.append({
                    "idx": len(sections),
                    "title": f"{title} ({k}/{len(parts)})",
                    "paragraphs": [{"idx": i, **p} for i, p in enumerate(part)],
                })
    return sections


def prereqs_prompt(doc_title: str, sections: list[dict], doc_summary: str = "") -> str:
    """构造「按章节顺序整理的深度前置知识与背景脉络」Prompt，要求返回严格 JSON。"""
    outline_lines = []
    for s in sections[:45]:
        sample = " ".join(p.get("text", "")[:220] for p in (s.get("paragraphs") or [])[:2])
        pgs = sorted({int(p["page"]) for p in (s.get("paragraphs") or []) if p.get("page")})
        pg_tag = f" (p.{pgs[0]}-{pgs[-1]})" if len(pgs) > 1 else (f" (p.{pgs[0]})" if pgs else "")
        outline_lines.append(f"[sec_idx={s['idx']}] {s['title']}{pg_tag}\n  摘录：{sample[:360]}")
    outline = "\n\n".join(outline_lines)
    ctx_line = f"文章导读：{doc_summary}\n" if doc_summary else ""
    return f"""你是一位一线大模型与系统架构导师。读者即将精读下面这篇文章，但文章涉及大量前置概念、相关工作与软硬件背景，直接读正文容易卡壳。
请你**按文章的章节顺序**，系统、非常详细地整理一份「前置知识与背景脉络」，让读者先打通背景再顺畅精读全文。

文章标题：{doc_title}
{ctx_line}
写作要求（极其重要）：
1. **按章节大类组织**（如第 1-2 章架构、第 3 章系统与推理、第 4-5 章预/中训、第 6 章后训练 RL/蒸馏等），每个大类给出对应的 `sec_idx`（方便前端一键跳到正文该章）。
2. **每个前置知识点必须非常详细、可自洽读懂**，必须给出**真实公式、具体做法步骤、手算数值例子**，严禁泛泛而谈：
   - `name`：知识点名称（中英文对照，如「MHA → GQA → MQA → MSA2 与算术强度」）
   - `what`：**核心原理与数学公式**——写出核心公式（支持 LaTeX `$...$` 与 `$$...$$`），逐一解释公式中每个符号的含义和物理意义；
   - `mechanism`：**具体做法与完整流程（Step-by-step）**——分步骤讲清楚输入是什么、中间怎么算/怎么搬数据、输出给谁，把工程实现细节讲明白；
   - `example`：**具体数值例子 / 手算算例**——代入真实数字（如维度、字节数、块大小、硬件带宽、分数变化）完整算一遍，或举一个极度贴切的工程场景例子，让读者立刻有直觉；
   - `pain_and_how`：**痛点、相关工作演进 & 本文怎么改**——讲清原有/竞品做法具体卡在哪里、本文做了什么关键改动、对模型效果和效率的取舍是什么，并标注正文对应页码/公式号。

只输出一个 ```json 代码块，格式严格如下：
```json
{{
  "overview": "2-3句总览：读懂这篇文章需要抓住哪几条核心技术主线",
  "chapters": [
    {{
      "chapter": "第 2 章 · 模型架构前置（MSA2 / 多模态 / Muon / QAT）",
      "sec_idx": 3,
      "pages": "p.4–11",
      "concepts": [
        {{
          "name": "...",
          "what": "...",
          "mechanism": "...",
          "example": "...",
          "pain_and_how": "..."
        }}
      ]
    }}
  ]
}}
```

以下是文章的章节结构与各节摘录：

{outline}
"""


def section_prompt(doc_title: str, sec_title: str, paragraphs: list[dict], doc_summary: str = "") -> str:
    """构造单节逐段精读的 Prompt：强调细节拆解而非高层总结。"""
    para_lines = "\n\n".join(f"[P{p['idx']}] {p['text']}" for p in paragraphs)
    ctx_line = f"文章导读：{doc_summary}\n" if doc_summary else ""
    return f"""你是一位一线大模型与系统架构专家，正在带读者**逐段精读**下面这一节。

文章标题：{doc_title}
{ctx_line}当前章节：{sec_title}

请对下面编号为 [P0], [P1], ... 的**每一个段落**逐一给出两项内容（不要合并段落，不要遗漏任何编号）：
1. `translation`（中文翻译）：忠实、流畅、准确的中文翻译，关键英文术语可在括号中保留原文。
2. `explanation`（深度解读 —— **按需给出，简单的段落留空 `""`，核心段落讲清来龙去脉、痛点、相关工作与为什么！**）：
   - **简单/过渡/一看就懂的段落**：直接填 `""`（空字符串，前端将只展示译文，绝不为了凑字数写废话或重复翻译）。
   - **绝对禁止**空洞的元评论或高层总结（如“这是本篇最核心的创新段落”“本段提出了四个创新”“作者通过协同设计提升了效率”）。
   - **核心技术段落（公式、算法框架、系统架构、关键流程、工程取舍）** 必须下钻细节，围绕以下几点自然展开（不生硬套模板）：
     - **痛点与来龙去脉**：常规方案/上一代方案在这一步具体卡在哪里？为什么不能直接用现有做法？
     - **相关工作对比**：和文中提到或领域内的相关工作（如 MQA/MLA、VO-RoPE、Polar Express、DeepSeek/GRPO、FlashAttention 等）相比，继承了什么、改掉了什么、具体失效机理在哪？
     - **为什么这样设计（机制/公式/流程拆解）**：把公式每个符号、维度/字节数/计算量账、模块数据流讲透，说明**为什么选这个方案/数值，改大改小会坏在哪**，在抽象处顺手给一个具体算例或贴切类比。

只输出一个 ```json 代码块，格式严格如下：
```json
{{
  "paragraphs": [
    {{
      "idx": 0,
      "translation": "...",
      "explanation": "..."
    }}
  ]
}}
```

以下是本节原文段落：

{para_lines}
"""
