import dialogs
from reports import pdf
from rules import CAT, catalog_row, matches, next_inventory, show, totals
from widgets import (
    BLUE,
    INK,
    LIGHT,
    RED,
    SUB,
    WHITE,
    Table,
    box,
    btn,
    label,
    message,
    paragraph,
    scroll,
)


class Screens:
    def __init__(self, db, refresh):
        self.db = db
        self.refresh = refresh
        self.current_catalog = 'employee'
        self.pages = {
            'Оборудование': ('Реестр оборудования', self.assets),
            'Справочники': ('Справочники', self.catalog),
            'Отчёты': ('Параметры отчёта', self.reports),
            'Помощь': ('Руководство пользователя', self.help_page),
        }
        if not db.scope:
            self.pages['Пользователи'] = ('Управление пользователями', self.accounts)

    def assets(self, body):
        def search():
            dialogs.search(self.db, self.refresh, self.asset_table, apply=self.show_rows)

        def add():
            dialogs.draft(
                self.db, self.refresh, self.table.area, inventory_num=self.suggested_number
            )

        def erase():
            asset = self.table.chosen()

            def remove():
                self.db.erase(asset['equipment_id'], asset['revision'])
                self.refresh()

            message(f'Удалить ошибочное поступление {asset["inventory_num"]}?', remove)

        bar = box(body, h=40)
        btn(bar, 'Карточка', self.open_card)
        btn(bar, 'Добавить', add, bg=BLUE, c=WHITE)
        btn(bar, 'Поиск', search)
        btn(bar, 'Списать', lambda: self.open_card(write_off=True), c=RED)
        btn(bar, 'Удалить', erase, c=RED)
        self.results = box(body, True)
        self.show_rows({})

    def open_card(self, write_off=False):
        dialogs.card(self.db, self.refresh, self.table.chosen(), write_off)

    def show_rows(self, filters):
        available = self.db.assets()
        rows = [asset for asset in available if matches(asset, filters)]
        if not filters.get('kind'):
            self.suggested_number = next_inventory(available)

        self.results.clear_widgets()
        info = box(self.results, h=38)
        label(info, totals(rows), 36, 14, SUB, True)
        if filters.get('kind'):
            btn(info, 'Сохранить PDF', lambda: self.export(filters, rows), 170, BLUE, WHITE)
        elif filters:
            btn(info, 'Сбросить поиск', lambda: self.show_rows({}), 165, bg=LIGHT)

        self.table = self.asset_table(self.results, rows, self.open_card, filters.get('kind') == 2)

    def asset_table(self, parent, rows, action, write_off=False):
        keys = [
            'inventory_num',
            'serial_num',
            'type_name',
            'model_name',
            'person',
            'address',
            'room_number',
            'status',
        ]
        headers = ['Инв. №', 'Серийный №', 'Тип', 'Модель', 'Сотрудник', 'Здание', 'Каб.', 'Статус']
        if write_off:
            keys[2], keys[4] = 'writeoff_date', 'writeoff_reason'
            headers[2], headers[4] = 'Списано', 'Причина'

        return Table(
            parent,
            headers,
            rows,
            lambda row: [row[key] for key in keys],
            action,
            weights=[1, 1.1, 1, 1.6, 1.35, 1.4, 0.55, 1.1],
        )

    def catalog(self, body):
        table = self.current_catalog
        tabs = box(body, h=40)
        for name, (title, _, _) in CAT.items():

            def switch(name=name):
                self.current_catalog = name
                self.refresh()

            active = name == table
            btn(tabs, title, switch, bg=BLUE if active else WHITE, c=WHITE if active else INK)

        _, key, fields = CAT[table]
        bar = box(body, h=41)

        def render(row):
            return catalog_row(table, row, self.db.names)

        def make_table(parent, rows, action):
            widths = [1, 0.8, 1, 1, 1.3, 1.3, 1.8] if table == 'employee' else None
            return Table(parent, list(fields.values()), rows, render, action, widths)

        def search():
            dialogs.search(self.db, self.refresh, make_table, catalog=table)

        def add():
            dialogs.draft(self.db, self.refresh, self.table.area, table=table)

        def edit():
            dialogs.edit_catalog(self.db, self.refresh, table, self.table.chosen())

        def delete():
            row = self.table.chosen()

            def remove():
                self.db.catalog(table, row[key])
                self.refresh()

            message('Удалить запись?\n' + ' · '.join(map(show, render(row))), remove)

        btn(bar, 'Добавить', add, bg=BLUE, c=WHITE)
        btn(bar, 'Редактировать', edit)
        btn(bar, 'Поиск', search)
        btn(bar, 'Удалить', delete, c=RED)
        self.table = make_table(box(body, True), self.db.data[table], edit)

    def accounts(self, body):
        rows = self.db.accounts()
        names = self.db.names

        def edit():
            dialogs.account(self.db, self.refresh, self.table.chosen())

        def erase():
            account = self.table.chosen()

            def remove():
                self.db.account(account['user_id'], {}, delete=True)
                self.refresh()

            message(
                f'Удалить логин PostgreSQL {account["login"]}? Сотрудник останется в справочнике.',
                remove,
            )

        def render(row):
            return [
                row['login'],
                names['employee_id'][row['employee_id']],
                names['building_id'][row['building_id']],
                'Заблокирован' if row['is_blocked'] else 'Активен',
            ]

        bar = box(body, h=40)
        btn(bar, 'Создать', lambda: dialogs.account(self.db, self.refresh, {}), bg=BLUE, c=WHITE)
        btn(bar, 'Редактировать', edit)
        btn(bar, 'Удалить запись', erase, c=RED)
        headers = ['Логин', 'Сотрудник', 'Доступное здание', 'Состояние']
        self.table = Table(body, headers, rows, render, edit)

    def reports(self, body):
        submit = dialogs.report_filters(self.db, self.show_rows, body)
        self.results = box(body, True)
        submit()

    def export(self, filters, rows):
        path = dialogs.pdf_path()
        if not path:
            return
        if self.db.access() != self.db.scope:
            raise PermissionError('Права изменены.')
        title = 'Отчёт об инвентаризации оборудования'
        if filters['kind'] == 2:
            title = 'Отчёт о списании оборудования'
        params = [show(filters['start']) + ' — ' + show(filters['end'])]
        for key, default in [
            ('building_id', 'Все доступные здания'),
            ('room_id', 'Все помещения'),
            ('type_id', 'Все типы'),
            ('employee_id', 'Все сотрудники'),
        ]:
            params.append(self.db.names[key].get(filters[key], default))
        pdf(path, rows, title, params, self.db.user)
        message('Отчёт сохранён. Откройте PDF для печати.\n' + path)

    def help_page(self, body):
        area = scroll(body)
        for title, text in HELP:
            if title == 'Управление пользователями' and self.db.scope:
                continue
            label(area, title, 31, 18, INK, True)
            paragraph(area, text, 15, SUB)


