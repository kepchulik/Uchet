from functools import partial

import okna
from elementy import (
    BELYY, KRASNYY, SERYY, SINIY, SVETLYY, TSVET_TEKSTA,
    Tablitsa, abzats, blok, knopka, nadpis, podtverdit, prokrutka, soobshchenie,
)
from otchety import sohranit_pdf
from pravila import SPRAVOCHNIKI, itogi, podhodit, sleduyushchiy_nomer, stroka_spravochnika, tekst


class Ekrany:
    def __init__(self, baza, obnovit):
        self.baza = baza
        self.obnovit = obnovit
        self.tablitsa = None
        self.tekushchiy_spravochnik = 'employee'
        self.razdely = {
            'Оборудование': ('Реестр оборудования', self.tehnika),
            'Справочники': ('Справочники', self.spravochnik),
            'Отчёты': ('Параметры отчёта', self.otchety),
            'Помощь': ('Руководство пользователя', self.pomoshch),
        }
        if not baza.zdanie:
            self.razdely['Пользователи'] = ('Управление пользователями', self.polzovateli)

    def proverit_chernovik(self):
        if self.tablitsa:
            self.tablitsa.proverit_chernovik()

    def tehnika(self, soderzhimoe):
        def poisk():
            self.proverit_chernovik()
            okna.poisk(self.baza, self.obnovit, self.tablitsa_tehniki, primenit=self.pokazat_stroki)

        def dobavit():
            okna.novaya_stroka(
                self.baza, self.obnovit, self.tablitsa.oblast, inventarnyy_nomer=self.novyy_nomer
            )

        def udalit():
            stroka = self.tablitsa.vybrannaya_stroka()
            deystvie = partial(self.baza.udalit, stroka['equipment_id'], stroka['revision'])
            podtverdit(f'Удалить ошибочное поступление {stroka["inventory_num"]}?', deystvie, self.obnovit)

        panel = blok(soderzhimoe, vysota=40)
        knopka(panel, 'Карточка', self.otkryt_kartochku)
        knopka(panel, 'Добавить', dobavit, fon=SINIY)
        knopka(panel, 'Поиск', poisk)
        knopka(panel, 'Списать', lambda: self.otkryt_kartochku(spisanie=True), tsvet_teksta=KRASNYY)
        knopka(panel, 'Удалить', udalit, tsvet_teksta=KRASNYY)
        self.rezultaty = blok(soderzhimoe, True)
        self.pokazat_stroki({})

    def otkryt_kartochku(self, spisanie=False):
        okna.kartochka(self.baza, self.obnovit, self.tablitsa.vybrannaya_stroka(), spisanie)

    def pokazat_stroki(self, filtry):
        self.proverit_chernovik()
        self.filtry = filtry
        dostupnye = self.baza.tehnika()
        stroki = [zapis for zapis in dostupnye if podhodit(zapis, filtry)]
        vid_otcheta = filtry.get('kind')
        if not vid_otcheta:
            nomera = [zapis for zapis in dostupnye if not zapis['inventory_num'].startswith('УД-')]
            self.novyy_nomer = sleduyushchiy_nomer(nomera, self.baza.zdanie)
        self.rezultaty.clear_widgets()
        svodka = blok(self.rezultaty, vysota=38)
        nadpis(svodka, itogi(stroki), 36, 14, SERYY, True)
        if vid_otcheta:
            knopka(svodka, 'Сохранить PDF', partial(self.vygruzit_pdf, filtry, stroki), 170, SINIY)
        elif filtry:
            knopka(svodka, 'Сбросить поиск', lambda: self.pokazat_stroki({}), 165, fon=SVETLYY)
        self.tablitsa = self.tablitsa_tehniki(
            self.rezultaty, stroki, self.otkryt_kartochku, vid_otcheta == 2
        )

    def tablitsa_tehniki(self, roditel, stroki, deystvie, spisanie=False):
        stolbtsy = [
            ('inventory_num', 'Инв. №'),
            ('serial_num', 'Серийный №'),
            ('writeoff_date', 'Списано') if spisanie else ('type_name', 'Тип'),
            ('model_name', 'Модель'),
            ('writeoff_reason', 'Причина') if spisanie else ('person', 'Сотрудник'),
            ('address', 'Здание'),
            ('room_number', 'Каб.'),
            ('status', 'Статус'),
        ]
        zagolovki = [nazvanie for _, nazvanie in stolbtsy]
        doli = [1, 1.1, 1, 1.6, 1.35, 1.4, 0.55, 1.1]

        def yacheyki(stroka):
            return [stroka[klyuch] for klyuch, _ in stolbtsy]

        return Tablitsa(roditel, zagolovki, stroki, yacheyki, deystvie, doli)

    def spravochnik(self, soderzhimoe):
        tablitsa = self.tekushchiy_spravochnik
        vkladki = blok(soderzhimoe, vysota=40)

        def pereyti(nazvanie):
            self.proverit_chernovik()
            self.tekushchiy_spravochnik = nazvanie
            self.obnovit()

        for nazvanie, (zagolovok, _, _) in SPRAVOCHNIKI.items():
            fon = SINIY if nazvanie == tablitsa else BELYY
            knopka(vkladki, zagolovok, partial(pereyti, nazvanie), fon=fon)

        _, klyuch, polya = SPRAVOCHNIKI[tablitsa]
        panel = blok(soderzhimoe, vysota=41)

        def yacheyki(stroka):
            return stroka_spravochnika(tablitsa, stroka, self.baza.nazvaniya)

        def sozdat_tablitsu(roditel, stroki, deystvie):
            doli = [1, 0.8, 1, 1, 1.3, 1.3, 1.8] if tablitsa == 'employee' else None
            return Tablitsa(roditel, list(polya.values()), stroki, yacheyki, deystvie, doli)

        def poisk():
            self.proverit_chernovik()
            okna.poisk(self.baza, self.obnovit, sozdat_tablitsu, spravochnik=tablitsa)

        def dobavit():
            okna.novaya_stroka(self.baza, self.obnovit, self.tablitsa.oblast, tablitsa=tablitsa)

        def izmenit():
            okna.izmenit_zapis(self.baza, self.obnovit, tablitsa, self.tablitsa.vybrannaya_stroka())

        def udalit():
            stroka = self.tablitsa.vybrannaya_stroka()
            deystvie = partial(self.baza.spravochnik, tablitsa, stroka[klyuch], ishodnaya=stroka)
            opisanie = ' · '.join(map(tekst, yacheyki(stroka)))
            podtverdit('Удалить запись?\n' + opisanie, deystvie, self.obnovit)

        knopka_dobavleniya = knopka(panel, 'Добавить', dobavit, fon=SINIY)
        if tablitsa == 'building' and self.baza.zdanie:
            okna.tolko_chtenie(knopka_dobavleniya)
        knopka(panel, 'Редактировать', izmenit)
        knopka(panel, 'Поиск', poisk)
        knopka(panel, 'Удалить', udalit, tsvet_teksta=KRASNYY)
        self.tablitsa = sozdat_tablitsu(blok(soderzhimoe, True), self.baza.dannye[tablitsa], izmenit)

    def polzovateli(self, soderzhimoe):
        stroki = self.baza.polzovateli()
        nazvaniya = self.baza.nazvaniya

        def izmenit():
            okna.polzovatel(self.baza, self.obnovit, self.tablitsa.vybrannaya_stroka())

        def udalit():
            zapis = self.tablitsa.vybrannaya_stroka()
            deystvie = partial(self.baza.polzovatel, zapis['user_id'], {}, udalit=True, ishodnaya=zapis)
            vopros = f'Удалить учётную запись {zapis["login"]}? Сотрудник останется в справочнике.'
            podtverdit(vopros, deystvie, self.obnovit)

        def yacheyki(stroka):
            return [
                stroka['login'],
                nazvaniya['employee_id'][stroka['employee_id']],
                nazvaniya['building_id'][stroka['building_id']],
                'Заблокирован' if stroka['is_blocked'] else 'Активен',
            ]

        panel = blok(soderzhimoe, vysota=40)
        knopka(panel, 'Создать', lambda: okna.polzovatel(self.baza, self.obnovit, {}), fon=SINIY)
        knopka(panel, 'Редактировать', izmenit)
        knopka(panel, 'Удалить запись', udalit, tsvet_teksta=KRASNYY)
        zagolovki = ['Логин', 'Сотрудник', 'Доступное здание', 'Состояние']
        self.tablitsa = Tablitsa(soderzhimoe, zagolovki, stroki, yacheyki, izmenit)

    def otchety(self, soderzhimoe):
        self.parametry_otcheta = okna.filtry_otcheta(self.baza, self.pokazat_stroki, soderzhimoe)
        self.rezultaty = blok(soderzhimoe, True)
        self.pokazat_stroki(self.parametry_otcheta())

    def vygruzit_pdf(self, filtry, stroki):
        if self.parametry_otcheta() != filtry:
            raise ValueError('Параметры изменились. Сначала нажмите «Сформировать отчёт».')
        try:
            put = okna.put_k_pdf()
        except (OSError, ImportError):
            raise ValueError('Не удалось открыть окно выбора файла. Проверьте установку Tkinter и права доступа.') from None
        if not put:
            return
        if self.baza.dostup() != self.baza.zdanie:
            raise PermissionError('Права изменены.')
        zagolovok = 'Отчёт об инвентаризации оборудования'
        if filtry['kind'] == 2:
            zagolovok = 'Отчёт о списании оборудования'
        parametry = [tekst(filtry['start']) + ' — ' + tekst(filtry['end'])]
        for klyuch, po_umolchaniyu in [
            ('building_id', 'Все доступные здания'),
            ('room_id', 'Все помещения'),
            ('type_id', 'Все типы'),
            ('employee_id', 'Все сотрудники'),
        ]:
            parametry.append(self.baza.nazvaniya[klyuch].get(filtry[klyuch], po_umolchaniyu))
        try:
            sohranit_pdf(put, stroki, zagolovok, parametry, self.baza.login)
        except OSError:
            raise ValueError('Не удалось сохранить PDF. Закройте файл, если он открыт, или выберите другое имя и папку.') from None
        soobshchenie('Отчёт сохранён. Откройте PDF для печати.\n' + put)

    def pomoshch(self, soderzhimoe):
        oblast = prokrutka(soderzhimoe)
        for zagolovok, podpis in POMOSHCH.items():
            if zagolovok == 'Управление пользователями' and self.baza.zdanie:
                continue
            nadpis(oblast, zagolovok, 31, 18, TSVET_TEKSTA, True)
            abzats(oblast, podpis, 15, SERYY)


