import re
import secrets
from configparser import ConfigParser
from datetime import datetime
from getpass import getpass

import psycopg
from psycopg import sql

import svyaz
from baza import KOREN, nastroyki, podklyuchit
from obmen import TABLITSY, Konflikt, proverit_lokalnuyu, proverit_server, sverit
from pravila import data_iz_stroki, tekst


def vybrat_punkt(*punkty):
    for nomer, nazvanie in enumerate(punkty, start=1):
        print(f'{nomer}. {nazvanie}')
    print('0. Выйти')
    return input('Ваш выбор: ').strip()


def zapustit():
    print('Учёт техники. Перед настройкой закройте приложение.')
    vybor = vybrat_punkt('Создать локальную базу', 'Обновить базу', 'Обмен')
    if vybor == '0':
        return 0
    if vybor == '2':
        return obnovit()
    nabor = nastroyki()
    if vybor == '1':
        print('Локальная база', nabor['database']['dbname'])
        sozdat_bazu(nabor, getpass('Пароль локального PostgreSQL (postgres): '))
        return 0
    if vybor == '3':
        if 'remote' not in nabor:
            ukazat_server()
            nabor = nastroyki()
        return menyu(nabor)
    raise ValueError('Выберите пункт меню от 0 до 3.')


def nastroit():
    try:
        return zapustit()
    except (KeyboardInterrupt, EOFError):
        print('Настройка прервана.')
    except (psycopg.Error, ValueError, OSError, KeyError) as oshibka:
        print(svyaz.obyasnit(oshibka))
    return 1


def podgotovit_bazu(adres, parol):
    imya = adres['dbname']
    if adres['host'] not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('Установщик создаёт базу только на этом компьютере.')
    if not imya or len(imya.encode()) > 63 or imya.lower() in ('postgres', 'template0', 'template1'):
        raise ValueError('Проверьте имя локальной базы в config.ini.')

    sluzhebnaya = {'database': dict(adres, dbname='postgres')}
    with podklyuchit(sluzhebnaya, parol, False, 'postgres') as server:
        if server.execute('SELECT 1 FROM pg_database WHERE datname=%s', (imya,)).fetchone():
            return
        proverit_roli(server)
        server.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(imya)))


def proverit_roli(baza):
    if baza.execute("""
        SELECT 1 FROM pg_roles WHERE rolname IN
        ('vt_admin', 'vt_staff', 'ivanov_admin', 'petrov_uchet')
    """).fetchone():
        raise ValueError('В PostgreSQL уже есть роли проекта. Проверьте имя существующей базы.')


def sozdat_bazu(nabor, parol):
    skript = (KOREN / 'sql' / '01_install.sql').read_text(encoding='utf-8-sig')
    podgotovit_bazu(nabor['database'], parol)
    with podklyuchit(nabor, parol, False, 'postgres') as baza:
        if baza.execute("""
            SELECT 1 WHERE to_regclass('public.user_account') IS NOT NULL
            AND to_regclass('public.equipment') IS NOT NULL
            AND to_regprocedure('vt.scope()') IS NOT NULL
        """).fetchone():
            print('База учёта уже установлена. Ничего не изменено. Откройте start.bat.')
            return

        if baza.execute("""
            SELECT 1 FROM pg_namespace WHERE nspname !~ '^pg_'
                AND nspname NOT IN ('public', 'information_schema')
            UNION ALL SELECT 1 FROM pg_class WHERE relnamespace='public'::regnamespace
            UNION ALL SELECT 1 FROM pg_proc WHERE pronamespace='public'::regnamespace
            UNION ALL SELECT 1 FROM pg_type WHERE typnamespace='public'::regnamespace
            LIMIT 1
        """).fetchone():
            raise ValueError('В базе уже есть объекты. Для установки нужна пустая база.')

        proverit_roli(baza)
        baza.execute(skript, prepare=False)
        zapisi = baza.execute('SELECT * FROM pg_temp.first_login ORDER BY login_name').fetchall()

    print('База установлена. Сохраните пароли в надёжном месте. Они выводятся только один раз.')
    for zapis in zapisi:
        print(zapis['login_name'], zapis['initial_password'])
    print('Если база уже есть на сервере, до ввода данных запустите nastroyka.bat и выберите 3, затем 2 или 4.')
    print('Для входа откройте start.bat.')


