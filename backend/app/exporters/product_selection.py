"""SailCompass selection exports from the same evidence used in the workbench."""
from datetime import date
from io import BytesIO

import fitz
from docx import Document
from docx.shared import Inches
from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw

from .docx import _add_footer, _add_heading, _init_styles, _style_run
from .pdf import BOTTOM, LEFT, RIGHT, TITLE_COLOR, _Writer


TITLE = 'SailCompass 智能选品分析报告'
MARKS = {'search_interest': '搜索热度', 'market_signal': '市场需求指数', 'observed_sales': '自有成交（件）'}
METRICS = {'demand': '需求表现', 'competition': '样本竞争', 'profit': '利润空间', 'trend': '数据趋势', 'coverage': '数据覆盖'}
TRENDS = {'up': '上升', 'stable': '稳定', 'down': '下降', 'unknown': '待补充'}
MIME = {'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}


def _sections(item, weights, advice):
    def display(value):
        return str(value) if value is not None else '待补充'

    price = item['price']
    economics = item['economics']
    prices = f"{price['currency']} {price['low']}–{price['high']} · {price['day']}" if price else '待补充同口径报价'
    margin = f"{item['margin']}% · 售价 {economics['sale_price']}、单位成本 {economics['unit_cost']} {economics['currency']}" if economics else '待补充实际售价与单位成本'
    sources = [f"{MARKS[s['kind']]} · {s['source']} · {s['from']} 至 {s['to']} · {s['method']}"
               + (f" · {s['source_url']}" if s['source_url'] else '') for s in item['series']]
    return [
        ('一、市场概况', [f"商品方向 {item['product']} · {item['market']} / {item['platform']}",
                         f"类目 {item['category'] or '待补充'} · 关键词 {item['keyword'] or '待补充'} · 观测截至 {item['observed_at']}"]),
        ('二、目标商品需求', [f"市场需求观测指数 {display(item['demand'])}", '需求指数采用来源标注的 0–100 口径。']),
        ('三、市场与成交趋势', [f"主要观测序列趋势 {TRENDS[item['trend']]}", '各来源按独立口径展示。']),
        ('四、竞争与综合评分', [f"样本内可比商品数 {display(item['competitors'])}", f"综合分 {display(item['score'])} · 数据覆盖 {item['coverage']}%",
                               *[f"{label} {display(item['scores'][key])} · 权重 {weights[key]}%" for key, label in METRICS.items()]]),
        ('五、价格和利润空间', [prices, margin]),
        ('六、潜在风险', ['先核对商品覆盖、渠道、统计日期和单位成本的可比性。']),
        ('七、选品方向', ['将需求连续、竞争与报价有可比依据的商品优先加入复查。']),
        ('八、运营建议', [f"AI 建议 · {advice['generated_at']}", advice['text']] if advice else
         ['将候选加入竞品工作台，核对规格和卖点后以小批量订单验证。建议来自工作台规则。']),
        ('九、数据来源和限制', [*sources, '来源及口径由导入者填写。自有成交只覆盖当前账号 SKU，搜索热度表示相对关注度。']),
    ]


def _chart(series):
    points = series['points']
    if len(points) < 2:
        return None
    image = Image.new('RGB', (924, 240), '#F3F8FC')
    draw = ImageDraw.Draw(image)
    start, end = date.fromisoformat(points[0]['day']), date.fromisoformat(points[-1]['day'])
    maximum = max(1, max(p['value'] for p in points)) if series['kind'] == 'observed_sales' else 100
    for tick in range(5):
        y = 194 - tick * 42
        draw.line((60, y, 900, y), fill='#DCEAF1', width=2)
        draw.text((10, y - 5), f'{maximum * tick / 4:g}', fill='#173B55')
    plot = [(60 + 840 * (date.fromisoformat(p['day']) - start).days / (end - start).days,
             194 - 168 * p['value'] / maximum) for p in points]
    for index, (x, y) in enumerate(plot):
        if index and (date.fromisoformat(points[index]['day']) - date.fromisoformat(points[index - 1]['day'])).days == 1:
            draw.line([plot[index - 1], (x, y)], fill='#358FBF', width=4)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill='#358FBF')
    draw.text((60, 209), start.isoformat(), fill='#173B55')
    draw.text((820, 209), end.isoformat(), fill='#173B55')
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def _sheet_style(sheet, widths):
    sheet.freeze_panes = 'A2'
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='173B55')
        cell.font = Font(color='FFFFFF', bold=True)
    for row in sheet.rows:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = 's'


def _spreadsheet(item, sections):
    book = Workbook()
    sheet = book.active
    sheet.title = '选品报告'
    sheet.append(['SailCompass', item['product']])
    for title, lines in sections:
        for line in lines:
            sheet.append([title, line])
    _sheet_style(sheet, (27, 120))
    for index, series in enumerate(item['series'], start=1):
        observations = book.create_sheet(f'观测 {index}')
        observations.append(['日期', MARKS[series['kind']], '距首个观测（天）'])
        start = date.fromisoformat(series['from'])
        for point in series['points']:
            observations.append([point['day'], point['value'], (date.fromisoformat(point['day']) - start).days])
        if observations.max_row > 2:
            chart = ScatterChart()
            chart.title = MARKS[series['kind']]
            chart.x_axis.title = '距首个观测（天）'
            rows = dict(min_row=2, max_row=observations.max_row)
            data = Series(Reference(observations, min_col=2, **rows), Reference(observations, min_col=3, **rows), title=series['source'])
            data.marker.symbol = 'circle'
            data.graphicalProperties.line.noFill = True
            chart.series.append(data)
            observations.add_chart(chart, 'E2')
        _sheet_style(observations, (20, 22, 26))
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def build_selection_export(item, weights, filetype, advice=None):
    sections = _sections(item, weights, advice)
    if filetype == 'xlsx':
        return _spreadsheet(item, sections)
    if filetype == 'pdf':
        writer = _Writer()
        writer.text(TITLE, size=18, color=TITLE_COLOR)
        for index, (title, lines) in enumerate(sections):
            writer.text(title, size=13, color=TITLE_COLOR)
            for line in lines:
                writer.text(line)
            if index == 2:
                for series in item['series']:
                    image = _chart(series)
                    if image:
                        if writer.y + 145 > BOTTOM:
                            writer._new_page()
                        writer.text(f"{MARKS[series['kind']]} · {series['source']}")
                        writer.page.insert_image(fitz.Rect(LEFT, writer.y, RIGHT, writer.y + 125), stream=image)
                        writer.y += 135
        return writer.save()
    doc = Document()
    _init_styles(doc)
    _style_run(doc.add_paragraph().add_run(TITLE), size=20, bold=True)
    for index, (title, lines) in enumerate(sections):
        _add_heading(doc, title)
        for line in lines:
            doc.add_paragraph(line)
        if index == 2:
            for series in item['series']:
                image = _chart(series)
                if image:
                    doc.add_paragraph(f"{MARKS[series['kind']]} · {series['source']}")
                    doc.add_picture(BytesIO(image), width=Inches(5.8))
    _add_footer(doc)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()
