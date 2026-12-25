import hashlib
import json
from uuid import uuid4

from baza import KOREN
from psycopg.types.json import Jsonb

TABLITSY = {
    'room_type': 'room_type_id',
    'building': 'building_id',
    'room': 'room_id',
    'employee': 'employee_id',
    'equipment_type': 'type_id',
    'equipment_model': 'model_id',
    'equipment': 'equipment_id',
    'movement': 'movement_id',
    'operation': 'operation_id',
    'repair': 'repair_id',
    'maintenance': 'maintenance_id',
    'write_off': 'writeoff_id',
}
TABLITSY_ISTORII = {'movement', 'operation', 'repair', 'maintenance', 'write_off'}


class Konflikt(Exception):
    def __init__(self, klyuch, sleva, sprava, metka):
        self.klyuch = klyuch
        self.sleva = sleva
        self.sprava = sprava
        self.metka = metka
        super().__init__('Обе базы изменили одну запись — ' + klyuch)


def proverit_lokalnuyu(baza):
    rezultat = baza.execute("""
        SELECT to_regprocedure('vt.scope()') IS NOT NULL AS installed,
            to_regclass('vt.sync_state') IS NOT NULL AS paired,
            (has_schema_privilege(current_user, 'vt', 'CREATE')
             OR has_column_privilege(current_user, to_regclass('vt.sync_state'), 'marker', 'UPDATE')) AS can_setup
    """).fetchone()
    if not rezultat['installed'] or not rezultat['can_setup']:
        raise ValueError('Укажите локальную базу проекта и её владельца (обычно postgres).')
    return rezultat['paired']


def proverit_server(baza):
    return baza.execute("""
        SELECT current_database() AS name, current_user AS owner,
            current_setting('server_version') AS version,
            has_database_privilege(current_user,current_database(),'CREATE') AS can_setup,
            to_regnamespace('uchet_dlgx') IS NOT NULL AS present,
            EXISTS(SELECT FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
                   WHERE n.nspname='uchet_dlgx' AND r.rolname=current_user) AS owned
    """).fetchone()


def zablokirovat_tablitsy(baza, shema):
    tablitsy = ', '.join(f'{shema}.{imya}' for imya in TABLITSY)
    baza.execute(f'LOCK TABLE {tablitsy} IN SHARE ROW EXCLUSIVE MODE')


def snimok(baza, shema):
    zapros = ' UNION ALL '.join(
        f"SELECT '{imya}' AS name, jsonb_agg(to_jsonb(t) ORDER BY t.{pole_koda}) AS items "
        f'FROM {shema}.{imya} t'
        for imya, pole_koda in TABLITSY.items()
    )
    gruppy = {}
    for chast in baza.execute(zapros):
        imya = chast['name']
        gruppa = 'equipment' if imya in TABLITSY_ISTORII else imya
        for stroka in chast['items'] or []:
            klyuch = gruppa + '/' + str(stroka[TABLITSY[gruppa]])
            gruppy.setdefault(klyuch, {}).setdefault(imya, []).append(stroka)
    return gruppy


def kontrolnye_summy(gruppy):
    summy = {}
    for klyuch, gruppa in gruppy.items():
        dannye = json.dumps(gruppa, sort_keys=True, ensure_ascii=False).encode()
        summy[klyuch] = hashlib.sha256(dannye).hexdigest()
    return summy


