from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer

from pravila import po_statusam, tekst


def abzats(znachenie, razmer=10, zhirnyy=False, po_tsentru=False):
    stil = ParagraphStyle(
        'yacheyka', fontName='ReportBold' if zhirnyy else 'ReportText',
        fontSize=razmer, leading=razmer * 1.3, textColor=colors.black,
        alignment=TA_CENTER if po_tsentru else TA_LEFT,
    )
    return Paragraph(escape(tekst(znachenie) or '—'), stil)


def usloviya_otcheta(parametry):
    if not isinstance(parametry, (list, tuple)) or len(parametry) != 5:
        return [abzats(parametry)]
    period, zdanie, pomeshchenie, tip, sotrudnik = parametry
    return [
        abzats('Период с ' + period.replace(' — ', ' по '), 11, po_tsentru=True),
        Spacer(1, 12),
        abzats(f'Здание — {zdanie}      |      Помещение — {pomeshchenie}'),
        Spacer(1, 3),
        abzats(f'Тип оборудования — {tip}      |      Сотрудник — {sotrudnik}'),
    ]


def tablitsa_tehniki(stroki, spisanie):
    stolbtsy = [
        ('inventory_num', 'Инв. №'), ('serial_num', 'Серийный №'),
        ('type_name', 'Тип'), ('model_name', 'Модель'),
        ('address', 'Здание'), ('room_number', 'Каб.'),
        ('person', 'Ответственный'), ('status', 'Статус'),
    ]
    if spisanie:
        stolbtsy += [('writeoff_date', 'Дата списания'), ('writeoff_reason', 'Причина списания')]
        shiriny = [62, 68, 60, 95, 91, 38, 90, 64, 68, 132]
    else:
        stolbtsy += [('arrival_date', 'Дата поступления'), ('actual', 'Наличие')]
        shiriny = [65, 74, 63, 111, 103, 40, 103, 79, 72, 58]

    po_tsentru = ('room_number', 'arrival_date', 'writeoff_date')
    dannye = [[abzats(nazvanie, 8.5, True, True) for _, nazvanie in stolbtsy]]
    for stroka in stroki:
        yacheyki = []
        for pole, _ in stolbtsy:
            if pole == 'actual':
                yacheyki.append('')
            else:
                yacheyki.append(abzats(stroka.get(pole), 8.5, po_tsentru=pole in po_tsentru))
        dannye.append(yacheyki)

    stil = [
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]
    return LongTable(dannye, colWidths=shiriny, style=stil, repeatRows=1, splitInRow=1)


def itogi_otcheta(stroki, spisanie):
    if spisanie:
        itog = f'Всего списано единиц оборудования — {len(stroki)}'
    else:
        kolichestvo = po_statusam(stroki)
        itog = (
            f'Всего единиц оборудования — {len(stroki)}.   '
            f'Потеряно — {kolichestvo["Потеряно"]}.   Списано — {kolichestvo["Списано"]}.'
        )
    podpis = 'Ответственное лицо ________________________________________             Подпись ____________________'
    return KeepTogether([Spacer(1, 12), abzats(itog, zhirnyy=True), Spacer(1, 24), abzats(podpis)])


def sohranit_pdf(put, stroki, zagolovok, parametry, login):
    import kivy

    shrifty = Path(kivy.kivy_data_dir) / 'fonts'
    for imya, fayl in [('ReportText', 'Roboto-Regular.ttf'), ('ReportBold', 'Roboto-Bold.ttf')]:
        pdfmetrics.registerFont(TTFont(imya, str(shrifty / fayl)))

    stranitsa = landscape(A4)
    dokument = SimpleDocTemplate(
        str(put), pagesize=stranitsa, title=zagolovok,
        leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=40,
    )
    spisanie = 'списании' in zagolovok.lower()
    soderzhanie = [
        abzats(zagolovok, 16, True, True), Spacer(1, 14),
        *usloviya_otcheta(parametry), Spacer(1, 12),
        tablitsa_tehniki(stroki, spisanie),
    ]
    if not stroki:
        soderzhanie.append(Spacer(1, 8))
        soderzhanie.append(abzats('За указанный период записей нет.', po_tsentru=True))
    soderzhanie.append(itogi_otcheta(stroki, spisanie))
    vremya = datetime.now().strftime('%d.%m.%Y %H:%M')

    def niz_stranitsy(holst, otchet):
        holst.setFont('ReportText', 9)
        holst.drawString(36, 19, f'Сформировал {login}     {vremya}')
        holst.drawRightString(stranitsa[0] - 36, 19, f'Страница {otchet.page}')

    dokument.build(soderzhanie, onFirstPage=niz_stranitsy, onLaterPages=niz_stranitsy)
