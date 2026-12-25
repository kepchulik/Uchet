from datetime import date
from functools import partial

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from psycopg.errors import UniqueViolation

from elementy import (
    BELYY, GOLUBOY, KRASNYY, SERYY, SINIY, SVETLYY, TSVET_TEKSTA,
    Forma, abzats, blok, knopka, nadpis, okno, okrasit, podtverdit, prokrutka, razmestit, tsvet,
)
from pravila import (
    ETAPY, ROLI, SPRAVOCHNIKI, STATUSY, period_otcheta, podhodit, poisk_v_spravochnike, proverit_remont,
    sleduyushchiy_nomer,
)


def tolko_chtenie(element):
    if hasattr(element, 'zalivka'):
        element.disabled_color = tsvet(SERYY)
        element.zalivka.rgba = tsvet(SVETLYY)
    else:
        element.disabled_foreground_color = tsvet(TSVET_TEKSTA)
    element.disabled = True


def knopki_formy(dialog, soderzhimoe, sohranit, fon_otmeny=SVETLYY):
    panel = blok(soderzhimoe, vysota=40)
    knopka(panel, 'Отмена', dialog.dismiss, fon=fon_otmeny)
    knopka(panel, 'Сохранить', sohranit, fon=SINIY)


def polya_spravochnika(forma, baza, tablitsa, stroka):
    for klyuch, zagolovok in SPRAVOCHNIKI[tablitsa][2].items():
        podskazka = 'ДД.ММ.ГГГГ' if klyuch == 'date_of_birth' else ''
        znachenie = stroka.get(klyuch)
        varianty = baza.nazvaniya.get(klyuch)
        ogranicheno = klyuch == 'employee_role' and baza.zdanie
        if ogranicheno and znachenie != ROLI[2]:
            varianty = {rol: rol for rol in ROLI if rol != ROLI[2]}
        element = forma.dobavit(
            klyuch, zagolovok, znachenie, varianty, obyazatelno=klyuch != 'patron', podskazka=podskazka
        )
        if ogranicheno and znachenie == ROLI[2]:
            tolko_chtenie(element)


def polya_tehniki(forma, baza, oborudovanie):
    forma.dobavit('inventory_num', 'Инвентарный номер', oborudovanie.get('inventory_num'))
    forma.dobavit('serial_num', 'Серийный номер', oborudovanie.get('serial_num'))
    forma.dobavit('model_id', 'Тип и модель', oborudovanie.get('model_id'), baza.nazvaniya['model_id'])


def novaya_stroka(baza, obnovit, oblast, tablitsa=None, inventarnyy_nomer=None):
    oblast.parent.scroll_y = 1
    if getattr(oblast, 'chernovik', False):
        return
    oblast.chernovik = True
    stroka = BoxLayout(orientation='vertical', size_hint_y=None, height=220, padding=9, spacing=6)
    oblast.add_widget(okrasit(stroka, GOLUBOY), index=len(oblast.children))
    forma = Forma(razmestit(stroka, GridLayout(cols=4, spacing=6), 144))
    if tablitsa:
        polya_spravochnika(forma, baza, tablitsa, {})
    else:
        polya_tehniki(forma, baza, {'inventory_num': inventarnyy_nomer})
        sklady = {
            pomeshchenie['room_id']: baza.nazvaniya['room_id'][pomeshchenie['room_id']]
            for pomeshchenie in baza.dannye['room']
            if pomeshchenie['room_type_id'] == 2 and baza.zdanie in (0, pomeshchenie['building_id'])
        }
        sklad = next(iter(sklady)) if len(sklady) == 1 else None
        forma.dobavit('room_id', 'Склад', sklad, sklady)
        forma.dobavit('arrival_date', 'Дата поступления', date.today())
        forma.dobavit('note', 'Примечание', obyazatelno=False)

    def otmenit(dialog=None):
        if dialog:
            dialog.dismiss()
        oblast.remove_widget(stroka)
        oblast.chernovik = False

    def sohranit():
        nonlocal inventarnyy_nomer
        try:
            znacheniya = forma.znacheniya()
        except ValueError as oshibka:
            dialog, soderzhimoe = okno('Строка не сохранена', 540, 235)
            abzats(soderzhimoe, str(oshibka))
            deystviya = blok(soderzhimoe, vysota=40)
            knopka(deystviya, 'Отменить создание', partial(otmenit, dialog))
            knopka(deystviya, 'Продолжить ввод', dialog.dismiss, fon=SINIY)
            return
        if tablitsa:
            baza.spravochnik(tablitsa, None, znacheniya)
        else:
            znacheniya.update(status=STATUSY[0], dt=znacheniya['arrival_date'])
            try:
                baza.sohranit({}, znacheniya)
            except UniqueViolation as oshibka:
                if (oshibka.diag.constraint_name not in ('vt_inventory', 'equipment_inventory_num_key')
                        or znacheniya['inventory_num'] != inventarnyy_nomer):
                    raise
                inventarnyy_nomer = sleduyushchiy_nomer([znacheniya], baza.zdanie, getattr(baza, 'stantsiya', 1))
                forma.polya['inventory_num'][0].text = inventarnyy_nomer
                raise ValueError('Предложенный номер уже занят. Проверьте новый номер и сохраните строку ещё раз.') from None
        oblast.chernovik = False
        obnovit()

    panel = blok(stroka, vysota=40)
    blok(panel)
    knopka(panel, 'Отмена', otmenit, 115)
    knopka(panel, 'Сохранить новую строку', sohranit, 228, SINIY)