def obedinit(predydushchie, sleva, sprava, resheniya):
    summy_sleva = kontrolnye_summy(sleva)
    summy_sprava = kontrolnye_summy(sprava)
    itog = {}
    otpravleno = polucheno = 0

    for klyuch in sorted(sleva.keys() | sprava.keys()):
        bylo = predydushchie.get(klyuch)
        lokalnaya = summy_sleva.get(klyuch)
        servernaya = summy_sprava.get(klyuch)
        if lokalnaya == servernaya:
            itog[klyuch] = sleva[klyuch]
            continue

        konflikt = bylo not in (lokalnaya, servernaya)
        if konflikt:
            metka = (klyuch, bylo, lokalnaya, servernaya)
            vybor = resheniya.get(metka)
            if vybor not in ('local', 'remote'):
                raise Konflikt(klyuch, sleva.get(klyuch), sprava.get(klyuch), metka)
        else:
            vybor = 'remote' if bylo == lokalnaya else 'local'

        if vybor == 'local':
            vybrano = sleva.get(klyuch)
            otpravleno += 1
        else:
            vybrano = sprava.get(klyuch)
            polucheno += 1
        if vybrano is None:
            continue
        if konflikt and 'equipment' in vybrano:
            versiya = max(baza[klyuch]['equipment'][0]['revision'] for baza in (sleva, sprava) if klyuch in baza)
            kartochka = dict(vybrano['equipment'][0], revision=versiya + 1)
            vybrano = dict(vybrano, equipment=[kartochka])
        itog[klyuch] = vybrano

    return itog, otpravleno, polucheno


def razlozhit_po_tablitsam(gruppy):
    rezultat = {imya: {} for imya in TABLITSY}
    for gruppa in gruppy.values():
        for imya, stroki in gruppa.items():
            for stroka in stroki:
                klyuch = stroka[TABLITSY[imya]]
                if klyuch in rezultat[imya]:
                    raise ValueError(f'Повторяется ключ в {imya}, строка {klyuch}. Обмен отменён.')
                rezultat[imya][klyuch] = stroka
    return rezultat


def dannye_vydachi(dannye, klyuch):
    kartochka = dannye['equipment'].get(klyuch, {})
    if kartochka.get('status') != 'В эксплуатации':
        return None
    sotrudnik = dannye['employee'].get(kartochka['employee_id'], {})
    pomeshcheniya = dannye['room']
    return (
        kartochka['employee_id'],
        pomeshcheniya.get(kartochka['room_id'], {}).get('building_id'),
        pomeshcheniya.get(sotrudnik.get('room_id'), {}).get('building_id'),
    )


def proverit_dannye(itog, sleva, sprava):
    nomera = set()
    for kartochka in itog['equipment'].values():
        nomer = kartochka['inventory_num'].strip().lower()
        if nomer in nomera:
            raise ValueError(
                f'Два устройства имеют номер {nomer}. Исправьте один из номеров и повторите обмен.'
            )
        nomera.add(nomer)
        klyuch = kartochka['equipment_id']
        vydacha = dannye_vydachi(itog, klyuch)
        if (
            vydacha
            and vydacha[1] != vydacha[2]
            and vydacha not in (dannye_vydachi(sleva, klyuch), dannye_vydachi(sprava, klyuch))
        ):
            raise ValueError(
                f'Ответственный и устройство {nomer} оказались в разных зданиях. Проверьте кабинет сотрудника и выдачу.'
            )
        if kartochka['status'] == 'В ремонте':
            master = itog['employee'].get(kartochka['employee_id'], {})
            if master.get('employee_role') != 'Мастер' or master.get('room_id') != kartochka['room_id']:
                raise ValueError(f'Проверьте мастера и кабинет ремонта у {nomer} в обеих базах.')