def proverit_bazu(baza):
    proverka = baza.execute("""
        SELECT to_regprocedure('vt.scope()') IS NOT NULL
            AND to_regprocedure('vt.allowed(integer)') IS NOT NULL
            AND to_regclass('public.user_account') IS NOT NULL
            AND to_regclass('public.movement') IS NOT NULL
            AND to_regclass('public.equipment') IS NOT NULL AS installed,
            current_user='postgres' AND r.rolsuper AS owner
        FROM pg_roles r WHERE r.rolname=current_user
    """).fetchone()
    if not proverka or not proverka['installed']:
        raise ValueError('В config.ini должна быть указана существующая локальная база учёта техники.')
    if not proverka['owner']:
        raise ValueError('Для обновления войдите под локальным postgres.')


def nayti_propusk(baza):
    return baza.execute("""
        SELECT e.equipment_id, e.room_id, e.employee_id, e.revision, o.end_date, current_date AS today
        FROM public.equipment e JOIN public.operation o USING(equipment_id)
        WHERE e.equipment_id=5 AND e.inventory_num='ИНВ-005' AND e.serial_num='SN-005'
            AND e.status='Потеряно' AND e.room_id=1 AND e.employee_id=1 AND e.model_id=2
            AND e.arrival_date=DATE '2026-10-31' AND e.revision=1
            AND o.operation_id=4 AND o.start_date=e.arrival_date AND o.end_date=o.start_date
            AND o.room_id=e.room_id AND o.employee_id=e.employee_id
            AND NOT EXISTS (SELECT FROM public.operation WHERE equipment_id=e.equipment_id AND operation_id<>o.operation_id)
            AND NOT EXISTS (SELECT FROM public.movement WHERE equipment_id=e.equipment_id)
            AND NOT EXISTS (SELECT FROM public.maintenance WHERE equipment_id=e.equipment_id)
            AND NOT EXISTS (SELECT FROM public.repair WHERE equipment_id=e.equipment_id)
            AND NOT EXISTS (SELECT FROM public.write_off WHERE equipment_id=e.equipment_id)
    """).fetchone()


def vybrat_datu(stroka):
    if not stroka:
        return None
    print('У демонстрационной карточки ИНВ-005 нет события «Потеряно».')
    print('Точная дата потери в исходной базе не указана.')
    print('Дата окончания выдачи', tekst(stroka['end_date']))
    print('Введите ДА, чтобы использовать эту дату, другую дату в формате ДД.ММ.ГГГГ или 0 для пропуска.')
    while True:
        otvet = input('Ваш выбор: ').strip().upper()
        if otvet == '0':
            return None
        try:
            data_poteri = stroka['end_date'] if otvet == 'ДА' else data_iz_stroki(otvet)
        except ValueError:
            print('Введите ДА, дату или 0.')
            continue
        if stroka['end_date'] <= data_poteri <= stroka['today']:
            return data_poteri
        print('Дата должна быть не раньше окончания выдачи и не позже сегодняшнего дня.')


def dobavit_poteryu(baza, stroka, data_poteri):
    baza.execute("""
        LOCK TABLE public.equipment, public.movement, public.operation, public.maintenance,
                   public.repair, public.write_off IN SHARE ROW EXCLUSIVE MODE
    """)
    if nayti_propusk(baza) != stroka:
        raise ValueError('Данные карточки изменились. Закройте приложение и повторите обновление.')
    kod = stroka['equipment_id']
    baza.execute("""
        INSERT INTO public.movement(room_id,employee_id,equipment_id,movement_date,new_status)
        VALUES (%s,%s,%s,%s,'Потеряно')
    """, (stroka['room_id'], stroka['employee_id'], kod, data_poteri))
    baza.execute('UPDATE public.equipment SET revision=revision+1 WHERE equipment_id=%s', (kod,))


