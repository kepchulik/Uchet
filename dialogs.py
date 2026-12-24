from datetime import date

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout

from rules import CAT, PHASES, ROLES, STATES, check_repair, matches, report_period, search_catalog
from widgets import (
    BLUE,
    INK,
    LIGHT,
    PALE,
    RED,
    SUB,
    WHITE,
    Form,
    box,
    btn,
    label,
    message,
    modal,
    paint,
    paragraph,
    put,
    rgb,
    scroll,
)


def read_only(widget):
    widget.disabled_color = rgb(SUB)
    widget.fill.rgba = rgb(LIGHT)
    widget.disabled = True


def catalog_fields(form, db, table, row):
    for key, title in CAT[table][2].items():
        hint = 'ДД.ММ.ГГГГ' if key == 'date_of_birth' else ''
        choices = db.names.get(key)
        restricted = key == 'employee_role' and db.scope
        if restricted and row.get(key) != ROLES[2]:
            choices = {role: role for role in ROLES if role != ROLES[2]}
        widget = form.add(key, title, row.get(key), choices, required=key != 'patron', hint=hint)
        if restricted and row.get(key) == ROLES[2]:
            read_only(widget)


def asset_fields(form, db, asset):
    form.add('inventory_num', 'Инвентарный номер', asset.get('inventory_num'))
    form.add('serial_num', 'Серийный номер', asset.get('serial_num'))
    form.add('model_id', 'Тип и модель', asset.get('model_id'), db.names['model_id'])


def draft(db, refresh, area, table=None, inventory_num=None):
    area.parent.scroll_y = 1
    if getattr(area, 'draft', False):
        return
    area.draft = True
    row = BoxLayout(orientation='vertical', size_hint_y=None, height=220, padding=9, spacing=6)
    area.add_widget(paint(row, PALE), index=len(area.children))
    form = Form(put(row, GridLayout(cols=4, spacing=6), 144))
    if table:
        catalog_fields(form, db, table, {})
    else:
        asset_fields(form, db, {'inventory_num': inventory_num})
        rooms = {
            room['room_id']: db.names['room_id'][room['room_id']]
            for room in db.data['room']
            if room['room_type_id'] == 2 and db.scope in (0, room['building_id'])
        }
        default_room = next(iter(rooms)) if len(rooms) == 1 else None
        form.add('room_id', 'Склад', default_room, rooms)
        form.add('arrival_date', 'Дата поступления', date.today())
        form.add('note', 'Примечание', required=False)

    def cancel():
        area.remove_widget(row)
        area.draft = False

    def save():
        try:
            values = form.values()
        except ValueError as error:
            popup, body = modal('Строка не сохранена', 540, 235)
            paragraph(body, str(error))
            actions = box(body, h=40)
            btn(actions, 'Отменить создание', lambda: (popup.dismiss(), cancel()))
            btn(actions, 'Продолжить ввод', popup.dismiss, bg=BLUE, c=WHITE)
            return
        if table:
            db.catalog(table, None, values)
        else:
            values.update(status=STATES[0], dt=values['arrival_date'])
            db.save({}, values)
        refresh()

    bar = box(row, h=40)
    box(bar)
    btn(bar, 'Отмена', cancel, 115)
    btn(bar, 'Сохранить новую строку', save, 228, BLUE, WHITE)


