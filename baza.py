import os
from collections import Counter
from configparser import ConfigParser, Error
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from pravila import (
    ROLI, SPRAVOCHNIKI, STATUSY, data_iz_stroki, proverit_nomera, proverit_parol, znacheniya_spravochnika,
)

KOREN = Path(__file__).resolve().parents[1]

TEHNIKA = """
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
        AND (%(scope)s = 0 OR p.room_id IN (SELECT room_id FROM room WHERE building_id=%(scope)s))
    LEFT JOIN write_off w ON w.equipment_id = e.equipment_id
    LEFT JOIN repair h ON h.equipment_id = e.equipment_id AND h.repair_end_date IS NULL
    WHERE (%(scope)s = 0 OR b.building_id = %(scope)s)
    ORDER BY e.inventory_num
"""

ISTORIYA = """
    WITH places AS (
        SELECT r.room_id, b.address, r.room_number
        FROM room r JOIN building b USING (building_id)
        WHERE %(scope)s=0 OR r.building_id=%(scope)s
    ), people AS (
        SELECT employee_id, surname, name FROM employee
        WHERE %(scope)s=0 OR room_id IN (SELECT room_id FROM places)
    )
    SELECT * FROM (
    SELECT movement_date AS dt,
           concat_ws(' · ', coalesce(new_status, 'Перемещение'),
                     coalesce(address,'Другое здание'), room_number, surname, name) AS detail
    FROM movement
    LEFT JOIN places USING (room_id)
    LEFT JOIN people USING (employee_id)
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT repair_start_date,
           concat_ws(' · ', 'Ремонт', surname, name, failure_reason, repair_status,
                     to_char(repair_end_date, 'DD.MM.YYYY'))
    FROM repair LEFT JOIN people ON employee_id = master_id
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT service_date, 'Обслуживание · ' || description
    FROM maintenance WHERE equipment_id = %(i)s

    UNION ALL
    SELECT writeoff_date, 'Причина списания · ' || writeoff_reason
    FROM write_off WHERE equipment_id = %(i)s

    UNION ALL
    SELECT start_date, concat_ws(' · ', 'Выдача', surname, name, coalesce(address,'Другое здание'),
                                 room_number, 'до ' || to_char(end_date, 'DD.MM.YYYY'))
    FROM operation
    LEFT JOIN people USING (employee_id)
    LEFT JOIN places USING (room_id)
    WHERE equipment_id = %(i)s

    UNION ALL
    SELECT arrival_date, 'Поступление' FROM equipment WHERE equipment_id = %(i)s
    ) events WHERE EXISTS (
        SELECT FROM equipment JOIN places USING(room_id) WHERE equipment_id=%(i)s
    )
    ORDER BY dt DESC
"""


def nastroyki():
    nabor = ConfigParser(interpolation=None)
    nabor['database'] = {'host': '127.0.0.1', 'port': '5432', 'dbname': 'uchet_tehniki_kurs'}
    fayl = os.getenv('UCHET_CONFIG')
    puti = [Path(fayl)] if fayl else [KOREN / 'remote.ini', KOREN / 'config.ini']
    for put in puti:
        if not fayl and not put.exists():
            continue
        try:
            with put.open(encoding='utf-8-sig') as potok:
                nabor.read_file(potok)
        except (Error, OSError, UnicodeError):
            raise ValueError(f'Не удалось прочитать {put.name}. Проверьте настройки базы.') from None
    return nabor


def parametry(nabor, razdel):
    baza = nabor[razdel]
    dannye = {imya: baza[imya] for imya in ('host', 'port', 'dbname')}
    if razdel != 'remote':
        return dannye

    rezhim = baza.get('sslmode', 'require')
    mestnyy_test = rezhim == 'disable' and baza['host'] in ('127.0.0.1', '::1')
    if not mestnyy_test and rezhim not in ('require', 'verify-ca', 'verify-full'):
        raise ValueError('Укажите sslmode=require или verify-full для удалённого сервера.')
    dannye.update(sslmode=rezhim, user=baza['user'])
    if baza.get('sslrootcert'):
        dannye['sslrootcert'] = str(KOREN / baza['sslrootcert'])
    return dannye


