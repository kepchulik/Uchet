import hashlib
import json
import sys
from concurrent.futures import Future
from queue import Empty, Queue
from threading import Event, Lock, Thread
from time import monotonic

import psycopg

from baza import ISTORIYA, KOREN, TEHNIKA, Baza, chitat_spravochniki, nastroyki, parametry, podklyuchit
from obmen import Konflikt, sverit

V_SETI = 'Удалённая БД'
BEZ_SETI = 'Локальная БД'
BEZ_NASTROYKI = 'Обмен не настроен'
PROVERKA = 'Проверка связи'
OTPRAVKA = 'Отправка изменений'
KONFLIKT = 'Конфликт данных'
OSHIBKA = 'Ошибка обмена'


ZAPIS_NE_NAYDENA = 1168
TIP_ZAPISI = 1
NA_ETOM_PK = 2


def imya_zapisi(nabor):
    baza = nabor['database']
    server = nabor['remote']
    sertifikat = server.get('sslrootcert', '')
    if sertifikat:
        sertifikat = str((KOREN / sertifikat).absolute())
    adres = [
        baza['host'], baza['port'], baza['dbname'],
        server['host'], server['port'], server['dbname'], server['user'],
        server.get('sslmode', 'require'), sertifikat,
    ]
    dannye = json.dumps(adres, ensure_ascii=False).encode()
    return 'Uchet/AutoSync/' + hashlib.sha256(dannye).hexdigest()


def dispetcher_windows():
    if sys.platform != 'win32':
        raise ValueError('Для сохранения паролей нужен диспетчер учётных данных Windows.')
    try:
        import win32cred
    except ImportError:
        raise ValueError('Не удалось загрузить pywin32. Проверьте установку приложения.') from None
    return win32cred


def verny(dannye):
    if not isinstance(dannye, list) or len(dannye) != 3:
        return False
    return all(isinstance(pole, str) and pole and '\x00' not in pole for pole in dannye)


def oshibka_windows(deystvie, prichina):
    kod = getattr(prichina, 'winerror', None)
    if kod is None and prichina.args and isinstance(prichina.args[0], int):
        kod = prichina.args[0]
    detal = f'код Windows {kod}' if kod is not None else type(prichina).__name__
    return ValueError(
        f'Не удалось {deystvie} запись обмена в диспетчере учётных данных Windows ({detal}).'
    )


def sohranit(nabor, login, lokalny_parol, parol_servera):
    dannye = [login, lokalny_parol, parol_servera]
    if not verny(dannye):
        raise ValueError('Укажите имя служебной роли и оба пароля подключения.')
    dispetcher = dispetcher_windows()
    zapis = {
        'Type': TIP_ZAPISI,
        'TargetName': imya_zapisi(nabor),
        'UserName': 'Uchet',
        'CredentialBlob': json.dumps(dannye, ensure_ascii=True, separators=(',', ':')),
        'Persist': NA_ETOM_PK,
    }
    try:
        dispetcher.CredWrite(zapis, 0)
    except Exception as prichina:
        raise oshibka_windows('сохранить', prichina) from None
    if prochitat(nabor) != tuple(dannye):
        raise ValueError('Windows не подтвердила сохранение записи обмена.')


def prochitat(nabor):
    if sys.platform != 'win32' or 'remote' not in nabor:
        return None
    dispetcher = dispetcher_windows()
    try:
        imya = imya_zapisi(nabor)
    except KeyError:
        raise ValueError('Проверьте параметры обеих баз.') from None
    try:
        zapis = dispetcher.CredRead(imya, TIP_ZAPISI, 0)
    except Exception as prichina:
        if getattr(prichina, 'winerror', None) == ZAPIS_NE_NAYDENA:
            return None
        raise oshibka_windows('прочитать', prichina) from None
    try:
        stroka = zapis['CredentialBlob']
        if not isinstance(stroka, str):
            stroka = stroka.decode('utf-16-le')
        dannye = json.loads(stroka.rstrip('\x00'))
        if verny(dannye):
            return tuple(dannye)
    except (AttributeError, KeyError, ValueError, TypeError):
        pass
    raise ValueError('Запись обмена повреждена. Повторите настройку подключения.')