def primenit_izmeneniya(baza, shema, bylo, itog):

    def osvobodit_znacheniya(imya, pole):
        def klyuch(stroka):
            znachenie = stroka[pole]
            if imya == 'equipment':
                znachenie = znachenie.strip().lower()
            return stroka.get('building_id'), znachenie

        novye = {klyuch(stroka): kod for kod, stroka in itog[imya].items()}
        if len(novye) != len(itog[imya]):
            raise ValueError('Совпали номера помещений в одном здании или названия типов техники. Проверьте справочники.')
        zanyatye = {klyuch(stroka) for stroka in bylo[imya].values()} | novye.keys()
        for kod, stroka in bylo[imya].items():
            staroe = klyuch(stroka)
            if staroe not in novye or novye[staroe] == kod:
                continue
            vremennoe = uuid4().hex[:20]
            while (staroe[0], vremennoe) in zanyatye:
                vremennoe = uuid4().hex[:20]
            zanyatye.add((staroe[0], vremennoe))
            baza.execute(
                f'UPDATE {shema}.{imya} SET {pole}=%s WHERE {TABLITSY[imya]}=%s', (vremennoe, kod)
            )

    def udalit(imya):
        udalennye_kody = bylo[imya].keys() - itog[imya].keys()
        if udalennye_kody:
            pole_koda = TABLITSY[imya]
            zapros = f'DELETE FROM {shema}.{imya} WHERE {pole_koda} = ANY(%s)'
            baza.execute(zapros, (list(udalennye_kody),))

    def zapisat(imya, stroki, dobavit):
        if not stroki:
            return
        tablitsa = f'{shema}.{imya}'
        pole_koda = TABLITSY[imya]
        opisanie = baza.execute(f'SELECT * FROM {tablitsa} LIMIT 0').description
        polya = {stolbets.name for stolbets in opisanie}
        if any(set(stroka) != polya for stroka in stroki):
            raise ValueError(f'Структура таблицы {imya} не совпадает. Обмен отменён.')
        istochnik = f'jsonb_populate_recordset(NULL::{tablitsa}, %s)'
        if dobavit:
            baza.execute(f'INSERT INTO {tablitsa} SELECT * FROM {istochnik}', (Jsonb(stroki),))
        else:
            stolbtsy = [pole.replace('"', '""') for pole in sorted(polya - {pole_koda})]
            prisvaivaniya = ', '.join(f'"{pole}" = s."{pole}"' for pole in stolbtsy)
            baza.execute(
                f'UPDATE {tablitsa} t SET {prisvaivaniya} FROM {istochnik} s WHERE t.{pole_koda}=s.{pole_koda}',
                (Jsonb(stroki),),
            )

    kartochki = TABLITSY_ISTORII | {'equipment'}
    okonchaniya = {'operation': 'end_date', 'repair': 'repair_end_date'}
    otlozhennye = {}
    for imya in reversed(TABLITSY):
        if imya in kartochki:
            udalit(imya)

    osvobodit_znacheniya('room', 'room_number')
    osvobodit_znacheniya('equipment_type', 'type_name')
    osvobodit_znacheniya('equipment', 'inventory_num')

    for imya in TABLITSY:
        dobavlennye = []
        izmenennye = []
        for kod, stroka in itog[imya].items():
            prezhnyaya = bylo[imya].get(kod)
            if prezhnyaya is None:
                dobavlennye.append(stroka)
            elif stroka != prezhnyaya:
                izmenennye.append(stroka)

        if imya in ('room', 'employee'):
            otlozhennye[imya] = izmenennye
        else:
            if imya in okonchaniya:
                pole = okonchaniya[imya]
                zakrytye = [stroka for stroka in izmenennye if stroka[pole] is not None]
                zapisat(imya, zakrytye, dobavit=False)
                izmenennye = [stroka for stroka in izmenennye if stroka[pole] is None]
            zapisat(imya, izmenennye, dobavit=False)
        zapisat(imya, dobavlennye, dobavit=True)

    for imya in reversed(TABLITSY):
        if imya in otlozhennye:
            zapisat(imya, otlozhennye[imya], dobavit=False)
        if imya not in kartochki:
            udalit(imya)


def podgotovit_lokalnuyu(lokalnaya):
    with lokalnaya.transaction():
        if not proverit_lokalnuyu(lokalnaya):
            lokalnaya.execute("""
                CREATE TABLE vt.sync_state (
                    single boolean PRIMARY KEY DEFAULT true CHECK (single),
                    pair_id uuid NOT NULL,
                    marker uuid,
                    baseline jsonb,
                    last_sync timestamptz
                );
                REVOKE ALL ON vt.sync_state FROM PUBLIC, vt_admin, vt_staff
            """)
        lokalnaya.execute(
            'INSERT INTO vt.sync_state(pair_id) VALUES (%s) ON CONFLICT (single) DO NOTHING',
            (uuid4(),),
        )


