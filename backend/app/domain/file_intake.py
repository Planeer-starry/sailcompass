"""Extract bounded text and rows for review in the importing feature."""
import csv
from datetime import date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile

import fitz
from docx import Document
from docx.table import Table
from openpyxl import load_workbook

MAX_UPLOAD = 8 * 1024 * 1024
MAX_TEXT = 24_000
MAX_ROWS = 1_000
MAX_COLUMNS = 64
MAX_SHEETS = 8
FORMATS = {".csv", ".tsv", ".xlsx", ".txt", ".md", ".docx", ".pdf"}


class FileIntakeError(ValueError):
    pass


def _checked_package(data: bytes, expected: str) -> None:
    with ZipFile(BytesIO(data)) as package:
        entries = package.infolist()
        if expected not in package.namelist():
            raise FileIntakeError("文件内容与扩展名不符。")
        if len(entries) > 2_000 or sum(entry.file_size for entry in entries) > 48 * 1024 * 1024:
            raise FileIntakeError("文件解压后过大，请拆分后再导入。")


def _decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        value = raw.decode("utf-16")
    else:
        try:
            value = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            value = raw.decode("gb18030")
    if any(ord(char) < 32 and char not in "\r\n\t\f" for char in value):
        raise FileIntakeError("文件包含非文本内容，请检查格式。")
    return value


def _rows(source) -> list[list[str]]:
    result = []
    for cells in source:
        row = [str(cell).strip() if cell is not None else "" for cell in cells]
        while row and not row[-1]:
            row.pop()
        if not row:
            continue
        if len(result) == MAX_ROWS or len(row) > MAX_COLUMNS:
            raise FileIntakeError("每张表最多支持 1000 行、64 列，请拆分后再导入。")
        if any(len(cell) > MAX_TEXT for cell in row):
            raise FileIntakeError("表格单元格文字过长，请拆分后再导入。")
        result.append(row)
    return result


def _xlsx_cell(cell):
    value = cell.value
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if type(value) is int and cell.number_format and set(cell.number_format) == {"0"}:
        return str(value).zfill(min(len(cell.number_format), 80))
    return value


def _sheets(data: bytes) -> list[dict]:
    _checked_package(data, "xl/workbook.xml")
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)
    try:
        if len(workbook.worksheets) > MAX_SHEETS:
            raise FileIntakeError("最多支持 8 张工作表，请拆分后再导入。")
        result = []
        for sheet in workbook.worksheets:
            # Bound malformed sheet dimensions before openpyxl materializes rows.
            if (sheet.max_row or 0) > MAX_ROWS or (sheet.max_column or 0) > MAX_COLUMNS:
                raise FileIntakeError("每张表最多支持 1000 行、64 列，请拆分后再导入。")
            rows = _rows(
                [_xlsx_cell(cell) for cell in row]
                for row in sheet.iter_rows(max_row=sheet.max_row or MAX_ROWS + 1,
                                            max_col=sheet.max_column or MAX_COLUMNS + 1)
            )
            if rows:
                result.append({"name": sheet.title, "rows": rows})
        return result
    finally:
        workbook.close()


def _word(data: bytes) -> tuple[str, list[dict]]:
    _checked_package(data, "word/document.xml")
    parts, tables = [], []
    for block in Document(BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            if len(tables) == MAX_SHEETS:
                raise FileIntakeError("最多支持 8 张表，请拆分后再导入。")
            rows = _rows([cell.text for cell in row.cells] for row in block.rows)
            if rows:
                tables.append({"name": f"表格 {len(tables) + 1}", "rows": rows})
                parts.extend("\t".join(row) for row in rows)
        elif block.text.strip():
            parts.append(block.text.strip())
    return "\n".join(parts), tables


def _pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise FileIntakeError("文件内容与 PDF 扩展名不符。")
    with fitz.open(stream=data, filetype="pdf") as document:
        if document.needs_pass:
            raise FileIntakeError("PDF 已加密，请解密后再导入。")
        if document.page_count > 40:
            raise FileIntakeError("PDF 最多支持 40 页，请拆分后再导入。")
        return "\n".join(page.get_text() for page in document)


def extract_file(data: bytes, suffix: str) -> dict:
    tables: list[dict] = []
    text = ""
    if suffix == ".xlsx":
        tables = _sheets(data)
    elif suffix in {".csv", ".tsv"}:
        source = _decode(data)
        delimiter = "\t" if suffix == ".tsv" else ","
        if suffix == ".csv":
            try:
                delimiter = csv.Sniffer().sniff(source[:4096], delimiters=",;\t，").delimiter
            except csv.Error:
                pass
        cells = csv.reader(StringIO(source), delimiter=delimiter, strict=True)
        rows = _rows(cells)
        tables = [{"name": "表格", "rows": rows}] if rows else []
    elif suffix == ".docx":
        text, tables = _word(data)
    elif suffix == ".pdf":
        text = _pdf(data)
        if not text.strip():
            raise FileIntakeError("PDF 没有可提取的文字，扫描件可转成图片后使用拍照识别。")
    else:
        text = _decode(data)
    if not text and tables:
        text = "\n\n".join("\n".join("\t".join(row) for row in table["rows"]) for table in tables)
    text = text.strip()
    if not text:
        raise FileIntakeError("文件没有可导入的内容。")
    if sum(len(cell) for table in tables for row in table["rows"] for cell in row) > 400_000:
        raise FileIntakeError("表格文字过多，请拆分后再导入。")
    return {"text": text[:MAX_TEXT], "tables": tables, "truncated": len(text) > MAX_TEXT}
