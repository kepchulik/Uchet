import re
from collections import Counter
from datetime import date, datetime

STATUSY = ['На складе', 'В эксплуатации', 'В ремонте', 'Потеряно', 'Списано']
ETAPY = ['Принято в ремонт', 'В работе', 'Не подлежит ремонту']
ROLI = ['Сотрудник', 'Мастер', 'Специалист по учету']

SPRAVOCHNIKI = {
    'employee': ('Сотрудники', 'employee_id', {
        'surname': 'Фамилия', 'name': 'Имя', 'patron': 'Отчество',
        'date_of_birth': 'Дата рождения', 'position': 'Должность',
        'employee_role': 'Роль', 'room_id': 'Здание и кабинет',
    }),
    'building': ('Здания', 'building_id', {'address': 'Адрес здания'}),
    'room': ('Помещения', 'room_id', {
        'building_id': 'Здание', 'floor': 'Этаж',
        'room_number': 'Номер', 'room_type_id': 'Тип помещения',
    }),
    'equipment_type': ('Типы техники', 'type_id', {'type_name': 'Тип оборудования'}),
    'equipment_model': ('Модели', 'model_id', {
        'type_id': 'Тип оборудования', 'manufacturer': 'Производитель', 'model_name': 'Модель',
    }),
}

SVYAZI_FILTROV = {
    'employee': ('room', 'building_id', 'room_id'),
    'building': ('room', 'room_type_id', 'building_id'),
    'equipment_type': ('equipment_model', 'manufacturer', 'type_id'),
}


def tekst(znachenie):
    if znachenie is None:
        return ''
    if isinstance(znachenie, date):
        return znachenie.strftime('%d.%m.%Y')
    return str(znachenie)


def data_iz_stroki(znachenie):
    if isinstance(znachenie, date):
        return znachenie
    for format_daty in ('%d.%m.%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(znachenie, format_daty).date()
        except (ValueError, TypeError):
            continue
    raise ValueError('Укажите существующую дату в формате ДД.ММ.ГГГГ.')


def period_otcheta(nachalo, konets):
    nachalo = data_iz_stroki(nachalo)
    konets = data_iz_stroki(konets)
    if nachalo > konets:
        raise ValueError('Начало периода позже окончания.')
    return nachalo, konets


def proverit_remont(status, etap):
    if status == 'В ремонте' and not etap:
        raise ValueError('Укажите статус ремонта.')


def znacheniya_spravochnika(tablitsa, znacheniya):
    polya = SPRAVOCHNIKI[tablitsa][2]
    dannye = {pole: znacheniya[pole] for pole in polya}
    if tablitsa == 'employee':
        dannye['date_of_birth'] = data_iz_stroki(dannye['date_of_birth'])
    if tablitsa == 'room' and not re.fullmatch(r'-?[0-9]{1,3}', dannye['floor']):
        raise ValueError('Этаж должен быть целым числом.')
    return dannye


def stroka_spravochnika(tablitsa, stroka, nazvaniya):
    polya = SPRAVOCHNIKI[tablitsa][2]
    return [nazvaniya.get(pole, {}).get(stroka[pole], stroka[pole]) for pole in polya]


def poisk_v_spravochnike(tablitsa, dannye, nazvaniya, filtry):
    stroki = dannye[tablitsa]
    usloviya = {pole: znachenie for pole, znachenie in filtry.items() if znachenie is not None}
    zapros = (usloviya.pop('q', '') or '').casefold()
    if tablitsa in SVYAZI_FILTROV:
        istochnik, filtr, klyuch = SVYAZI_FILTROV[tablitsa]
        if filtr in usloviya:
            znachenie = usloviya.pop(filtr)
            kody = {zapis[klyuch] for zapis in dannye[istochnik] if zapis[filtr] == znachenie}
            stroki = [stroka for stroka in stroki if stroka[klyuch] in kody]

    naydeno = []
    for stroka in stroki:
        if any(stroka[pole] != znachenie for pole, znachenie in usloviya.items()):
            continue
        polya = stroka_spravochnika(tablitsa, stroka, nazvaniya)
        if zapros in ' '.join(map(tekst, polya)).casefold():
            naydeno.append(stroka)
    return naydeno


def proverit_nomera(znacheniya):
    obrazets = r'[a-zA-Zа-яА-ЯёЁ0-9][a-zA-Zа-яА-ЯёЁ0-9 ./_#()-]{0,49}'
    for pole in ('inventory_num', 'serial_num'):
        if not re.fullmatch(obrazets, znacheniya[pole]):
            raise ValueError('Номер должен начинаться с буквы или цифры. Максимум 50 символов.')


def proverit_parol(parol):
    if len(parol) < 8:
        raise ValueError('Пароль должен содержать минимум 8 символов.')


def sleduyushchiy_nomer(stroki, zdanie=0, stantsiya=1):
    naibolshiy = None
    prefiks = f'УД-{stantsiya}-' if stantsiya > 1 else 'ИНВ-'
    if zdanie:
        prefiks += f'З{zdanie}-'
    for stroka in stroki:
        nomer = stroka['inventory_num'].strip()
        if zdanie or stantsiya > 1:
            if not re.fullmatch(prefiks + r'[0-9]+', nomer.upper()):
                continue
        elif re.match(r'УД-|ИНВ-З[0-9]+-', nomer.upper()):
            continue
        sovpadenie = re.fullmatch(r'(.*?)([0-9]+)([^0-9]*)', nomer)
        if sovpadenie:
            nachalo, tsifry, konets = sovpadenie.groups()
            if len(nomer) == 50 and set(tsifry) == {'9'}:
                continue
            nomer = (int(tsifry), len(tsifry), nachalo, konets)
            if naibolshiy is None or nomer > naibolshiy:
                naibolshiy = nomer
    if naibolshiy is None:
        return prefiks + '001'
    chislo, shirina, nachalo, konets = naibolshiy
    return nachalo + str(chislo + 1).zfill(shirina) + konets


def podhodit(stroka, filtry):
    for pole in ('type_id', 'building_id', 'room_id', 'employee_id', 'status'):
        if filtry.get(pole) is not None and stroka[pole] != filtry[pole]:
            return False

    if filtry.get('q'):
        zapros = filtry['q'].casefold()
        polya = ('inventory_num', 'serial_num', 'model_name', 'manufacturer')
        if not any(zapros in tekst(stroka[pole]).casefold() for pole in polya):
            return False

    if not filtry.get('kind'):
        return True
    data = stroka['writeoff_date'] if filtry['kind'] == 2 else stroka['arrival_date']
    return bool(data) and filtry['start'] <= data <= filtry['end']


def po_statusam(stroki):
    return Counter(stroka['status'] for stroka in stroki)


def itogi(stroki):
    kolichestvo = po_statusam(stroki)
    return (
        f'Всего  {len(stroki)}      •      Потеряно  {kolichestvo["Потеряно"]}'
        f'      •      Списано  {kolichestvo["Списано"]}'
    )