SOOBSHCHENIYA = {
    psycopg.errors.InsufficientPrivilege: 'Недостаточно прав. Локально нужен владелец базы. На удалённом сервере нужно право '
    'создать схему uchet_dlgx и объекты в ней.',
    psycopg.errors.UniqueViolation: 'Дублируется уникальное значение. Проверьте адреса, номера, названия '
    'и инвентарные номера в обеих базах. Обмен отменён.',
    psycopg.errors.ForeignKeyViolation: 'Запись нужна другой таблице или учётной записи. Проверьте связанные '
    'записи в обеих базах. Обмен отменён.',
    psycopg.errors.LockNotAvailable: 'Таблицы заняты. Завершите редактирование и повторите обмен.',
    psycopg.errors.CheckViolation: 'Одна из записей не соответствует ограничениям другой базы. Проверьте версии схем и роли сотрудников.',
    psycopg.errors.InvalidSchemaName: 'Не найдена схема проекта. Проверьте локальное имя базы в config.ini и версию проекта.',
    psycopg.errors.UndefinedTable: 'Не найдены таблицы проекта. Проверьте выбранные базы и версию проекта.',
}


def obyasnit(oshibka):
    for tip, soobshchenie in SOOBSHCHENIYA.items():
        if isinstance(oshibka, tip):
            return soobshchenie
    if isinstance(oshibka, psycopg.OperationalError):
        prichina = str(oshibka).lower()
        obryv = ('closed unexpectedly', 'unexpected eof', 'connection reset', 'server closed',
                 'соединение неожиданно', 'истекло время')
        if any(priznak in prichina for priznak in obryv):
            return 'Нет соединения с сервером PostgreSQL. Программа повторит проверку.'
        if 'certificate' in prichina or 'ssl' in prichina or 'tls' in prichina:
            return 'Ошибка защищённого соединения. Проверьте настройки TLS и сертификат удалённого сервера.'
        if 'authentication failed' in prichina or 'password' in prichina or 'парол' in prichina:
            return 'Сервер отклонил вход. Проверьте логин и пароль для этого подключения.'
        if 'does not exist' in prichina:
            return 'База не найдена. Проверьте её имя в настройках.'
        return 'Нет соединения. Проверьте интернет, адрес, порт и доступ к PostgreSQL.'
    if isinstance(oshibka, psycopg.Error):
        kod = oshibka.sqlstate or 'нет кода'
        return f'Ошибка PostgreSQL ({kod}). Проверьте схему, связи и права доступа.'
    if isinstance(oshibka, (ValueError, PermissionError)):
        return str(oshibka)
    return 'Не удалось прочитать файлы проекта или настройки.'


def chitat_s_servera(soedinenie, zdanie, metod, klyuch=None):
    if metod == 'spravochniki':
        return chitat_spravochniki(soedinenie, zdanie)
    if metod == 'tehnika':
        return soedinenie.execute(TEHNIKA, {'scope': zdanie}).fetchall()
    if metod == 'istoriya':
        return soedinenie.execute(ISTORIYA, {'i': klyuch, 'scope': zdanie}).fetchall()
    raise ValueError('Неизвестный запрос.')