def proverit_privyazku(server, privyazka):
    osnovnaya = server.execute('SELECT * FROM uchet_dlgx.sync_meta WHERE single FOR UPDATE').fetchone()
    if not osnovnaya or osnovnaya['format_version'] != 1:
        raise ValueError('Неизвестный формат обмена на сервере.')
    if privyazka.get('station'):
        if osnovnaya['pair_id'] != privyazka['main_pair']:
            raise ValueError('Подключена другая серверная база. Обмен отменён.')
        na_servere = server.execute("""
            SELECT * FROM uchet_dlgx.sync_clients
            WHERE client_id=%s AND station=%s FOR UPDATE
        """, (privyazka['pair_id'], privyazka['station'])).fetchone()
    else:
        na_servere = osnovnaya if osnovnaya['pair_id'] == privyazka['pair_id'] else None
    if not na_servere:
        raise ValueError('На сервере уже есть другая копия проекта. Перезапись отменена.')
    metka = privyazka['marker']
    obmen_prervan = na_servere['pending'] and na_servere['previous_marker'] == metka
    if na_servere['marker'] != metka and not obmen_prervan:
        raise ValueError(
            'Метки последнего обмена не совпали. Проверьте, не восстановлена ли одна из баз из старой копии. Обмен остановлен.'
        )
    return na_servere


def nastroit_kody(lokalnaya, stantsiya, tablitsy):
    nachalo = 1_000_000_000 + (stantsiya - 2) * 1_000_000
    konets = nachalo + 999_999
    for imya, pole in TABLITSY.items():
        if imya == 'room_type':
            continue
        if any(nachalo <= kod <= konets for kod in tablitsy[imya]):
            raise ValueError('На сервере уже есть записи с кодами нового компьютера. Подключение отменено.')
        lokalnaya.execute(
            f'ALTER SEQUENCE public.{imya}_{pole}_seq MINVALUE {nachalo} MAXVALUE {konets} '
            f'START WITH {nachalo} RESTART WITH {nachalo} NO CYCLE'
        )