HELP = [
    (
        'Карточка оборудования',
        'Нажмите на строку и выберите «Карточка» или нажмите на неё повторно. Справа находится история операций.',
    ),
    (
        'Поиск оборудования',
        'Нажмите «Поиск», введите часть номера или модели, выберите фильтры и нажмите «Найти». Результаты появятся ниже. Выберите строку и нажмите «Открыть карточку». Кнопка «Показать в реестре» применит условия к основному списку.',
    ),
    (
        'Поступление и выдача',
        'Добавьте тип и модель в справочниках. В реестре нажмите «Добавить», проверьте предложенный инвентарный номер, укажите серийный номер, дату и склад. Для выдачи откройте карточку, выберите «В эксплуатации», кабинет, ответственного и дату операции.',
    ),
    (
        'Перемещение',
        'Измените помещение или ответственного. Для другого здания выберите «На складе» и склад получателя. После передачи карточка будет доступна специалисту нового здания.',
    ),
    (
        'Ремонт и обслуживание',
        'Нажмите «Передать в ремонт», укажите мастера, причину и дату. Кабинет определяется по мастеру. Для возврата выберите «В эксплуатации», кабинет и получателя. Услуги без смены статуса вносите через «Обслуживание».',
    ),
    (
        'Потеря и списание',
        'Выберите «Потеряно» и дату обнаружения. При обнаружении техники оформите выдачу или возврат на склад. Для списания нужны дата, причина и подтверждение. Списанная карточка сохраняется. Удалить можно ошибочное поступление без дальнейших операций.',
    ),
    (
        'Справочники',
        'Создайте здание, его склад и кабинеты, затем сотрудников. Нажмите «Поиск» в нужном справочнике. Введите часть адреса, фамилии или должности, выберите фильтры и нажмите «Найти». Чтобы изменить запись, выделите строку и нажмите «Редактировать». Роль специалиста по учёту назначает администратор. Даты вводятся в формате ДД.ММ.ГГГГ.',
    ),
    (
        'Отчёты',
        'Укажите вид, период и фильтры, нажмите «Сформировать отчёт». Проверьте результат и выберите «Сохранить PDF». В графе наличия можно ставить отметки на распечатке.',
    ),
    (
        'Управление пользователями',
        'Присвойте сотруднику роль «Специалист по учету». В разделе «Пользователи» создайте логин и выберите здание. Для блокировки отредактируйте запись, установите флажок и сохраните.',
    ),
    ('Выход', 'Нажмите «Выйти» в нижней части боковой панели. Соединение с базой закроется.'),
]
