from configparser import ConfigParser
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from rules import CAT, ROLES, STATES, catalog_values, check_numbers, check_password, day

BASE = Path(__file__).resolve().parent

ASSETS = """
    SELECT e.*, m.type_id, t.type_name, m.model_name, m.manufacturer,
           b.building_id, b.address, r.room_number,
           concat_ws(' ', p.surname, p.name, p.patron) AS person,
           w.writeoff_date, w.writeoff_reason, h.repair_status
    FROM equipment e
    JOIN equipment_model m USING (model_id)
    JOIN equipment_type t USING (type_id)
    JOIN room r ON r.room_id = e.room_id
    JOIN building b USING (building_id)
    LEFT JOIN employee p ON p.employee_id = e.employee_id
    LEFT JOIN write_off w ON w.equipment_id = e.equipment_id
    LEFT JOIN repair h ON h.equipment_id = e.equipment_id AND h.repair_end_date IS NULL
    ORDER BY e.inventory_num
"""

HISTORY = """
    SELECT movement_date AS dt,
           concat_ws(' · ', coalesce(new_status, 'Перемещение'),
                     address, room_number, surname, name) AS detail
    FROM movement
    JOIN room USING (room_id)
    JOIN building USING (building_id)
    LEFT JOIN employee USING (employee_id)
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT repair_start_date,
           concat_ws(' · ', 'Ремонт', surname, name, failure_reason, repair_status,
                     to_char(repair_end_date, 'DD.MM.YYYY'))
    FROM repair LEFT JOIN employee ON employee_id = master_id
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT service_date, 'Обслуживание · ' || description
    FROM maintenance WHERE equipment_id = %(i)s

    UNION ALL
    SELECT writeoff_date, 'Причина списания · ' || writeoff_reason
    FROM write_off WHERE equipment_id = %(i)s

    UNION ALL
    SELECT start_date, concat_ws(' · ', 'Выдача', surname, name, address,
                                 room_number, 'до ' || to_char(end_date, 'DD.MM.YYYY'))
    FROM operation
    JOIN employee USING (employee_id)
    JOIN room r ON r.room_id = operation.room_id
    JOIN building USING (building_id)
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT arrival_date, 'Поступление' FROM equipment WHERE equipment_id = %(i)s
    ORDER BY dt DESC
"""


class DB:
    def __init__(self, user, password, settings=None):
        cfg = ConfigParser()
        cfg.read(BASE / 'config.ini', encoding='utf-8-sig')
        if not user or not password:
            raise ValueError('Введите логин и пароль.')

        self.user = user.lower()
        self.c = psycopg.connect(
            **(settings or dict(cfg['database'])),
            user=self.user,
            password=password,
            require_auth='scram-sha-256',
            connect_timeout=5,
            autocommit=True,
            row_factory=dict_row,
            options='-c search_path=pg_catalog,public -c statement_timeout=12000 -c lock_timeout=4000',
        )
        try:
            self.scope = self.access()
        except Exception:
            self.close()
            raise

    def close(self):
        self.c.close()

    def access(self):
        scope = self.c.execute('SELECT vt.scope() AS n').fetchone()['n']
        if scope is None:
            raise PermissionError('Доступ закрыт. Войдите заново.')
        return scope

    def query(self, sql, args=None):
        if self.access() != self.scope:
            raise PermissionError('Права изменены. Войдите заново.')
        cursor = self.c.execute(sql, args)
        return cursor.fetchall() if cursor.description else []

    def directories(self):
        self.data = {}
        for table, (_, key, _) in CAT.items():
            self.data[table] = self.query(f'SELECT * FROM {table} ORDER BY {key}')
        self.data['room_type'] = self.query('SELECT * FROM room_type ORDER BY room_type_id')

        buildings = {r['building_id']: r['address'] for r in self.data['building']}
        room_types = {r['room_type_id']: r['type_name'] for r in self.data['room_type']}
        types = {r['type_id']: r['type_name'] for r in self.data['equipment_type']}
        self.names = {
            'building_id': buildings,
            'room_type_id': room_types,
            'room_id': {
                r['room_id']: (
                    f'{buildings[r["building_id"]]} · {r["room_number"]} '
                    f'({room_types[r["room_type_id"]]})'
                )
                for r in self.data['room']
            },
            'employee_id': {
                r['employee_id']: ' '.join(filter(None, (r['surname'], r['name'], r['patron'])))
                for r in self.data['employee']
            },
            'type_id': types,
            'model_id': {
                r['model_id']: types[r['type_id']] + ' · ' + r['model_name']
                for r in self.data['equipment_model']
            },
            'employee_role': {role: role for role in ROLES},
            'status': {status: status for status in STATES},
        }

    def catalog(self, table, pk, values=None):
        _, key, fields = CAT[table]
        if values is None:
            return self.query(f'DELETE FROM {table} WHERE {key}=%s', (pk,))

        data = catalog_values(table, values)
        if table == 'employee' and self.scope:
            previous = None
            if pk:
                rows = self.query('SELECT employee_role FROM employee WHERE employee_id=%s', (pk,))
                if not rows:
                    raise ValueError('Сотрудник уже удалён. Обновите справочник.')
                previous = rows[0]['employee_role']
            role = data['employee_role']
            if previous != role and ROLES[2] in (previous, role):
                raise ValueError('Назначать и снимать роль специалиста может только администратор.')
        if pk:
            assignments = ','.join(field + '=%s' for field in fields)
            sql = f'UPDATE {table} SET {assignments} WHERE {key}=%s'
            self.query(sql, [*data.values(), pk])
        else:
            columns = ','.join(fields)
            placeholders = ','.join(['%s'] * len(fields))
            sql = f'INSERT INTO {table} ({columns}) VALUES ({placeholders})'
            self.query(sql, list(data.values()))

    def assets(self):
        return self.query(ASSETS)

    def history(self, equipment_id):
        return self.query(HISTORY, {'i': equipment_id})

    def save(self, asset, values):
        check_numbers(values)
        args = [
            asset.get('equipment_id'),
            asset.get('revision'),
            values['inventory_num'],
            values['serial_num'],
            values['model_id'],
            day(values['arrival_date']),
            values.get('note'),
            values['room_id'],
            values.get('employee_id'),
            values['status'],
            day(values['dt']),
            values.get('reason'),
            values.get('phase'),
        ]
        placeholders = ','.join(['%s'] * len(args))
        return self.query(f'SELECT vt.save({placeholders}) AS id', args)[0]['id']

    def erase(self, equipment_id, revision):
        self.query('SELECT vt.erase(%s,%s)', (equipment_id, revision))

    def service(self, equipment_id, revision, dt, description):
        args = (equipment_id, revision, day(dt), description)
        self.query('SELECT vt.service(%s,%s,%s,%s)', args)

    def accounts(self):
        return self.query(
            'SELECT user_id,employee_id,building_id,login,is_blocked '
            'FROM user_account WHERE role_id=2 ORDER BY login'
        )

    def account(self, uid, values, delete=False):
        name = values.get('login', '').lower()
        password = values.get('password')
        hashed = None
        if password:
            check_password(password)
            hashed = self.c.pgconn.encrypt_password(
                password.encode(), name.encode(), b'scram-sha-256'
            ).decode()
        args = (
            uid,
            values.get('employee_id'),
            values.get('building_id'),
            name,
            hashed,
            values.get('blocked', False),
            delete,
        )
        self.query('SELECT vt.account(%s,%s,%s,%s,%s,%s,%s)', args)