def zagruzit_na_novyy_pk(lokalnaya, server):
    with lokalnaya.transaction(), server.transaction():
        osnovnaya = server.execute('SELECT * FROM uchet_dlgx.sync_meta WHERE single FOR UPDATE').fetchone()
        if not osnovnaya or osnovnaya['format_version'] != 1 or not osnovnaya['marker'] or osnovnaya['pending']:
            raise ValueError('Сначала завершите обмен на основном компьютере.')
        zablokirovat_tablitsy(server, 'uchet_dlgx')
        zablokirovat_tablitsy(lokalnaya, 'public')
        lokalnaya.execute('LOCK TABLE public.user_account IN SHARE ROW EXCLUSIVE MODE')
        if proverit_lokalnuyu(lokalnaya):
            raise ValueError('Настройки изменились. Повторите подключение.')
        mestnye = snimok(lokalnaya, 'public')
        dannye = snimok(server, 'uchet_dlgx')
        if not dannye:
            raise ValueError('На сервере нет данных. Загрузка отменена.')
        obrazets = '2f6aeea667b58809336d3d2e2d14affb1825013243fd209a7bef3850e43015ab'
        if kontrolnye_summy({'start': mestnye})['start'] != obrazets and mestnye != dannye:
            raise ValueError(
                'В локальной базе уже есть свои изменения. Чтобы их не потерять, подключение остановлено. '
                'Для новой установки настройте обмен сразу после создания базы.'
            )
        itog = razlozhit_po_tablitsam(dannye)
        for polzovatel in lokalnaya.execute('SELECT employee_id, building_id, role_id FROM public.user_account'):
            sotrudnik = itog['employee'].get(polzovatel['employee_id'])
            spetsialist = polzovatel['role_id'] == 2
            if not sotrudnik or (spetsialist and (
                sotrudnik['employee_role'] != 'Специалист по учету'
                or polzovatel['building_id'] not in itog['building']
            )):
                raise ValueError('На сервере нет сотрудника или здания для локального логина. Загрузка отменена.')
        proverit_dannye(itog, itog, itog)
        server.execute("""
            CREATE TABLE IF NOT EXISTS uchet_dlgx.sync_clients (
                client_id uuid PRIMARY KEY,
                station integer UNIQUE NOT NULL CHECK (station BETWEEN 2 AND 1001),
                marker uuid NOT NULL,
                previous_marker uuid,
                pending boolean NOT NULL DEFAULT false
            );
            REVOKE ALL ON uchet_dlgx.sync_clients FROM PUBLIC
        """)
        stantsiya = server.execute("""
            SELECT coalesce(max(station),1)+1 AS n FROM uchet_dlgx.sync_clients
        """).fetchone()['n']
        if stantsiya > 1001:
            raise ValueError('Нет свободных диапазонов кодов для нового компьютера.')
        nastroit_kody(lokalnaya, stantsiya, itog)
        if mestnye != dannye:
            bylo = razlozhit_po_tablitsam(mestnye)
            tolko_spravochniki = dict(itog)
            for imya in TABLITSY_ISTORII | {'equipment'}:
                tolko_spravochniki[imya] = {}
            primenit_izmeneniya(lokalnaya, 'public', bylo, tolko_spravochniki)
            primenit_izmeneniya(lokalnaya, 'public', tolko_spravochniki, itog)
        if snimok(lokalnaya, 'public') != dannye:
            raise ValueError('Контрольное сравнение не прошло. Загрузка отменена.')
        podgotovit_lokalnuyu(lokalnaya)
        lokalnaya.execute("""
            ALTER TABLE vt.sync_state ADD COLUMN station int, ADD COLUMN main_pair uuid,
                ADD COLUMN session_only boolean NOT NULL DEFAULT true;
            CREATE FUNCTION vt.station() RETURNS integer LANGUAGE sql STABLE SECURITY DEFINER
            SET search_path=pg_catalog,pg_temp AS $$ SELECT station FROM vt.sync_state WHERE single $$;
            REVOKE ALL ON FUNCTION vt.station() FROM PUBLIC;
            GRANT EXECUTE ON FUNCTION vt.station() TO vt_admin,vt_staff
        """)
        metka = uuid4()
        kod = lokalnaya.execute("""
            UPDATE vt.sync_state SET marker=%s, baseline=%s, last_sync=now(), station=%s, main_pair=%s
            WHERE single RETURNING pair_id
        """, (metka, Jsonb(kontrolnye_summy(dannye)), stantsiya, osnovnaya['pair_id'])).fetchone()['pair_id']
        server.execute("""
            INSERT INTO uchet_dlgx.sync_clients(client_id, station, marker) VALUES (%s,%s,%s)
        """, (kod, stantsiya, metka))
    return 0, len(dannye)


def podgotovit_server(server, kod_pary):
    skript = (KOREN / 'sql' / 'server.sql').read_text(encoding='utf-8')
    server.execute(skript, prepare=False)
    server.execute('INSERT INTO uchet_dlgx.sync_meta(pair_id) VALUES (%s)', (kod_pary,))