def obnovit():
    nabor = nastroyki()
    print('Обновление доступа к справочникам. Закройте программу перед продолжением.')
    print('Локальная база', nabor['database']['dbname'])
    skript = (KOREN / 'sql' / '04_scope.sql').read_text(encoding='utf-8-sig')
    parol = getpass('Пароль локального PostgreSQL (postgres): ')
    with podklyuchit(nabor, parol, False, 'postgres') as baza:
        proverit_bazu(baza)
        stroka = nayti_propusk(baza)
        data_poteri = vybrat_datu(stroka)
        with baza.transaction():
            baza.execute('SET LOCAL search_path=pg_catalog,public,pg_temp')
            baza.execute(skript, prepare=False)
            if data_poteri:
                dobavit_poteryu(baza, stroka, data_poteri)
    print('Права на справочники обновлены.')
    if data_poteri:
        print('ИНВ-005. Добавлена потеря от', tekst(data_poteri))
    else:
        print('История оборудования не изменялась.')
    print('Теперь запустите start.bat. Настройка обмена сохранена.')
    return 0


def ukazat_server():
    print('Укажите параметры удалённого сервера. Для отмены нажмите Ctrl+C.')
    adres = input('Адрес сервера: ').strip()
    port = input('Порт [5432]: ').strip() or '5432'
    baza = input('Имя удалённой базы: ').strip()
    login = input('Логин на сервере: ').strip()
    if not adres or not baza or not login or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError('Заполните все поля и проверьте порт.')
    parametry = ConfigParser(interpolation=None)
    parametry['remote'] = dict(host=adres, port=port, dbname=baza, user=login, sslmode='require')
    parametry['sync'] = dict(local_user='postgres', interval='5')
    with (KOREN / 'remote.ini').open('x', encoding='utf-8') as fayl:
        parametry.write(fayl)
    print('Параметры записаны в remote.ini без пароля.')


def menyu(nabor):
    print('УЧЁТ ТЕХНИКИ   /   Настройка подключения')
    for razdel in ('database', 'remote'):
        baza = nabor[razdel]
        print(f'{baza["host"]}:{baza["port"]}   {baza["dbname"]}')
    rezhim = vybrat_punkt(
        'Проверить подключения без изменений',
        'Включить или заново настроить автоматический обмен',
        'Сверить данные и разрешить конфликты',
        'Запустить с обменом до закрытия программы на дополнительном ПК',
    )
    if rezhim == '0':
        return 0
    if rezhim not in ('1', '2', '3', '4'):
        print('Выберите пункт меню от 0 до 4.')
        return 1
    etap = 'Локальная база'
    try:
        lokalny_login = nabor.get('sync', 'local_user', fallback='postgres')
        lokalny_parol = getpass(f'Пароль локального PostgreSQL ({lokalny_login}): ')
        with podklyuchit(nabor, lokalny_parol, False) as lokalnaya:
            privyazana = proverit_lokalnuyu(lokalnaya)
            print('Локальная база доступна:', lokalnaya.info.dbname)
            etap = 'Удалённая база'
            parol_servera = getpass(f'Пароль удалённого PostgreSQL ({nabor["remote"]["user"]}): ')
            with podklyuchit(nabor, parol_servera, True) as server:
                svedeniya = proverit_server(server)
                print('Удалённая база доступна:', svedeniya['name'], 'PostgreSQL', svedeniya['version'])
                if rezhim == '1':
                    pokazat_sostoyanie(privyazana, svedeniya)
                elif rezhim in ('2', '4'):
                    etap = 'Настройка'
                    dostup = nastroit_obmen(nabor, lokalnaya, server, parol_servera, svedeniya, rezhim == '4')
                else:
                    etap = 'Сверка'
                    sverit_vruchnuyu(lokalnaya, server)
        if rezhim == '4':
            del lokalny_parol, parol_servera
            from main import Uchet
            okno = Uchet()
            okno.obmen_na_seans = nabor, dostup
            try:
                okno.run()
            finally:
                okno.obmen_na_seans = None
    except (psycopg.Error, ValueError, OSError, KeyError) as oshibka:
        print(etap + '.', svyaz.obyasnit(oshibka))
        return 1
    return 0


