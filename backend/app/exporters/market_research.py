from io import BytesIO

from docx import Document

from .docx import _add_footer, _add_heading, _init_styles, _style_run
from .pdf import _Writer, TITLE_COLOR


def sections(report):
    rankings, links, series = report['ranking'], report['links'], report['series']
    captions = {row['id']: row['product']['product_name'] for row in rankings}
    captions.update({f'web-{index}': link['title'] for index, link in enumerate(links)})
    captions.update({f'series-{index}': f"{row['product']} · {row['source']}" for index, row in enumerate(series)})
    return [
        ('一、市场概况', [f"{report['market']} / {report['platform']} · {report['keyword'] or report['category']}",
                         f"观测窗口 {report['window_from']} 至 {report['window_to']} · 调研时间 {report['collected_at']}"]),
        ('二、目录商品与搜索线索', [*[f"{item['product']['product_name']} · {item['product']['source_name']} · {item['product']['product_url']}" for item in rankings],
                                     *[f"{item['title']} · {item['source_name']} · {item['url']}" for item in links]]),
        ('三、竞品信息', [f"{row['product']['product_name']} · 同组其他样本 {row['sample_competitors']} 件" for row in rankings if row['sample_competitors'] is not None]),
        ('四、价格分布', [f"{row['source_name']} · {row['market'] or '市场待核验'} · {row['currency']} {row['low']}–{row['high']} · 中位 {row['median']} · {row['sample_size']} 条" for row in report['prices']]),
        ('五、关键词趋势', [f"{row['product']} · {row['source']} · {row['method']} · {row['from']} 至 {row['to']} · {len(row['points'])} 条实际观测" for row in series]),
        ('六、市场机会', [f"{row['product']['product_name']} · {str(row['score']) + ' 分' if row['score'] is not None else '证据不足待评分'} · 可评分证据覆盖 {row['coverage']}%" for row in rankings]),
        ('七、竞争风险', ['在售与目录样本存在渠道覆盖偏差。需用独立数据核验需求和同规格竞品。']),
        ('八、AI 选品建议', [f"{'AI 推测' if item['kind'] == 'hypothesis' else 'AI 建议'} · {item['text']} · 依据 {'、'.join(captions[key] for key in item['evidence'] if key in captions)}" for item in report['advice']]),
        ('九、数据来源', [*[f"{row['name']} · {row['status']} · {row['count']} 条 · {row['message']}" for row in report['sources']],
                           *[f"{row['product']['source_name']} · {row['product']['collected_at']} · {row['product']['source_url']}" for row in rankings]]),
        ('十、数据局限性', report['limitations']),
    ]


def build_research_export(report, format):
    title = 'SailCompass 智能选品联网调研报告'
    if format == 'pdf':
        writer = _Writer()
        writer.text(title, size=19, color=TITLE_COLOR)
        for heading, lines in sections(report):
            writer.text(heading, size=13, color=TITLE_COLOR)
            for line in lines or ['暂无可核验数据。']:
                writer.text(line)
        return writer.save()
    doc = Document()
    _init_styles(doc)
    _style_run(doc.add_paragraph().add_run(title), size=20, bold=True)
    for heading, lines in sections(report):
        _add_heading(doc, heading)
        for line in lines or ['暂无可核验数据。']:
            doc.add_paragraph(line)
    _add_footer(doc)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