def perenesti_dannye(lokalnaya, server, privyazka, pervyy_zapusk, resheniya):
    server.execute("SET LOCAL uchet.exchange = 'on'")
    zablokirovat_tablitsy(server, 'uchet_dlgx')
    sprava = snimok(server, 'uchet_dlgx')
    zablokirovat_tablitsy(lokalnaya, 'public')
    sleva = snimok(lokalnaya, 'public')
    if not sleva or (not pervyy_zapusk and not sprava):
        raise ValueError('Пустой набор данных. Автоматическая очистка второй базы запрещена.')

    itog, otpravleno, polucheno = obedinit(privyazka['baseline'] or {}, sleva, sprava, resheniya)
    if otpravleno or polucheno or pervyy_zapusk:
        tablitsy = razlozhit_po_tablitsam(itog)
        mestnye = razlozhit_po_tablitsam(sleva)
        servernye = razlozhit_po_tablitsam(sprava)
        proverit_dannye(tablitsy, mestnye, servernye)
        primenit_izmeneniya(lokalnaya, 'public', mestnye, tablitsy)
        primenit_izmeneniya(server, 'uchet_dlgx', servernye, tablitsy)
        if snimok(lokalnaya, 'public') != itog or snimok(server, 'uchet_dlgx') != itog:
            raise ValueError('Контрольное сравнение не прошло. Обмен отменён.')
    return kontrolnye_summy(itog), otpravleno, polucheno


def sverit(lokalnaya, server, nastroit=False, resheniya=None):
    svedeniya = proverit_server(server)
    pervyy_zapusk = not svedeniya['present']
    if pervyy_zapusk:
        if not nastroit:
            raise ValueError('Запустите nastroyka.bat. Выберите пункт 3 (Обмен), затем пункт 2 (автоматический обмен).')
        if not svedeniya['can_setup']:
            raise ValueError('Для создания схемы uchet_dlgx требуется право CREATE в удалённой базе.')
        podgotovit_lokalnuyu(lokalnaya)
    elif svedeniya['owned'] and nastroit and not proverit_lokalnuyu(lokalnaya):
        return zagruzit_na_novyy_pk(lokalnaya, server)
    elif not svedeniya['owned'] or not proverit_lokalnuyu(lokalnaya):
        raise ValueError('Схема uchet_dlgx уже занята или эта локальная база не привязана к ней.')
    with lokalnaya.transaction():
        privyazka = lokalnaya.execute(
            'SELECT * FROM vt.sync_state WHERE single FOR UPDATE'
        ).fetchone()
        if not privyazka:
            raise ValueError('Не найдена привязка баз. Обмен отменён.')
        if pervyy_zapusk and privyazka['baseline'] is not None:
            raise ValueError('Локальная база уже связана с другим сервером. Проверьте config.ini.')
        with server.transaction():
            if pervyy_zapusk:
                podgotovit_server(server, privyazka['pair_id'])
            na_servere = proverit_privyazku(server, privyazka)
            if privyazka.get('station'):
                metadannye, pole = 'sync_clients', 'client_id'
            else:
                metadannye, pole = 'sync_meta', 'pair_id'
            novye_summy, otpravleno, polucheno = perenesti_dannye(
                lokalnaya, server, privyazka, pervyy_zapusk, resheniya or {}
            )
            metka = privyazka['marker']
            est_izmeneniya = privyazka['baseline'] != novye_summy or na_servere['marker'] != metka
            if est_izmeneniya:
                metka = uuid4()
                server.execute(
                    f'UPDATE uchet_dlgx.{metadannye} SET marker=%s, previous_marker=%s, pending=true WHERE {pole}=%s',
                    (metka, privyazka['marker'], privyazka['pair_id']),
                )
                lokalnaya.execute(
                    'UPDATE vt.sync_state SET marker=%s, baseline=%s, last_sync=now() WHERE single',
                    (metka, Jsonb(novye_summy)),
                )
    if est_izmeneniya or na_servere['pending']:
        server.execute(
            f'UPDATE uchet_dlgx.{metadannye} SET pending=false WHERE {pole}=%s AND marker=%s AND pending',
            (privyazka['pair_id'], metka),
        )
    return otpravleno, polucheno
