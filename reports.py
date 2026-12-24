from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from rules import show


def pdf(path, rows, title, params, user):
    import kivy

    fonts = Path(kivy.kivy_data_dir) / 'fonts'
    for name, filename in [('ReportText', 'Roboto-Regular.ttf'), ('ReportBold', 'Roboto-Bold.ttf')]:
        pdfmetrics.registerFont(TTFont(name, str(fonts / filename)))

    def para(value, size=10, bold=False, center=False):
        style = ParagraphStyle(
            'cell',
            fontName='ReportBold' if bold else 'ReportText',
            fontSize=size,
            leading=size * 1.3,
            textColor=colors.black,
            alignment=TA_CENTER if center else TA_LEFT,
        )
        return Paragraph(escape(show(value) or '—'), style)

    page = landscape(A4)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=page,
        leftMargin=30,
        rightMargin=30,
        topMargin=30,
        bottomMargin=40,
        title=title,
    )
    writeoff = 'списании' in title.lower()
    keys = [
        'inventory_num',
        'serial_num',
        'type_name',
        'model_name',
        'address',
        'room_number',
        'person',
        'status',
    ]
    headers = ['Инв. №', 'Серийный №', 'Тип', 'Модель', 'Здание', 'Каб.', 'Ответственный', 'Статус']
    if writeoff:
        keys += ['writeoff_date', 'writeoff_reason']
        headers += ['Дата списания', 'Причина списания']
        widths = [62, 68, 60, 95, 91, 38, 90, 64, 68, 132]
    else:
        keys += ['arrival_date', 'actual']
        headers += ['Дата поступления', 'Наличие']
        widths = [65, 74, 63, 111, 103, 40, 103, 79, 72, 58]

    story = [para(title, 16, True, True), Spacer(1, 14)]
    if isinstance(params, (list, tuple)) and len(params) == 5:
        period, building, room, category, employee = params
        story.extend(
            [
                para('Период с ' + period.replace(' — ', ' по '), 11, False, True),
                Spacer(1, 12),
                para('Здание — ' + building + '      |      Помещение — ' + room),
                Spacer(1, 3),
                para('Тип оборудования — ' + category + '      |      Сотрудник — ' + employee),
            ]
        )
    else:
        story.append(para(params))
    story.append(Spacer(1, 12))
    data = [[para(h, 8.5, True, True) for h in headers]]
    for row in rows:
        data.append(
            [
                para(row.get(k), 8.5, center=k in ('room_number', 'arrival_date', 'writeoff_date'))
                if k != 'actual'
                else ''
                for k in keys
            ]
        )
    table = LongTable(data, colWidths=widths, repeatRows=1, splitInRow=1)
    table.setStyle(
        TableStyle(
            [
                ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(table)
    if not rows:
        story += [Spacer(1, 8), para('За указанный период записей нет.', 10, False, True)]
    summary = (
        'Всего списано единиц оборудования — ' if writeoff else 'Всего единиц оборудования — '
    ) + str(len(rows))
    if not writeoff:
        summary += '.   Потеряно — {}.   Списано — {}.'.format(
            sum(x['status'] == 'Потеряно' for x in rows),
            sum(x['status'] == 'Списано' for x in rows),
        )
    story.append(
        KeepTogether(
            [
                Spacer(1, 12),
                para(summary, 10, True),
                Spacer(1, 24),
                para(
                    'Ответственное лицо ________________________________________             Подпись ____________________',
                    10,
                ),
            ]
        )
    )
    stamp = datetime.now().strftime('%d.%m.%Y %H:%M')

    def footer(c, d):
        c.setFont('ReportText', 9)
        c.drawString(36, 19, 'Сформировал ' + user + '     ' + stamp)
        c.drawRightString(page[0] - 36, 19, 'Страница ' + str(d.page))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
