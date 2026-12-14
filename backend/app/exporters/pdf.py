"""出海罗盘 · PDF 导出（PyMuPDF 内置简体中文字体，不依赖系统字体文件）"""
import re
import time

import fitz

PDF_MIME = "application/pdf"
PAGE_W, PAGE_H = 595, 842
LEFT, RIGHT, TOP, BOTTOM = 50, 545, 52, 800
TITLE_COLOR = (0.12, 0.23, 0.54)
TEXT_COLOR = (0.12, 0.16, 0.23)
MUTED_COLOR = (0.39, 0.45, 0.55)
DEMO_COLOR = (0.71, 0.33, 0.04)   # 示例方案标注 · 琥珀


def _safe_filename(product: str) -> str:
    cleaned = "".join(c for c in str(product or "") if c not in '\\/:*?"<>|').strip()
    return cleaned[:24] or "report"


class _Writer:
    def __init__(self, *, embed_cjk=False):
        self.doc = fitz.open()
        # 使用 PyMuPDF 自带的单字体、同一套字宽。不要把系统的多字重 TTC 整包嵌入。
        self.font = fitz.Font("china-s") if embed_cjk else None
        self.fontname = "sail-cjk" if embed_cjk else "china-s"
        self._new_page()

    def _new_page(self):
        self.page = self.doc.new_page(width=PAGE_W, height=PAGE_H)
        if self.font is not None:
            self.page.insert_font(fontname=self.fontname, fontbuffer=self.font.buffer)
        self.y = TOP

    def text(self, text, size=10.5, color=TEXT_COLOR, gap=5, indent=0):
        text = (text or "").rstrip()
        if not text:
            self.y += gap
            return
        if self.y + size * 1.6 > BOTTOM:
            self._new_page()
        rect = fitz.Rect(LEFT + indent, self.y, RIGHT, BOTTOM)
        try:
            rc = self.page.insert_textbox(rect, text, fontsize=size, fontname=self.fontname, color=color)
        except ValueError:
            rc = -1
        if rc < 0:
            self._new_page()
            rect = fitz.Rect(LEFT + indent, self.y, RIGHT, BOTTOM)
            try:
                rc = self.page.insert_textbox(rect, text, fontsize=size, fontname=self.fontname, color=color)
            except ValueError:
                rc = -1
            if rc < 0:
                # 单块超过整页：拆行/切块逐次写入，避免导出直接失败
                parts = text.splitlines() or [text]
                if len(parts) == 1:
                    parts = [text[i:i + 200] for i in range(0, len(text), 200)]
                for part in parts:
                    self.text(part, size=size, color=color, gap=gap, indent=indent)
                return
        used = (BOTTOM - rect.y0) - max(rc, 0)
        self.y += max(used, size * 1.5) + gap

    def markdown(self, content):
        for raw in (content or "").splitlines():
            line = raw.rstrip()
            if not line.strip():
                self.y += 5
                continue
            if line.startswith("### "):
                self.text(line[4:], size=11.5, color=TITLE_COLOR, gap=4)
            elif line.startswith("## "):
                self.text(line[3:], size=13, color=TITLE_COLOR, gap=5)
            elif line.startswith("# "):
                self.text(line[2:], size=16, color=TITLE_COLOR, gap=8)
            elif line.startswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    continue
                self.text("  |  ".join(cells), size=9.5, gap=3)
            elif line.lstrip().startswith(("- ", "* ")):
                self.text("• " + line.lstrip()[2:], size=10.5, gap=3, indent=10)
            else:
                self.text(line, size=10.5, gap=4)

    def rich_text(self, text, size=10.5, color=TEXT_COLOR, gap=4, indent=0):
        """用 PDF 填充 + 细描边强调同一份可选中文字；中英文混排时按嵌入字体字宽折行。"""
        segments = []
        for index, part in enumerate(re.split(r"\*\*([^*]+)\*\*", (text or "").rstrip())):
            if part:
                segments.append((part, index % 2 == 1))
        if not segments:
            self.y += gap
            return

        x_start = LEFT + indent
        line_height = size * 1.5
        if self.y + line_height > BOTTOM:
            self._new_page()
        x = x_start
        baseline = self.y + size
        buffer = ""
        buffer_bold = False

        def flush():
            nonlocal x, buffer
            if not buffer:
                return
            self.page.insert_text(
                fitz.Point(x, baseline), buffer, fontsize=size, fontname=self.fontname,
                color=color, fill=color, render_mode=2 if buffer_bold else 0, border_width=0.035,
            )
            x += self.font.text_length(buffer, fontsize=size)
            buffer = ""

        for seg_text, seg_bold in segments:
            for char in seg_text:
                if buffer and seg_bold != buffer_bold:
                    flush()
                if x + self.font.text_length(buffer + char, fontsize=size) > RIGHT:
                    flush()
                    self.y += line_height
                    if self.y + line_height > BOTTOM:
                        self._new_page()
                    baseline = self.y + size
                    x = x_start
                buffer += char
                buffer_bold = seg_bold
        flush()
        self.y += line_height + gap

    def rich_markdown(self, content):
        """品牌方案 Markdown：标题/列表/表格/换行；行内 **加粗** 走 rich_text；HTML 行整行忽略"""
        for raw in (content or "").splitlines():
            stripped = raw.rstrip().strip()
            if not stripped:
                self.y += 5
                continue
            if stripped.startswith("<"):
                continue  # 原始 HTML（含 <img> 远程图片标签）整行忽略，绝不访问网络
            heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
            if heading:
                level = len(heading.group(1))
                size = 16 if level == 1 else (13 if level == 2 else 11.5)
                self.text(heading.group(2).replace("**", ""), size=size, color=TITLE_COLOR, gap=5)
                continue
            if stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    continue
                self.rich_text("  |  ".join(cells), size=9.5, gap=3)
                continue
            bullet = re.match(r"^[-*]\s+(.*)$", stripped)
            if bullet:
                self.rich_text("• " + bullet.group(1), size=10.5, gap=3, indent=10)
                continue
            numbered = re.match(r"^\d+[.、]\s+(.*)$", stripped)
            if numbered:
                self.rich_text(numbered.group(1), size=10.5, gap=3, indent=10)
                continue
            self.rich_text(stripped, size=10.5, gap=4)

    def save(self):
        """内嵌字体优先子集化。即使子集化失败，也只保留一份压缩的内置字体。"""
        try:
            if self.font is not None:
                try:
                    self.doc.subset_fonts()
                except Exception:
                    # 字体子集化是可选优化，不能因缺少可选依赖阻断交付。
                    pass
            return self.doc.tobytes(garbage=4, clean=True, deflate=True, deflate_fonts=True)
        finally:
            self.doc.close()