POMOSHCH = {
    'Соединение с сервером': (
        'Входите с привычным логином и паролем. Когда сервер доступен, программа подключается к нему сама. Без '
        'связи данные сохраняются локально. При восстановлении связи начнётся обмен. Нажмите на индикатор над '
        'кнопкой «Выйти», чтобы узнать подробности.'
    ),
    'Карточка оборудования': (
        'Нажмите на строку и выберите «Карточка» или нажмите на неё повторно. Справа находится история '
        'операций.'
    ),
    'Поиск оборудования': (
        'Нажмите «Поиск», введите часть номера или модели, выберите фильтры и нажмите «Найти». Результаты '
        'появятся ниже. Выберите строку и нажмите «Открыть карточку». Кнопка «Показать в реестре» применит '
        'условия к основному списку.'
    ),
    'Поступление и выдача': (
        'Добавьте тип и модель в справочниках. В реестре нажмите «Добавить», проверьте предложенный инвентарный '
        'номер, укажите серийный номер, дату и склад. Для выдачи откройте карточку, выберите «В эксплуатации», '
        'кабинет, ответственного и дату операции.'
    ),
    'Перемещение': (
        'Измените помещение или ответственного. Для передачи в другое здание откройте карточку, выберите «На '
        'складе» и склад получателя в поле «Здание и помещение». После передачи карточка будет доступна '
        'специалисту нового здания.'
    ),
    'Ремонт и обслуживание': (
        'Нажмите «Передать в ремонт», укажите мастера, причину и дату. Кабинет определяется по мастеру. Для '
        'возврата выберите «В эксплуатации», кабинет и получателя. Услуги без смены статуса вносите через '
        '«Обслуживание».'
    ),
    'Потеря и списание': (
        'Выберите «Потеряно» и дату обнаружения. При обнаружении техники оформите выдачу или возврат на склад. '
        'Для списания нужны дата, причина и подтверждение. Списанная карточка сохраняется. Удалить можно '
        'ошибочное поступление без дальнейших операций.'
    ),
    'Справочники': (
        'Здания создаёт администратор. Специалисту доступны своё здание, его помещения и сотрудники. Типы '
        'техники и модели общие. Для поиска введите часть адреса, фамилии или должности, выберите фильтры и '
        'нажмите «Найти». Чтобы изменить запись, выделите строку и нажмите «Редактировать». Роль специалиста по '
        'учёту назначает администратор. Даты вводятся в формате ДД.ММ.ГГГГ.'
    ),
    'Отчёты': (
        'Укажите вид, период и фильтры, нажмите «Сформировать отчёт». Проверьте результат и выберите «Сохранить '
        'PDF». В графе наличия можно ставить отметки на распечатке.'
    ),
    'Управление пользователями': (
        'Присвойте сотруднику роль «Специалист по учету». В разделе «Пользователи» создайте логин и выберите '
        'здание. Для блокировки отредактируйте запись, установите флажок и сохраните.'
    ),
    'Выход': (
        'Нажмите «Выйти» в нижней части боковой панели. Соединение с базой закроется.'
    ),
}