def card(db, refresh, asset, write_off=False):
    status = asset['status']
    if write_off and status == 'Списано':
        raise ValueError('Оборудование уже списано.')

    title = 'Списание • ' if write_off else 'Карточка • '
    popup, body = modal(title + asset['inventory_num'], 1090, 640)
    area = box(body, gap=18)
    left = box(area, True)
    left.size_hint_x = 0.64
    form = Form(scroll(left, 2))
    asset_fields(form, db, asset)
    form.add('arrival_date', 'Дата поступления', asset['arrival_date'])
    state = form.add('status', 'Статус', 'Списано' if write_off else status, db.names['status'])
    state.disabled = write_off

    rooms = {
        row['room_id']: db.names['room_id'][row['room_id']]
        for row in db.data['room']
        if db.scope in (0, row['building_id']) or row['room_type_id'] == 2
    }
    room = form.add('room_id', 'Здание и помещение', asset['room_id'], rooms)
    people = {
        row['employee_id']: db.names['employee_id'][row['employee_id']]
        + ' · '
        + row['employee_role']
        for row in db.data['employee']
    }
    person = form.add('employee_id', 'Ответственный / мастер', asset['employee_id'], people, False)

    right = box(area, True, pad=12, bg=WHITE)
    right.size_hint_x = 0.36
    label(right, 'История операций', 32, 18, INK, True)
    history = scroll(right)
    for entry in db.history(asset['equipment_id']):
        label(history, entry['dt'], 22, 13, BLUE, True)
        paragraph(history, entry['detail'], 14)

    bar = box(body, h=40)
    if status == 'Списано':
        form.add('dt', 'Дата списания', asset['writeoff_date'])
        form.add('note', 'Примечание', asset['note'], required=False)
        form.add('reason', 'Причина списания', asset['writeoff_reason'])
        if person.val is None:
            person.text = '—'
        for widget, _, _ in form.items.values():
            if hasattr(widget, 'val'):
                read_only(widget)
            else:
                widget.disabled_foreground_color = rgb(INK)
                widget.disabled = True
        btn(bar, 'Закрыть', popup.dismiss, bg=LIGHT)
        return

    form.add('dt', 'Дата операции', date.today())
    form.add('note', 'Примечание', asset['note'], required=False)
    reason = form.add('reason', 'Причина ремонта / списания', required=False)
    phase = form.add(
        'phase',
        'Статус ремонта',
        asset['repair_status'] or PHASES[0],
        {name: name for name in PHASES},
        False,
    )

    def toggle(selected):
        room.disabled = selected in ('В ремонте', 'Списано', 'Потеряно')
        person.disabled = selected not in ('В эксплуатации', 'В ремонте')
        reason.disabled = selected not in ('Списано', 'В ремонте') or selected == status
        phase.disabled = selected != 'В ремонте'
        if selected == 'В ремонте' and status != 'В ремонте':
            person.val = None
            person.text = 'Выберите мастера'
        if selected == 'В эксплуатации' and status == 'В ремонте':
            person.val = None
            person.text = 'Выберите сотрудника'

    state.after = toggle
    toggle(state.val)

    def repair():
        state.val = 'В ремонте'
        state.text = state.val
        toggle(state.val)

    def save():
        values = form.values()
        check_repair(values['status'], values['phase'])

        def commit():
            db.save(asset, values)
            popup.dismiss()
            refresh()

        message(
            f'Сохранить изменения для {asset["inventory_num"]}?\n'
            f'Статус — {values["status"]}\nДата — {values["dt"]}',
            commit,
        )

    btn(bar, 'Отмена', popup.dismiss, bg=LIGHT)
    if not write_off and status != 'Потеряно':
        btn(bar, 'Обслуживание', lambda: service(db, refresh, asset, popup))
        if status != 'В ремонте':
            btn(bar, 'Передать в ремонт', repair)
    btn(bar, 'Списать' if write_off else 'Сохранить', save, bg=RED if write_off else BLUE, c=WHITE)


def service(db, refresh, asset, card_popup):
    popup, body = modal('Техническое обслуживание', 580, 340)
    form = Form(body)
    form.add('dt', 'Дата обслуживания', date.today())
    form.add('description', 'Выполненные работы')

    def save():
        values = form.values()
        db.service(asset['equipment_id'], asset['revision'], values['dt'], values['description'])
        popup.dismiss()
        card_popup.dismiss()
        refresh()

    bar = box(body, h=40)
    btn(bar, 'Отмена', popup.dismiss)
    btn(bar, 'Сохранить', save, bg=BLUE, c=WHITE)