class Svyaz:
    def __init__(self, nabor, dostup, zdanie):
        self.nabor = nabor
        self.dostup = dostup
        self.zdanie = zdanie
        self.interval = max(2, nabor.getint('sync', 'interval', fallback=5))
        self.sostoyanie = PROVERKA
        self.soobshchenie = ''
        self.obnovlenie = 0
        self.versiya = 0
        self.zanyata = False
        self.ochered = Queue()
        self.ostanovka = Event()
        self.gotovo = Event()
        self.blokirovka = Lock()
        self.potok = Thread(target=self.rabotat, name='uchet-sync', daemon=True)
        self.potok.start()

    def ostanovit(self):
        if self.sostoyanie == OTPRAVKA:
            self.gotovo.wait(1.5)
        self.ostanovka.set()
        self.ochered.put(None)

    def otpravit_izmeneniya(self):
        with self.blokirovka:
            self.gotovo.clear()
            self.versiya += 1
            if self.sostoyanie == V_SETI:
                self.sostoyanie = OTPRAVKA
            if not self.zanyata and self.sostoyanie in (OTPRAVKA, PROVERKA):
                self.ochered.put(None)

    def chitat(self, metod, klyuch):
        with self.blokirovka:
            if self.sostoyanie != V_SETI or self.zanyata or self.ostanovka.is_set():
                return None
            otvet = Future()
            self.ochered.put((metod, klyuch, otvet))
        try:
            return otvet.result(timeout=1.5)
        except TimeoutError:
            with self.blokirovka:
                if self.sostoyanie == V_SETI:
                    self.sostoyanie = BEZ_SETI
                    self.ochered.put(None)
            return None

    def obrabotat_zaprosy(self, server):
        do_sverki = monotonic() + self.interval
        while not self.ostanovka.is_set():
            ostalos = do_sverki - monotonic()
            if ostalos <= 0:
                return
            try:
                zadanie = self.ochered.get(timeout=ostalos)
            except Empty:
                return
            if zadanie is None:
                return
            metod, klyuch, otvet = zadanie
            dannye = None
            try:
                dannye = chitat_s_servera(server, self.zdanie, metod, klyuch)
            finally:
                otvet.set_result(dannye)

    def obmenivatsya(self, lokalnaya, server):
        lokalnaya.execute("SET idle_in_transaction_session_timeout='4s'")
        proshlaya_metka = None
        while not self.ostanovka.is_set():
            with self.blokirovka:
                self.zanyata = True
                versiya = self.versiya
            sverit(lokalnaya, server)
            metka = lokalnaya.execute('SELECT marker FROM vt.sync_state WHERE single').fetchone()['marker']
            with self.blokirovka:
                if metka != proshlaya_metka or self.sostoyanie not in (V_SETI, OTPRAVKA):
                    self.obnovlenie += 1
                    proshlaya_metka = metka
                if versiya != self.versiya:
                    continue
                self.sostoyanie = V_SETI
                self.soobshchenie = ''
                self.zanyata = False
                self.gotovo.set()
            self.obrabotat_zaprosy(server)

    def sboy(self, sostoyanie, soobshchenie):
        with self.blokirovka:
            self.sostoyanie = sostoyanie
            self.soobshchenie = soobshchenie
            self.zanyata = False
            self.gotovo.set()
            while not self.ochered.empty():
                zadanie = self.ochered.get_nowait()
                if zadanie:
                    zadanie[2].set_result(None)

    def rabotat(self):
        login, parol, parol_servera = self.dostup
        while not self.ostanovka.is_set():
            try:
                with (
                    podklyuchit(self.nabor, parol, False, login) as lokalnaya,
                    podklyuchit(self.nabor, parol_servera, True) as server,
                ):
                    self.obmenivatsya(lokalnaya, server)
            except Konflikt:
                self.sboy(
                    KONFLIKT,
                    'Одна запись изменена в обеих базах. Закройте программу и запустите nastroyka.bat. '
                    'Выберите пункт 3 (Обмен), затем пункт 3 (сверка данных).',
                )
            except psycopg.OperationalError as oshibka:
                tekst = str(oshibka).lower()
                priznaki = ('password', 'парол', 'certificate', 'does not support ssl', 'does not exist')
                neverno = isinstance(oshibka, psycopg.errors.InvalidPassword) or any(p in tekst for p in priznaki)
                self.sboy(OSHIBKA if neverno else BEZ_SETI, obyasnit(oshibka))
            except Exception as oshibka:
                self.sboy(OSHIBKA, obyasnit(oshibka))
            self.ostanovka.wait(self.interval)


class BazaUcheta(Baza):
    def __init__(self, login, parol, obmen_na_seans=None):
        self.oshibka_nastroyki = ''
        nabor = obmen_na_seans[0] if obmen_na_seans else nastroyki()
        super().__init__(login, parol, parametry(nabor, 'database'))
        try:
            dostup = obmen_na_seans[1] if obmen_na_seans else prochitat(nabor)
            if dostup:
                self.svyaz = Svyaz(nabor, dostup, self.zdanie)
        except (ValueError, KeyError) as oshibka:
            self.oshibka_nastroyki = str(oshibka)

    @property
    def sostoyanie(self):
        if self.svyaz:
            return self.svyaz.sostoyanie
        return OSHIBKA if self.oshibka_nastroyki else BEZ_NASTROYKI

    @property
    def na_servere(self):
        return self.sostoyanie == V_SETI

    def zakryt(self):
        if self.svyaz:
            self.svyaz.ostanovit()
        super().zakryt()

    def s_servera(self, metod, klyuch=None):
        if self.svyaz:
            self.proverit_dostup()
            return self.svyaz.chitat(metod, klyuch)
        return None

    def stroki_spravochnikov(self):
        stroki = self.s_servera('spravochniki')
        return super().stroki_spravochnikov() if stroki is None else stroki

    def tehnika(self):
        stroki = self.s_servera('tehnika')
        return super().tehnika() if stroki is None else stroki

    def istoriya(self, kod):
        stroki = self.s_servera('istoriya', kod)
        return super().istoriya(kod) if stroki is None else stroki