def pokazat_sostoyanie(privyazana, svedeniya):
    print('Локальная таблица обмена:', 'есть' if privyazana else 'пока отсутствует')
    print('Схема uchet_dlgx:', 'есть' if svedeniya['present'] else 'пока отсутствует')
    print('Право CREATE в удалённой базе:', 'есть' if svedeniya['can_setup'] else 'нет')
    if not privyazana and svedeniya['present'] and svedeniya['owned']:
        print('Для загрузки на новый компьютер выберите 2 (постоянно) или 4 (на один запуск).')
    if svedeniya['present'] and not svedeniya['owned']:
        print('Схема принадлежит другому пользователю. Обмен запрещён.')


def nastroit_obmen(nabor, lokalnaya, server, parol_servera, svedeniya, na_seans=False):
    if na_seans and not svedeniya['present']:
        raise ValueError('На сервере нет рабочей схемы. Сначала настройте обмен на основном ПК через пункт 2.')
    if na_seans and proverit_lokalnuyu(lokalnaya):
        sostoyanie = lokalnaya.execute('SELECT * FROM vt.sync_state WHERE single').fetchone()
        if not sostoyanie or not sostoyanie.get('session_only'):
            raise ValueError('На этом ПК уже настроен постоянный обмен. Откройте start.bat.')
    if not svedeniya['present'] and not svedeniya['can_setup']:
        raise ValueError('Попросите администратора удалённого сервера разрешить создание схемы в базе данных.')
    if svedeniya['present'] and not svedeniya['owned']:
        raise ValueError('Схема uchet_dlgx принадлежит другому пользователю. Обмен отменён.')
    print('Закройте приложение перед настройкой. Настройку выполняет владелец локальной базы данных.')
    novyy_pk = svedeniya['present'] and not proverit_lokalnuyu(lokalnaya)
    if novyy_pk:
        print('На сервере уже есть база. Подключается дополнительный компьютер.')
        print('Данные с сервера заменят только исходные демонстрационные записи на этом ПК.')
        print('Если в локальной базе уже есть свои изменения, загрузка будет отменена.')
    print('Сверяются 12 таблиц, включая ФИО, даты рождения и историю техники.')
    print('Для проверки используйте тестовые данные. Логины и пароли пользователей останутся локально.')
    print('Для фонового обмена будет настроена отдельная локальная роль.')
    if na_seans:
        print('До закрытия программы изменения передаются в обе стороны, включая удаления.')
        print('Пароли обмена не сохраняются в Windows. Локальная копия данных останется на компьютере.')
    else:
        print('Пароль этой роли и пароль сервера будут сохранены в диспетчере учётных данных Windows.')
        print('Используйте только свой доверенный профиль Windows. Пароль postgres не сохраняется.')
    if input('Для включения автоматического обмена введите ДА: ').strip().upper() != 'ДА':
        raise ValueError('Настройка отменена.')
    if not na_seans:
        svyaz.dispetcher_windows()
    sverit_vruchnuyu(lokalnaya, server, True)
    with lokalnaya.transaction():
        sostoyanie = lokalnaya.execute('SELECT * FROM vt.sync_state WHERE single FOR UPDATE').fetchone()
        if na_seans and not sostoyanie.get('session_only'):
            raise ValueError('Уже настроен постоянный обмен. Откройте start.bat.')
        login, parol = sozdat_rol(lokalnaya, nabor)
        if not na_seans:
            if sostoyanie.get('session_only'):
                lokalnaya.execute('UPDATE vt.sync_state SET session_only=false WHERE single')
            svyaz.sohranit(nabor, login, parol, parol_servera)
    with podklyuchit(nabor, parol, False, login=login) as sluzhebnaya:
        sverit(sluzhebnaya, server)
    if novyy_pk:
        print('Данные сервера загружены. Для входа используйте пароли, выданные на этом компьютере.')
    if na_seans:
        print('Обмен настроен до закрытия программы. Дождитесь появления окна входа.')
        return login, parol, parol_servera
    print('Обмен настроен. Закройте это окно и откройте start.bat.')
    print('Вводите обычный локальный логин и пароль. Выбор базы автоматический.')