def edit_catalog(db, refresh, table, row):
    title, key, _ = CAT[table]
    popup, body = modal('Редактировать  /  ' + title, 810, 500)
    form = Form(scroll(body, 2))
    catalog_fields(form, db, table, row)

    def save():
        data = form.values()

        def commit():
            db.catalog(table, row[key], data)
            popup.dismiss()
            refresh()

        message('Сохранить изменения в справочнике?', commit)

    bar = box(body, h=40)
    btn(bar, 'Отмена', popup.dismiss, bg=LIGHT)
    btn(bar, 'Сохранить', save, bg=BLUE, c=WHITE)


def account(db, refresh, row):
    popup, body = modal('Учётная запись специалиста', 760, 450)
    form = Form(scroll(body, 2))
    form.add('login', 'Логин', row.get('login'), hint='Латинские буквы, цифры, _')
    hint = 'Оставьте пустым без изменений' if row else 'Минимум 8 символов'
    form.add('password', 'Пароль', required=not row, hint=hint)
    form.add('building_id', 'Доступное здание', row.get('building_id'), db.names['building_id'])
    specialists = {
        person['employee_id']: db.names['employee_id'][person['employee_id']]
        for person in db.data['employee']
        if person['employee_role'] == ROLES[2]
    }
    form.add('employee_id', 'Специалист по учёту', row.get('employee_id'), specialists)
    form.add('blocked', 'Временно заблокировать', row.get('is_blocked'), required=False)

    def save():
        values = form.values()

        def commit():
            db.account(row.get('user_id'), values)
            popup.dismiss()
            refresh()

        message('Сохранить учётную запись ' + values['login'] + '?', commit)

    bar = box(body, h=40)
    btn(bar, 'Отмена', popup.dismiss, bg=LIGHT)
    btn(bar, 'Сохранить', save, bg=BLUE, c=WHITE)


def location_filters(form, db, room_title, building_id=None):
    names = db.names
    buildings = names['building_id']
    if building_id:
        buildings = {building_id: buildings[building_id]}
    building = form.add('building_id', 'Здание', building_id, buildings, False)
    if building_id:
        read_only(building)
    choices = {}
    room = form.add('room_id', room_title, None, choices, False)

    def update_rooms(selected):
        choices.clear()
        for item in db.data['room']:
            if selected and item['building_id'] != selected:
                continue
            caption = item['room_number'] + ' · ' + names['room_type_id'][item['room_type_id']]
            if not selected:
                caption += ' · ' + buildings[item['building_id']]
            choices[item['room_id']] = caption
        if room.val not in choices:
            room.val = None
        room.text = choices.get(room.val, 'Не выбрано')

    building.after = update_rooms
    update_rooms(building_id)


def equipment_filters(form, db):
    location_filters(form, db, 'Кабинет', db.scope or None)
    form.add('type_id', 'Тип оборудования', None, db.names['type_id'], False)
    form.add('employee_id', 'Сотрудник', None, db.names['employee_id'], False)


def catalog_filters(form, db, table):
    names = db.names

    def options(source, key):
        values = {row[key] for row in db.data[source] if row[key] is not None}
        return {value: str(value) for value in sorted(values)}

    if table == 'employee':
        location_filters(form, db, 'Помещение')
        form.add('position', 'Должность', None, options(table, 'position'), False)
        form.add('employee_role', 'Роль', None, names['employee_role'], False)
    elif table == 'building':
        form.add('room_type_id', 'Тип помещения в здании', None, names['room_type_id'], False)
    elif table == 'room':
        form.add('building_id', 'Здание', None, names['building_id'], False)
        form.add('floor', 'Этаж', None, options(table, 'floor'), False)
        form.add('room_type_id', 'Тип помещения', None, names['room_type_id'], False)
    else:
        if table == 'equipment_model':
            form.add('type_id', 'Тип оборудования', None, names['type_id'], False)
        makers = options('equipment_model', 'manufacturer')
        form.add('manufacturer', 'Производитель', None, makers, False)