def pokazat_istoriyu(oblast, sobytiya):
    sprava = blok(oblast, True, otstup=12, fon=BELYY)
    sprava.size_hint_x = 0.36
    nadpis(sprava, 'История операций', 32, 18, TSVET_TEKSTA, True)
    istoriya = prokrutka(sprava)
    for sobytie in sobytiya:
        nadpis(istoriya, sobytie['dt'], 22, 13, SINIY, True)
        abzats(istoriya, sobytie['detail'], 14)


def kartochka(baza, obnovit, oborudovanie, spisanie=False):
    ishodnyy_status = oborudovanie['status']
    spisano = ishodnyy_status == 'Списано'
    if spisanie and spisano:
        raise ValueError('Оборудование уже списано.')
    pomeshcheniya = dict(baza.nazvaniya['room_id'])
    if baza.zdanie and not spisanie and not spisano:
        pomeshcheniya.update(baza.sklady_peredachi())

    zagolovok = 'Списание • ' if spisanie else 'Карточка • '
    dialog, soderzhimoe = okno(zagolovok + oborudovanie['inventory_num'], 1090, 640)
    oblast = blok(soderzhimoe, interval=18)
    sleva = blok(oblast, True)
    sleva.size_hint_x = 0.64
    forma = Forma(prokrutka(sleva, 2))
    polya_tehniki(forma, baza, oborudovanie)
    forma.dobavit('arrival_date', 'Дата поступления', oborudovanie['arrival_date'])
    status = 'Списано' if spisanie else ishodnyy_status
    pole_statusa = forma.dobavit('status', 'Статус', status, baza.nazvaniya['status'])
    pole_statusa.disabled = spisanie
    pomeshchenie = forma.dobavit('room_id', 'Здание и помещение', oborudovanie['room_id'], pomeshcheniya)
    sotrudniki = {
        stroka['employee_id']: baza.nazvaniya['employee_id'][stroka['employee_id']]
        + ' · '
        + stroka['employee_role']
        for stroka in baza.dannye['employee']
    }
    sotrudnik = forma.dobavit(
        'employee_id', 'Ответственный / мастер', oborudovanie['employee_id'], sotrudniki, False
    )
    if sotrudnik.znachenie is not None and sotrudnik.znachenie not in sotrudniki:
        sotrudnik.text = 'Ранее назначенный сотрудник'

    pokazat_istoriyu(oblast, baza.istoriya(oborudovanie['equipment_id']))
    panel = blok(soderzhimoe, vysota=40)
    if spisano:
        forma.dobavit('dt', 'Дата списания', oborudovanie['writeoff_date'])
        forma.dobavit('note', 'Примечание', oborudovanie['note'], obyazatelno=False)
        forma.dobavit('reason', 'Причина списания', oborudovanie['writeoff_reason'])
        if sotrudnik.znachenie is None:
            sotrudnik.text = '—'
        for element, _, _ in forma.polya.values():
            tolko_chtenie(element)
        knopka(panel, 'Закрыть', dialog.dismiss, fon=SVETLYY)
        return

    forma.dobavit('dt', 'Дата операции', date.today())
    forma.dobavit('note', 'Примечание', oborudovanie['note'], obyazatelno=False)
    prichina = forma.dobavit('reason', 'Причина ремонта / списания', obyazatelno=False)
    etap = forma.dobavit(
        'phase', 'Статус ремонта', oborudovanie['repair_status'] or ETAPY[0],
        {nazvanie: nazvanie for nazvanie in ETAPY}, obyazatelno=False,
    )

    def izmenit_status(vybrano):
        pomeshchenie.disabled = vybrano in ('В ремонте', 'Списано', 'Потеряно')
        sotrudnik.disabled = vybrano not in ('В эксплуатации', 'В ремонте')
        prichina.disabled = vybrano not in ('Списано', 'В ремонте') or vybrano == ishodnyy_status
        etap.disabled = vybrano != 'В ремонте'
        if vybrano == 'В ремонте' and ishodnyy_status != 'В ремонте':
            sotrudnik.znachenie = None
            sotrudnik.text = 'Выберите мастера'
        if vybrano == 'В эксплуатации' and ishodnyy_status == 'В ремонте':
            sotrudnik.znachenie = None
            sotrudnik.text = 'Выберите сотрудника'

    pole_statusa.posle_vybora = izmenit_status
    izmenit_status(pole_statusa.znachenie)

    def peredat_v_remont():
        pole_statusa.znachenie = 'В ремонте'
        pole_statusa.text = pole_statusa.znachenie
        izmenit_status(pole_statusa.znachenie)

    ishodnye_dannye = forma.znacheniya()

    def otkryt_obsluzhivanie():
        if forma.znacheniya() != ishodnye_dannye:
            raise ValueError('Сначала сохраните изменения в карточке. Затем снова откройте её для обслуживания.')
        obsluzhivanie(baza, obnovit, oborudovanie, dialog)

    def sohranit():
        znacheniya = forma.znacheniya()
        proverit_remont(znacheniya['status'], znacheniya['phase'])

        vopros = (
            f'Сохранить изменения для {oborudovanie["inventory_num"]}?\n'
            f'Статус — {znacheniya["status"]}\nДата — {znacheniya["dt"]}'
        )
        podtverdit(vopros, partial(baza.sohranit, oborudovanie, znacheniya), obnovit, dialog)

    knopka(panel, 'Отмена', dialog.dismiss, fon=SVETLYY)
    if not spisanie and ishodnyy_status != 'Потеряно':
        knopka(panel, 'Обслуживание', otkryt_obsluzhivanie)
        if ishodnyy_status != 'В ремонте':
            knopka(panel, 'Передать в ремонт', peredat_v_remont)
    if spisanie:
        knopka(panel, 'Списать', sohranit, fon=KRASNYY)
    else:
        knopka(panel, 'Сохранить', sohranit, fon=SINIY)