def build_report_pdf(result, info, sections=None) -> bytes:
    writer = _Writer()
    created = info.get("created") or time.time()
    product = str(info.get("product") or "").strip() or "未命名产品"
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(created))
    writer.text("出海罗盘 · 出海诊断报告", size=18, color=TITLE_COLOR, gap=4)
    writer.text("%s · %s · 信风队 Tradewind" % (product, stamp), size=9.5, color=MUTED_COLOR, gap=12)

    selected = set(sections or ["insight", "listing", "compliance", "quality"])
    added = 0
    # M24a：product 节渲染在报告最前（不编号），内容缺失自动跳过
    if "product" in selected and result.get("product"):
        writer.text("产品分析", size=14, color=TITLE_COLOR, gap=6)
        writer.markdown(result.get("product"))
        added += 1
    if "insight" in selected and result.get("insight"):
        writer.text("一、市场洞察", size=14, color=TITLE_COLOR, gap=6)
        writer.markdown(result.get("insight"))
        added += 1
    if "listing" in selected and result.get("listing"):
        writer.text("二、上架文案（中文）", size=14, color=TITLE_COLOR, gap=6)
        writer.markdown(result.get("listing"))
        added += 1
    comp = result.get("compliance")
    if "compliance" in selected and comp:
        writer.text("三、合规体检", size=14, color=TITLE_COLOR, gap=6)
        if isinstance(comp, list):
            for row in comp:
                writer.text("%s｜%s｜%s" % (row.get("item", ""), row.get("risk_level", ""), row.get("action", "")), size=10, gap=2)
                if row.get("basis"):
                    writer.text("依据：" + str(row.get("basis")), size=9.5, gap=1, indent=10)
                if row.get("need_verify"):
                    writer.text("需人工核实：" + str(row.get("need_verify")), size=9.5, gap=3, indent=10)
        else:
            writer.markdown(str(comp))
        added += 1
    if "quality" in selected and result.get("quality"):
        writer.text("四、交叉质检", size=14, color=TITLE_COLOR, gap=6)
        writer.markdown(result.get("quality"))
        added += 1
    if "translate" in selected and result.get("translate"):
        writer.text("多语翻译", size=14, color=TITLE_COLOR, gap=6)
        writer.markdown(result.get("translate"))
        added += 1
    if not added:
        raise ValueError("所选部分还没有生成结果")
    return writer.save()

def build_plan_pdf(plan_markdown: str, product: str, demo: bool = False) -> bytes:
    """品牌方案：本机生成可检索的 Unicode 文本，演示稿在标题下标注「示例方案」。"""
    writer = _Writer(embed_cjk=True)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    writer.text("品牌运营方案", size=18, color=TITLE_COLOR, gap=4)
    writer.text(" · ".join(filter(None, [str(product or "").strip(), stamp, "信风队 Tradewind"])),
                size=9.5, color=MUTED_COLOR, gap=12)
    if demo:
        writer.text("示例方案", size=12, color=DEMO_COLOR, gap=8)
    writer.rich_markdown(plan_markdown)
    return writer.save()