def podklyuchit(nabor, parol, udalennaya, login=None):
    if not parol:
        raise ValueError('Введите пароль PostgreSQL.')
    dannye = parametry(nabor, 'remote' if udalennaya else 'database')
    shema = 'uchet_dlgx' if udalennaya else 'public'
    if not udalennaya:
        dannye['user'] = login or nabor.get('sync', 'local_user', fallback='postgres')
    return psycopg.connect(
        **dannye, password=parol, connect_timeout=4, application_name='uchet',
        keepalives=1, keepalives_idle=5, keepalives_interval=2, keepalives_count=3,
        autocommit=True, row_factory=dict_row,
        options=f'-c search_path=pg_catalog,{shema},pg_temp -c statement_timeout=30000 '
                '-c lock_timeout=4000 -c idle_in_transaction_session_timeout=60000',
    )


def chitat_spravochniki(soedinenie, zdanie):
    tablitsy = {imya: klyuch for imya, (_, klyuch, _) in SPRAVOCHNIKI.items()}
    tablitsy['room_type'] = 'room_type_id'
    po_zdaniyu = ' WHERE building_id=%(scope)s'
    ogranicheniya = {
        'building': po_zdaniyu,
        'room': po_zdaniyu,
        'employee': f' WHERE room_id IN (SELECT room_id FROM room{po_zdaniyu})',
    }
    zaprosy = []
    for imya, klyuch in tablitsy.items():
        uslovie = ogranicheniya.get(imya, '') if zdanie else ''
        zaprosy.append(f'SELECT * FROM {imya}{uslovie} ORDER BY {klyuch}')

    dannye = {}
    with psycopg.ClientCursor(soedinenie) as kursor:
        kursor.execute('; '.join(zaprosy), {'scope': zdanie} if zdanie else None)
        for imya in tablitsy:
            dannye[imya] = kursor.fetchall()
            kursor.nextset()
    return dannye