def obsluzhivanie(baza, obnovit, oborudovanie, okno_kartochki):
    dialog, soderzhimoe = okno('Техническое обслуживание', 580, 340)
    forma = Forma(soderzhimoe)
    forma.dobavit('dt', 'Дата обслуживания', date.today())
    forma.dobavit('description', 'Выполненные работы')

    def sohranit():
        znacheniya = forma.znacheniya()
        baza.obsluzhivanie(
            oborudovanie['equipment_id'], oborudovanie['revision'], znacheniya['dt'], znacheniya['description']
        )
        dialog.dismiss()
        okno_kartochki.dismiss()
        obnovit()

    knopki_formy(dialog, soderzhimoe, sohranit, fon_otmeny=BELYY)


def izmenit_zapis(baza, obnovit, tablitsa, stroka):
    zagolovok, klyuch, _ = SPRAVOCHNIKI[tablitsa]
    dialog, soderzhimoe = okno('Редактировать  /  ' + zagolovok, 810, 500)
    forma = Forma(prokrutka(soderzhimoe, 2))
    polya_spravochnika(forma, baza, tablitsa, stroka)

    def sohranit():
        zapisat = partial(baza.spravochnik, tablitsa, stroka[klyuch], forma.znacheniya(), ishodnaya=stroka)
        podtverdit('Сохранить изменения в справочнике?', zapisat, obnovit, dialog)

    knopki_formy(dialog, soderzhimoe, sohranit)


