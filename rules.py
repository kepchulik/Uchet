import re
from datetime import date, datetime

STATES = ['На складе', 'В эксплуатации', 'В ремонте', 'Потеряно', 'Списано']
PHASES = ['Принято в ремонт', 'В работе', 'Не подлежит ремонту']
ROLES = ['Сотрудник', 'Мастер', 'Специалист по учету']

CAT = {
    'employee': (
        'Сотрудники',
        'employee_id',
        {
            'surname': 'Фамилия',
            'name': 'Имя',
            'patron': 'Отчество',
            'date_of_birth': 'Дата рождения',
            'position': 'Должность',
            'employee_role': 'Роль',
            'room_id': 'Здание и кабинет',
        },
    ),
    'building': (
        'Здания',
        'building_id',
        {
            'address': 'Адрес здания',
        },
    ),
    'room': (
        'Помещения',
        'room_id',
        {
            'building_id': 'Здание',
            'floor': 'Этаж',
            'room_number': 'Номер',
            'room_type_id': 'Тип помещения',
        },
    ),
    'equipment_type': (
        'Типы техники',
        'type_id',
        {
            'type_name': 'Тип оборудования',
        },
    ),
    'equipment_model': (
        'Модели',
        'model_id',
        {
            'type_id': 'Тип оборудования',
            'manufacturer': 'Производитель',
            'model_name': 'Модель',
        },
    ),
}


def show(x):
    if x is None:
        return ''
    if isinstance(x, date):
        return x.strftime('%d.%m.%Y')
    return str(x)


def day(s):
    if isinstance(s, date):
        return s
    for fmt in ('%d.%m.%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(s, fmt).date()
        except (ValueError, TypeError):
            continue
    raise ValueError('Укажите существующую дату в формате ДД.ММ.ГГГГ.')


def report_period(start, end):
    start = day(start)
    end = day(end)
    if start > end:
        raise ValueError('Начало периода позже окончания.')
    return start, end


def check_repair(status, phase):
    if status == 'В ремонте' and not phase:
        raise ValueError('Укажите статус ремонта.')


def catalog_values(table, values):
    fields = CAT[table][2]
    data = {field: values[field] for field in fields}
    if table == 'employee':
        data['date_of_birth'] = day(data['date_of_birth'])
    if table == 'room' and not re.fullmatch(r'-?[0-9]{1,3}', data['floor']):
        raise ValueError('Этаж должен быть целым числом.')
    return data


def catalog_row(table, row, names):
    return [names.get(key, {}).get(row[key], row[key]) for key in CAT[table][2]]


def search_catalog(table, data, names, filters):
    rows = data[table]
    query = (filters.get('q') or '').casefold()
    options = {k: v for k, v in filters.items() if k != 'q' and v is not None}
    if table == 'employee' and 'building_id' in options:
        building = options.pop('building_id')
        rooms = {r['room_id'] for r in data['room'] if r['building_id'] == building}
        rows = [r for r in rows if r['room_id'] in rooms]
    if table == 'building' and 'room_type_id' in options:
        room_type = options.pop('room_type_id')
        buildings = {r['building_id'] for r in data['room'] if r['room_type_id'] == room_type}
        rows = [r for r in rows if r['building_id'] in buildings]
    if table == 'equipment_type' and 'manufacturer' in options:
        maker = options.pop('manufacturer')
        types = {m['type_id'] for m in data['equipment_model'] if m['manufacturer'] == maker}
        rows = [r for r in rows if r['type_id'] in types]

    results = []
    for row in rows:
        if any(row[key] != value for key, value in options.items()):
            continue
        text = ' '.join(map(show, catalog_row(table, row, names)))
        if query in text.casefold():
            results.append(row)
    return results


def check_numbers(values):
    pattern = r'[a-zA-Zа-яА-ЯёЁ0-9][a-zA-Zа-яА-ЯёЁ0-9 ./_#()-]{0,49}'
    for key in ('inventory_num', 'serial_num'):
        if not re.fullmatch(pattern, values[key]):
            raise ValueError('Номер должен начинаться с буквы или цифры. Максимум 50 символов.')


def check_password(password):
    if len(password) < 8:
        raise ValueError('Пароль должен содержать минимум 8 символов.')


def next_inventory(rows):
    best = None
    for row in rows:
        match = re.fullmatch(r'(.*?)([0-9]+)([^0-9]*)', row['inventory_num'].strip())
        if match:
            prefix, digits, suffix = match.groups()
            candidate = (int(digits), len(digits), prefix, suffix)
            if best is None or candidate > best:
                best = candidate
    if best is None:
        return 'ИНВ-001'
    number, width, prefix, suffix = best
    return prefix + str(number + 1).zfill(width) + suffix


def matches(row, f):
    for key in ('type_id', 'building_id', 'room_id', 'employee_id', 'status'):
        if f.get(key) is not None and row[key] != f[key]:
            return False

    if f.get('q'):
        text = f['q'].casefold()
        fields = ('inventory_num', 'serial_num', 'model_name', 'manufacturer')
        if not any(text in show(row[key]).casefold() for key in fields):
            return False

    if f.get('kind'):
        dt = row['writeoff_date'] if f['kind'] == 2 else row['arrival_date']
        if not dt or not f['start'] <= dt <= f['end']:
            return False
    return True


def totals(rows):
    lost = sum(row['status'] == 'Потеряно' for row in rows)
    written_off = sum(row['status'] == 'Списано' for row in rows)
    return f'Всего  {len(rows)}      •      Потеряно  {lost}      •      Списано  {written_off}'