def sverit_vruchnuyu(lokalnaya, server, nastroit=False):
    resheniya = {}
    while True:
        try:
            otpravleno, polucheno = sverit(lokalnaya, server, nastroit, resheniya)
            vremya = datetime.now().strftime('%H:%M:%S')
            print(f'{vremya} Отправлено на сервер: {otpravleno}. Получено с сервера: {polucheno}. Сверка пройдена.')
            return
        except Konflikt as oshibka:
            vybor = vybrat_versiyu(oshibka)
            if not vybor:
                raise ValueError('Обмен отменён. Обе версии сохранены.') from None
            resheniya[oshibka.metka] = vybor


def opisat(gruppa):
    if gruppa is None:
        return 'запись удалена'
    if 'equipment' in gruppa:
        stroka = gruppa['equipment'][0]
        return (
            f'{stroka["inventory_num"]}, сер. № {stroka["serial_num"]}, модель {stroka["model_id"]}, '
            f'поступление {stroka["arrival_date"]}, {stroka["status"]}, помещение {stroka["room_id"]}, '
            f'ответственный {stroka["employee_id"]}, примечание {stroka["note"]!r}, '
            f'событий {sum(len(stroki) for imya, stroki in gruppa.items() if imya != "equipment")}'
        )
    return str(next(iter(gruppa.values()))[0])


def pokazat_sobytiya(gruppa, drugaya):
    if not gruppa or not drugaya or 'equipment' not in gruppa:
        return
    nazvaniya = {
        'movement': 'Перемещение',
        'operation': 'Выдача',
        'repair': 'Ремонт',
        'maintenance': 'Обслуживание',
        'write_off': 'Списание',
    }
    for klyuch, zagolovok in nazvaniya.items():
        for sobytie in gruppa.get(klyuch, []):
            if sobytie not in drugaya.get(klyuch, []):
                print('  ', zagolovok, sobytie)


def vybrat_versiyu(konflikt):
    print('\nКонфликт', konflikt.klyuch)
    for zagolovok, versiya, drugaya in (
        ('1. Локальная версия', konflikt.sleva, konflikt.sprava),
        ('2. Серверная версия', konflikt.sprava, konflikt.sleva),
    ):
        print(zagolovok, '—', opisat(versiya))
        pokazat_sobytiya(versiya, drugaya)
    print('Выбранная версия заменит вторую целиком вместе с историей этой карточки.')
    print('Если не уверены, нажмите Enter. Обе версии останутся на месте.')
    vybor = input('Оставить версию 1 или 2, Enter для отмены: ').strip()
    if vybor in ('1', '2') and input('Для замены введите ДА: ').strip().upper() == 'ДА':
        return 'local' if vybor == '1' else 'remote'
    return None


def nayti_ili_sozdat(lokalnaya, privyazka):
    imya = privyazka['agent_name']
    kod_roli = privyazka['agent_oid']
    metka = 'uchet_m sync ' + str(privyazka['pair_id'])
    if imya is None and kod_roli is None:
        imya = 'vt_sync_' + secrets.token_hex(12)
        rol = sql.Identifier(imya)
        sozdat = sql.SQL(
            'CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
        )
        lokalnaya.execute(sozdat.format(rol))
        lokalnaya.execute(sql.SQL('COMMENT ON ROLE {} IS {}').format(rol, sql.Literal(metka)))
        lokalnaya.execute(
            'UPDATE vt.sync_state SET agent_name=%s, agent_oid=%s::regrole::oid WHERE single',
            (imya, imya),
        )
    else:
        podtverzhdena = lokalnaya.execute(
            """
            SELECT 1 FROM pg_roles r
            WHERE r.oid=%s AND r.rolname=%s AND shobj_description(r.oid,'pg_authid')=%s
              AND r.rolcanlogin AND NOT r.rolinherit AND NOT r.rolsuper AND NOT r.rolcreatedb
              AND NOT r.rolcreaterole AND NOT r.rolreplication AND NOT r.rolbypassrls
              AND NOT EXISTS (SELECT FROM pg_auth_members WHERE r.oid IN (roleid,member))
              AND NOT EXISTS (SELECT FROM public.user_account WHERE pg_id=r.oid)
        """,
            (kod_roli, imya, metka),
        ).fetchone()
        if not podtverzhdena or not re.fullmatch('vt_sync_[0-9a-f]{24}', imya or ''):
            raise ValueError('Не подтверждена принадлежность служебной роли этой паре баз.')
    return imya