def polzovatel(baza, obnovit, stroka):
    dialog, soderzhimoe = okno('Учётная запись специалиста', 760, 450)
    forma = Forma(prokrutka(soderzhimoe, 2))
    forma.dobavit('login', 'Логин', stroka.get('login'), podskazka='Латинские буквы, цифры, _')
    podskazka = 'Оставьте пустым без изменений' if stroka else 'Минимум 8 символов'
    forma.dobavit('password', 'Пароль', obyazatelno=not stroka, podskazka=podskazka)
    forma.dobavit('building_id', 'Доступное здание', stroka.get('building_id'), baza.nazvaniya['building_id'])
    spetsialisty = {
        sotrudnik['employee_id']: baza.nazvaniya['employee_id'][sotrudnik['employee_id']]
        for sotrudnik in baza.dannye['employee']
        if sotrudnik['employee_role'] == ROLI[2]
    }
    forma.dobavit('employee_id', 'Специалист по учёту', stroka.get('employee_id'), spetsialisty)
    forma.dobavit('blocked', 'Временно заблокировать', stroka.get('is_blocked'), obyazatelno=False)

    def sohranit():
        znacheniya = forma.znacheniya()
        zapisat = partial(baza.polzovatel, stroka.get('user_id'), znacheniya, ishodnaya=stroka)
        podtverdit(f'Сохранить учётную запись {znacheniya["login"]}?', zapisat, obnovit, dialog)

    knopki_formy(dialog, soderzhimoe, sohranit)


def filtr_zdaniya(forma, baza):
    zdanie = forma.filtr('building_id', 'Здание', baza.nazvaniya['building_id'], baza.zdanie or None)
    if baza.zdanie:
        tolko_chtenie(zdanie)
    return zdanie


def filtry_mesta(forma, baza, nazvanie_polya):
    nazvaniya = baza.nazvaniya
    zdanie = filtr_zdaniya(forma, baza)
    varianty = {}
    pomeshchenie = forma.filtr('room_id', nazvanie_polya, varianty)

    def obnovit_pomeshcheniya(vybrano):
        varianty.clear()
        for zapis in baza.dannye['room']:
            if vybrano and zapis['building_id'] != vybrano:
                continue
            metka = zapis['room_number'] + ' · ' + nazvaniya['room_type_id'][zapis['room_type_id']]
            if not vybrano:
                metka += ' · ' + nazvaniya['building_id'][zapis['building_id']]
            varianty[zapis['room_id']] = metka
        if pomeshchenie.znachenie not in varianty:
            pomeshchenie.znachenie = None
        pomeshchenie.text = varianty.get(pomeshchenie.znachenie, 'Не выбрано')

    zdanie.posle_vybora = obnovit_pomeshcheniya
    obnovit_pomeshcheniya(zdanie.znachenie)


def filtry_tehniki(forma, baza):
    filtry_mesta(forma, baza, 'Кабинет')
    forma.filtr('type_id', 'Тип оборудования', baza.nazvaniya['type_id'])
    forma.filtr('employee_id', 'Сотрудник', baza.nazvaniya['employee_id'])


def filtry_spravochnika(forma, baza, tablitsa):
    nazvaniya = baza.nazvaniya

    def varianty(istochnik, klyuch):
        znacheniya = {
            stroka[klyuch] for stroka in baza.dannye[istochnik] if stroka[klyuch] is not None
        }
        return {znachenie: str(znachenie) for znachenie in sorted(znacheniya)}

    if tablitsa == 'employee':
        filtry_mesta(forma, baza, 'Помещение')
        forma.filtr('position', 'Должность', varianty(tablitsa, 'position'))
        forma.filtr('employee_role', 'Роль', nazvaniya['employee_role'])
    elif tablitsa == 'building':
        forma.filtr('room_type_id', 'Тип помещения в здании', nazvaniya['room_type_id'])
    elif tablitsa == 'room':
        filtr_zdaniya(forma, baza)
        forma.filtr('floor', 'Этаж', varianty(tablitsa, 'floor'))
        forma.filtr('room_type_id', 'Тип помещения', nazvaniya['room_type_id'])
    else:
        if tablitsa == 'equipment_model':
            forma.filtr('type_id', 'Тип оборудования', nazvaniya['type_id'])
        proizvoditeli = varianty('equipment_model', 'manufacturer')
        forma.filtr('manufacturer', 'Производитель', proizvoditeli)