class Baza:
    na_servere = False

    def __init__(self, login, parol, nastroyki_bazy=None):
        if not login or not parol:
            raise ValueError('Введите логин и пароль.')

        self.svyaz = None
        self.login = login.lower()
        self.soedinenie = psycopg.connect(
            **(nastroyki_bazy or parametry(nastroyki(), 'database')),
            user=self.login, password=parol, require_auth='scram-sha-256',
            connect_timeout=5, autocommit=True, row_factory=dict_row,
            options='-c search_path=pg_catalog,public -c statement_timeout=12000 -c lock_timeout=4000',
        )
        try:
            self.zdanie = self.dostup()
            self.stantsiya = 1
            if self.soedinenie.execute("SELECT to_regprocedure('vt.station()') AS f").fetchone()['f']:
                self.stantsiya = self.soedinenie.execute('SELECT vt.station() AS n').fetchone()['n']
            proverka = self.soedinenie.execute(
                "SELECT to_regprocedure('vt.transfer_warehouses()') IS NOT NULL AS ready"
            ).fetchone()
            if not proverka['ready']:
                raise ValueError('Один раз запустите nastroyka.bat и выберите «Обновить базу».')
        except Exception:
            self.zakryt()
            raise

    def zakryt(self):
        self.soedinenie.close()

    def dostup(self):
        zdanie = self.soedinenie.execute('SELECT vt.scope() AS n').fetchone()['n']
        if zdanie is None:
            raise PermissionError('Доступ закрыт. Войдите заново.')
        return zdanie

    def proverit_dostup(self):
        if self.dostup() != self.zdanie:
            raise PermissionError('Права изменены. Войдите заново.')

    def zapros(self, tekst, argumenty=None):
        self.proverit_dostup()
        kursor = self.soedinenie.execute(tekst, argumenty)
        return kursor.fetchall() if kursor.description else []

    def stroki_spravochnikov(self):
        return chitat_spravochniki(self.soedinenie, self.zdanie)

    def sklady_peredachi(self):
        sklady = self.zapros('SELECT * FROM vt.transfer_warehouses()')
        return {sklad['room_id']: f'{sklad["address"]} · {sklad["room_number"]} · Склад' for sklad in sklady}

    def spravochniki(self):
        self.proverit_dostup()
        self.dannye = self.stroki_spravochnikov()
        zdaniya = {zdanie['building_id']: zdanie['address'] for zdanie in self.dannye['building']}
        tipy_komnat = {tip['room_type_id']: tip['type_name'] for tip in self.dannye['room_type']}
        tipy_tehniki = {tip['type_id']: tip['type_name'] for tip in self.dannye['equipment_type']}

        komnaty = {}
        for komnata in self.dannye['room']:
            adres = zdaniya[komnata['building_id']]
            tip = tipy_komnat[komnata['room_type_id']]
            komnaty[komnata['room_id']] = f'{adres} · {komnata["room_number"]} ({tip})'

        sotrudniki = {}
        for sotrudnik in self.dannye['employee']:
            fio = (sotrudnik['surname'], sotrudnik['name'], sotrudnik['patron'])
            sotrudniki[sotrudnik['employee_id']] = ' '.join(filter(None, fio))

        modeli = {}
        for model in self.dannye['equipment_model']:
            modeli[model['model_id']] = tipy_tehniki[model['type_id']] + ' · ' + model['model_name']
        povtory = Counter(nazvanie.casefold() for nazvanie in modeli.values())
        for model in self.dannye['equipment_model']:
            kod = model['model_id']
            if povtory[modeli[kod].casefold()] > 1:
                modeli[kod] += ' · ' + model['manufacturer']
        for nazvaniya in (sotrudniki, modeli):
            povtory = Counter(nazvaniya.values())
            for kod, nazvanie in nazvaniya.items():
                if povtory[nazvanie] > 1:
                    nazvaniya[kod] += f' · № {kod}'
        self.nazvaniya = {
            'building_id': zdaniya, 'room_type_id': tipy_komnat, 'room_id': komnaty,
            'employee_id': sotrudniki, 'type_id': tipy_tehniki, 'model_id': modeli,
            'employee_role': {rol: rol for rol in ROLI}, 'status': {status: status for status in STATUSY},
        }

    def posle_zapisi(self):
        if self.svyaz:
            self.svyaz.otpravit_izmeneniya()

    def spravochnik(self, tablitsa, kod, znacheniya=None, ishodnaya=None):
        if tablitsa not in SPRAVOCHNIKI:
            raise ValueError('Неизвестный справочник.')
        _, klyuch, polya = SPRAVOCHNIKI[tablitsa]
        rezultat = None
        with self.soedinenie.transaction():
            prezhnyaya = None
            if kod is not None:
                stroki = self.zapros(f'SELECT * FROM {tablitsa} WHERE {klyuch}=%s FOR UPDATE', (kod,))
                if not stroki or (ishodnaya is not None and stroki[0] != ishodnaya):
                    raise ValueError('Запись уже изменена или удалена. Обновите справочник.')
                prezhnyaya = stroki[0]
            if znacheniya is None:
                rezultat = self.zapros(f'DELETE FROM {tablitsa} WHERE {klyuch}=%s', (kod,))
            else:
                dannye = znacheniya_spravochnika(tablitsa, znacheniya)
                if self.zdanie:
                    self._proverit_prava(tablitsa, dannye, prezhnyaya)
                self._proverit_povtor(tablitsa, kod, dannye)
                if tablitsa == 'employee' and prezhnyaya and dannye['room_id'] != prezhnyaya['room_id']:
                    if self.zapros("""
                        SELECT 1 FROM equipment e JOIN room r ON r.room_id=e.room_id
                        WHERE e.employee_id=%s AND e.status='В эксплуатации'
                        AND r.building_id<>(SELECT building_id FROM room WHERE room_id=%s) LIMIT 1
                    """, (kod, dannye['room_id'])):
                        raise ValueError('Перед переводом сотрудника в другое здание передайте его технику другому сотруднику или верните на склад.')
                if kod is None:
                    metki = ','.join(['%s'] * len(polya))
                    zapros = f'INSERT INTO {tablitsa} ({",".join(polya)}) VALUES ({metki})'
                    self.zapros(zapros, list(dannye.values()))
                else:
                    izmeneniya = ','.join(f'{pole}=%s' for pole in polya)
                    zapros = f'UPDATE {tablitsa} SET {izmeneniya} WHERE {klyuch}=%s'
                    self.zapros(zapros, [*dannye.values(), kod])
        self.posle_zapisi()
        return rezultat

    def _proverit_povtor(self, tablitsa, kod, dannye):
        _, klyuch, polya = SPRAVOCHNIKI[tablitsa]
        if tablitsa == 'room':
            polya = ('building_id', 'room_number')

        def priznaki(stroka):
            return tuple(' '.join(str(stroka[pole]).split()).casefold() if stroka[pole] is not None else None
                         for pole in polya)

        self.zapros('SELECT pg_advisory_xact_lock(1908, hashtext(%s))', (tablitsa,))
        novye = priznaki(dannye)
        for zapis in self.zapros(f'SELECT * FROM {tablitsa}'):
            if zapis[klyuch] != kod and priznaki(zapis) == novye:
                if tablitsa == 'room':
                    raise ValueError('В этом здании уже есть помещение с таким номером.')
                raise ValueError('Такая запись уже есть в справочнике. Проверьте введённые данные.')

    def _proverit_prava(self, tablitsa, dannye, prezhnyaya):
        if tablitsa == 'building' and prezhnyaya is None:
            raise ValueError('Здания добавляет администратор.')
        if tablitsa == 'room' and dannye['building_id'] != self.zdanie:
            raise ValueError('Укажите своё здание.')
        if tablitsa == 'employee':
            if not self.zapros(
                'SELECT room_id FROM room WHERE room_id=%s AND building_id=%s FOR SHARE',
                (dannye['room_id'], self.zdanie),
            ):
                raise ValueError('Выберите помещение в своём здании.')
            staraya_rol = prezhnyaya['employee_role'] if prezhnyaya else None
            novaya_rol = dannye['employee_role']
            if staraya_rol != novaya_rol and ROLI[2] in (staraya_rol, novaya_rol):
                raise ValueError('Назначать и снимать роль специалиста может только администратор.')

    def tehnika(self):
        return self.zapros(TEHNIKA, {'scope': self.zdanie})

    def istoriya(self, kod):
        return self.zapros(ISTORIYA, {'i': kod, 'scope': self.zdanie})

    def sohranit(self, kartochka, znacheniya):
        proverit_nomera(znacheniya)
        postuplenie = data_iz_stroki(znacheniya['arrival_date'])
        if kartochka and (not kartochka.get('arrival_date') or postuplenie > kartochka['arrival_date']):
            sobytiya = self.zapros(ISTORIYA, {'i': kartochka['equipment_id'], 'scope': self.zdanie})
            if any(s['dt'] < postuplenie and s['detail'] != 'Поступление' for s in sobytiya):
                raise ValueError('Дата поступления не может быть позже первой операции с оборудованием.')
        argumenty = (
            kartochka.get('equipment_id'), kartochka.get('revision'),
            znacheniya['inventory_num'], znacheniya['serial_num'], znacheniya['model_id'],
            postuplenie, znacheniya.get('note'),
            znacheniya['room_id'], znacheniya.get('employee_id'), znacheniya['status'],
            data_iz_stroki(znacheniya['dt']), znacheniya.get('reason'), znacheniya.get('phase'),
        )
        metki = ','.join(['%s'] * len(argumenty))
        with self.soedinenie.transaction():
            if znacheniya['status'] == 'В эксплуатации' and znacheniya.get('employee_id'):
                self.zapros('SELECT employee_id FROM employee WHERE employee_id=%s FOR SHARE',
                           (znacheniya['employee_id'],))
            kod = self.zapros(f'SELECT vt.save({metki}) AS id', argumenty)[0]['id']
        self.posle_zapisi()
        return kod

    def udalit(self, kod, versiya):
        self.zapros('SELECT vt.erase(%s,%s)', (kod, versiya))
        self.posle_zapisi()

    def obsluzhivanie(self, kod, versiya, data, opisanie):
        argumenty = (kod, versiya, data_iz_stroki(data), opisanie)
        self.zapros('SELECT vt.service(%s,%s,%s,%s)', argumenty)
        self.posle_zapisi()

    def polzovateli(self):
        return self.zapros(
            'SELECT user_id,employee_id,building_id,login,is_blocked '
            'FROM user_account WHERE role_id=2 ORDER BY login'
        )

    def polzovatel(self, kod, znacheniya, udalit=False, ishodnaya=None):
        login = znacheniya.get('login', '').lower()
        parol = znacheniya.get('password')
        hesh = None
        if parol:
            proverit_parol(parol)
            soedinenie = self.soedinenie.pgconn
            hesh = soedinenie.encrypt_password(parol.encode(), login.encode(), b'scram-sha-256').decode()
        argumenty = (
            kod, znacheniya.get('employee_id'), znacheniya.get('building_id'),
            login, hesh, znacheniya.get('blocked', False), udalit,
        )
        with self.soedinenie.transaction():
            if kod is not None:
                self.zapros('SELECT pg_advisory_xact_lock(1907, %s::integer)', (kod,))
                if ishodnaya is not None and (ishodnaya.get('user_id') != kod or ishodnaya not in self.polzovateli()):
                    raise ValueError('Учётная запись уже изменена или удалена. Откройте раздел «Пользователи» заново.')
            self.zapros('SELECT vt.account(%s,%s,%s,%s,%s,%s,%s)', argumenty)