def search(db, refresh, make_table, catalog=None, apply=None):
    db.directories()
    if catalog:
        title = 'Поиск в справочнике «' + CAT[catalog][0] + '»'
        prompt = 'Поиск по всем столбцам'
    else:
        title = 'Поиск оборудования'
        prompt = 'Инв. №, серийный № или модель'

    popup, body = modal(title, 1170, 670)
    top = box(body, h=68)
    query = Form(top).add('q', prompt, required=False, hint='Введите текст для поиска')
    buttons = box(top, width=283, pad=[0, 27, 0, 0])
    form = Form(box(body, h=68))
    if catalog:
        catalog_filters(form, db, catalog)
    else:
        form.add('status', 'Статус', None, db.names['status'], False)
        equipment_filters(form, db)

    results = box(body, True)
    bar = box(body, h=40)
    count = label(bar, '', 38, 15, SUB, True)
    table = None

    def saved():
        popup.dismiss()
        refresh()

    def open_row():
        row = table.chosen()
        if catalog:
            edit_catalog(db, saved, catalog, row)
        else:
            card(db, saved, row)

    def criteria():
        return dict(form.values(), q=query.text.strip())

    def submit():
        nonlocal table
        filters = criteria()
        if catalog:
            rows = search_catalog(catalog, db.data, db.names, filters)
        else:
            rows = [row for row in db.assets() if matches(row, filters)]
        results.clear_widgets()
        table = make_table(results, rows, open_row)
        count.text = f'Найдено записей — {len(rows)}'
        open_button.disabled = not rows
        open_button.fill.rgba = rgb(BLUE if rows else LIGHT)

    def reset():
        query.text = ''
        for widget, _, _ in form.items.values():
            if not widget.disabled:
                widget.val = None
                widget.text = 'Не выбрано'
                if hasattr(widget, 'after'):
                    widget.after(None)
        submit()

    def apply_to_registry():
        apply(criteria())
        popup.dismiss()

    btn(buttons, 'Сбросить', reset, bg=LIGHT, h=40)
    find = btn(buttons, 'Найти', submit, bg=BLUE, c=WHITE, h=40)
    query.bind(on_text_validate=lambda *_: find.trigger_action(0))
    btn(bar, 'Закрыть', popup.dismiss, 130, bg=LIGHT)
    if apply:
        btn(bar, 'Показать в реестре', apply_to_registry, 190)
    action = 'Редактировать' if catalog else 'Открыть карточку'
    open_button = btn(bar, action, open_row, 184, BLUE, WHITE)
    open_button.disabled_color = rgb(SUB)
    submit()


def report_filters(db, apply, parent):
    grid = put(parent, GridLayout(cols=4, spacing=10), 148)
    form = Form(grid)
    form.add('kind', 'Вид отчёта', 1, {1: 'Инвентаризация', 2: 'Списание'})
    form.add('start', 'Начало периода', date(2000, 1, 1))
    form.add('end', 'Конец периода', date.today())
    equipment_filters(form, db)

    def submit():
        values = form.values()
        values['start'], values['end'] = report_period(values['start'], values['end'])
        apply(values)

    group = box(grid, True, h=68)
    box(group, h=20)
    btn(group, 'Сформировать отчёт', submit, bg=BLUE, c=WHITE)
    return submit


def pdf_path():
    from tkinter import Tk, filedialog

    root = Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        return filedialog.asksaveasfilename(
            parent=root,
            title='Сохранение отчёта',
            defaultextension='.pdf',
            filetypes=[('PDF', '*.pdf')],
            initialfile='Отчёт_' + date.today().isoformat() + '.pdf',
        )
    finally:
        root.destroy()