def poisk(baza, obnovit, sozdat_tablitsu, spravochnik=None, primenit=None):
    baza.spravochniki()
    if spravochnik:
        zagolovok = 'Поиск в справочнике «' + SPRAVOCHNIKI[spravochnik][0] + '»'
        podpis = 'Поиск по всем столбцам'
    else:
        zagolovok = 'Поиск оборудования'
        podpis = 'Инв. №, серийный № или модель'
    dialog, soderzhimoe = okno(zagolovok, 1170, 670)
    verh = blok(soderzhimoe, vysota=68)
    zapros = Forma(verh).dobavit('q', podpis, obyazatelno=False, podskazka='Введите текст для поиска')
    knopki = blok(verh, shirina=283, otstup=[0, 27, 0, 0])
    forma = Forma(blok(soderzhimoe, vysota=68))
    if spravochnik:
        filtry_spravochnika(forma, baza, spravochnik)
    else:
        forma.filtr('status', 'Статус', baza.nazvaniya['status'])
        filtry_tehniki(forma, baza)
    rezultaty = blok(soderzhimoe, True)
    panel = blok(soderzhimoe, vysota=40)
    schetchik = nadpis(panel, '', 38, 15, SERYY, True)
    tablitsa = None

    def posle_sohraneniya():
        dialog.dismiss()
        obnovit()

    def otkryt_stroku():
        stroka = tablitsa.vybrannaya_stroka()
        if spravochnik:
            izmenit_zapis(baza, posle_sohraneniya, spravochnik, stroka)
        else:
            kartochka(baza, posle_sohraneniya, stroka)

    def usloviya_poiska():
        return dict(forma.znacheniya(), q=zapros.text.strip())

    def nayti():
        nonlocal tablitsa
        filtry = usloviya_poiska()
        if spravochnik:
            stroki = poisk_v_spravochnike(spravochnik, baza.dannye, baza.nazvaniya, filtry)
        else:
            stroki = [stroka for stroka in baza.tehnika() if podhodit(stroka, filtry)]
        rezultaty.clear_widgets()
        tablitsa = sozdat_tablitsu(rezultaty, stroki, otkryt_stroku)
        schetchik.text = f'Найдено записей — {len(stroki)}'
        knopka_otkrytiya.disabled = not stroki
        knopka_otkrytiya.zalivka.rgba = tsvet(SINIY if stroki else SVETLYY)

    def sbrosit():
        zapros.text = ''
        for element, _, _ in forma.polya.values():
            if not element.disabled:
                element.znachenie = None
                element.text = 'Не выбрано'
                if hasattr(element, 'posle_vybora'):
                    element.posle_vybora(None)
        nayti()

    def pokazat_v_reestre():
        primenit(usloviya_poiska())
        dialog.dismiss()

    knopka(knopki, 'Сбросить', sbrosit, fon=SVETLYY, vysota=40)
    knopka_poiska = knopka(knopki, 'Найти', nayti, fon=SINIY, vysota=40)
    zapros.bind(on_text_validate=lambda *_: knopka_poiska.trigger_action(0))
    knopka(panel, 'Закрыть', dialog.dismiss, 130, fon=SVETLYY)
    if primenit:
        knopka(panel, 'Показать в реестре', pokazat_v_reestre, 190)
    deystvie = 'Редактировать' if spravochnik else 'Открыть карточку'
    knopka_otkrytiya = knopka(panel, deystvie, otkryt_stroku, 184, SINIY)
    knopka_otkrytiya.disabled_color = tsvet(SERYY)
    nayti()


def filtry_otcheta(baza, primenit, roditel):
    setka = razmestit(roditel, GridLayout(cols=4, spacing=10), 148)
    forma = Forma(setka)
    forma.dobavit('kind', 'Вид отчёта', 1, {1: 'Инвентаризация', 2: 'Списание'})
    forma.dobavit('start', 'Начало периода', date(2000, 1, 1))
    forma.dobavit('end', 'Конец периода', date.today())
    filtry_tehniki(forma, baza)

    def parametry():
        znacheniya = forma.znacheniya()
        znacheniya['start'], znacheniya['end'] = period_otcheta(znacheniya['start'], znacheniya['end'])
        return znacheniya

    gruppa = blok(setka, True, vysota=68)
    blok(gruppa, vysota=20)
    knopka(gruppa, 'Сформировать отчёт', lambda: primenit(parametry()), fon=SINIY)
    return parametry


def put_k_pdf():
    from tkinter import Tk, filedialog

    glavnoe_okno = Tk()
    try:
        glavnoe_okno.withdraw()
        glavnoe_okno.attributes('-topmost', True)
        return filedialog.asksaveasfilename(
            parent=glavnoe_okno,
            title='Сохранение отчёта',
            defaultextension='.pdf',
            filetypes=[('PDF', '*.pdf')],
            initialfile='Отчёт_' + date.today().isoformat() + '.pdf',
        )
    finally:
        glavnoe_okno.destroy()