def dat_dostup(lokalnaya, rol, tablitsa):
    imya_tablitsy = sql.Identifier('public', tablitsa)
    prava = sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO {}')
    politika = sql.SQL('CREATE POLICY {} ON {} FOR ALL TO {} USING (true) WITH CHECK (true)')
    lokalnaya.execute(prava.format(imya_tablitsy, rol))
    lokalnaya.execute(sql.SQL('DROP POLICY IF EXISTS {} ON {}').format(rol, imya_tablitsy))
    lokalnaya.execute(politika.format(rol, imya_tablitsy, rol))


def razreshit_obmen(lokalnaya):
    opredelenie = lokalnaya.execute(
        "SELECT pg_get_functiondef('vt.guard()'::regprocedure) AS ddl"
    ).fetchone()['ddl']
    proverka_admina = "AND NOT pg_has_role(session_user,'vt_admin','USAGE')"
    novoe_uslovie = (
        proverka_admina
        + """
   AND NOT EXISTS (
    SELECT FROM vt.sync_state s JOIN pg_roles r ON r.oid=s.agent_oid
    WHERE s.single AND r.rolname=s.agent_name AND r.rolname=session_user
   )"""
    )
    if novoe_uslovie in opredelenie:
        return
    if opredelenie.count(proverka_admina) != 1 or 'vt.sync_state' in opredelenie:
        raise ValueError('Неизвестная версия проверки ролей сотрудников в локальной базе.')
    lokalnaya.execute(opredelenie.replace(proverka_admina, novoe_uslovie))


def sozdat_rol(lokalnaya, nabor):
    with lokalnaya.transaction():
        lokalnaya.execute('SET LOCAL search_path=pg_catalog,public,pg_temp')
        proverka = lokalnaya.execute("""
            SELECT current_database() AS dbname, rolsuper,
                   to_regclass('vt.sync_state') IS NOT NULL AS paired
            FROM pg_roles WHERE rolname=current_user AND current_user=session_user
        """).fetchone()
        if not proverka or not proverka['rolsuper'] or proverka['dbname'] != nabor['database']['dbname']:
            raise ValueError('Для настройки войдите в локальную базу проекта под postgres.')
        if not proverka['paired']:
            raise ValueError('Сначала завершите первый обмен между базами.')
        lokalnaya.execute("""
            ALTER TABLE vt.sync_state
            ADD COLUMN IF NOT EXISTS agent_name text,
            ADD COLUMN IF NOT EXISTS agent_oid oid
        """)
        privyazka = lokalnaya.execute("""
            SELECT pair_id, agent_name, agent_oid FROM vt.sync_state
            WHERE single AND marker IS NOT NULL AND baseline IS NOT NULL FOR UPDATE
        """).fetchone()
        if not privyazka:
            raise ValueError('Сначала завершите первый обмен между базами.')
        imya = nayti_ili_sozdat(lokalnaya, privyazka)
        rol = sql.Identifier(imya)
        baza = sql.Identifier(proverka['dbname'])
        lokalnaya.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(baza, rol))
        lokalnaya.execute(sql.SQL('GRANT USAGE ON SCHEMA public, vt TO {}').format(rol))
        prava = sql.SQL('GRANT SELECT, UPDATE(marker, baseline, last_sync) ON vt.sync_state TO {}')
        lokalnaya.execute(prava.format(rol))
        for tablitsa in TABLITSY:
            dat_dostup(lokalnaya, rol, tablitsa)
        razreshit_obmen(lokalnaya)
        parol = secrets.token_urlsafe(36)
        hesh = lokalnaya.pgconn.encrypt_password(parol.encode(), imya.encode(), b'scram-sha-256').decode()
        lokalnaya.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(rol, sql.Literal(hesh)))
    return imya, parol


if __name__ == '__main__':
    raise SystemExit(nastroit())
