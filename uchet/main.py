import logging
from functools import partial

from kivy.config import Config

Config.set('kivy', 'exit_on_escape', '0')
Config.set('graphics', 'width', '1240')
Config.set('graphics', 'height', '690')
Config.set('graphics', 'minimum_width', '1030')
Config.set('graphics', 'minimum_height', '580')
Config.set('input', 'mouse', 'mouse,disable_multitouch')

import psycopg
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup

from ekrany import Ekrany
from elementy import (
    BELYY, FON, FON_MENYU, MYATNYY, SERYY, SINIY, TSVET_TEKSTA,
    abzats, blok, knopka, logotip, nadpis, pole_vvoda, soobshchenie, tsvet,
)
from svyaz import BEZ_NASTROYKI, BEZ_SETI, OSHIBKA, V_SETI, BazaUcheta


class Uchet(App):
    obmen_na_seans = None
    title = 'Система учета средств вычислительной техники и оргтехники'

    def build(self):
        Window.clearcolor = tsvet(FON)
        self.baza = None
        self.taymer = None
        self.osnova = BoxLayout()
        self.okno_vhoda()
        return self.osnova

    def vypolnit(self, deystvie):
        try:
            if deystvie == self.okno_vhoda and self.ekrany:
                self.ekrany.proverit_chernovik()
            elif self.baza:
                self.baza.proverit_dostup()
            deystvie()
        except PermissionError as oshibka:
            self.okno_vhoda()
            soobshchenie(str(oshibka))
        except (psycopg.errors.LockNotAvailable, psycopg.errors.DeadlockDetected):
            soobshchenie('Обновление данных ещё не завершено. Повторите сохранение через несколько секунд.')
        except (psycopg.OperationalError, psycopg.errors.InsufficientPrivilege):
            if self.baza:
                self.okno_vhoda()
            soobshchenie(
                'Проверьте логин, пароль и локальную службу PostgreSQL. Для входа нужна активная учётная запись и проверка SCRAM.'
            )
        except (psycopg.errors.UniqueViolation, psycopg.errors.DuplicateObject) as oshibka:
            if oshibka.diag.constraint_name in ('vt_inventory', 'equipment_inventory_num_key'):
                soobshchenie('Этот инвентарный номер уже занят. Измените его в строке и сохраните ещё раз.')
            else:
                soobshchenie('Такой номер, логин, сотрудник или название уже используется.')
        except psycopg.errors.ForeignKeyViolation:
            soobshchenie('Запись связана с другими данными. Проверьте справочники и историю операций.')
        except psycopg.errors.CheckViolation:
            soobshchenie('Проверьте длину полей и допустимые значения.')
        except psycopg.Error as oshibka:
            soobshchenie(oshibka.diag.message_primary or 'Ошибка базы данных.')
        except (ValueError, OSError) as oshibka:
            soobshchenie(str(oshibka) or 'Не удалось выполнить действие.')
        except Exception:
            logging.getLogger(__name__).exception('Ошибка при выполнении действия')
            soobshchenie('Не удалось выполнить действие. Подробности в окне консоли.')

    def on_stop(self):
        if self.taymer:
            self.taymer.cancel()
            self.taymer = None
        if self.baza:
            self.baza.zakryt()
            self.baza = None

    def okno_vhoda(self):
        for element in list(Window.children):
            if isinstance(element, Popup):
                element.dismiss()
        self.on_stop()
        self.ekrany = None
        self.osnova.clear_widgets()

        sleva = blok(self.osnova, True, otstup=[40, 44], fon=FON_MENYU, radius=0)
        sleva.size_hint_x = 0.4
        blok(sleva)
        logotip(sleva, tolko_znak=True)
        zagolovok = 'Система учета\nсредств вычислительной\nтехники и оргтехники'
        shapka = nadpis(sleva, zagolovok, 150, 32, BELYY, True)

        def podognat_zagolovok(_, shirina):
            shapka.font_size = min(39, max(18, (shirina - 16) / 12.6))
            shapka.height = shapka.font_size * 4.8

        shapka.bind(width=podognat_zagolovok)
        blok(sleva)

        sprava = blok(self.osnova, True, otstup=[32, 18], interval=8)
        sprava.size_hint_x = 0.6

        def podognat_formu(panel, shirina):
            panel.padding = [max(24, int((shirina - 490) / 2)), 18]

        sprava.bind(width=podognat_formu)
        blok(sprava)
        nadpis(sprava, 'Вход в систему', 56, 31, TSVET_TEKSTA, True)
        blok(sprava, vysota=5)

        def pole_vhoda(zagolovok, skryvat=False):
            gruppa = blok(sprava, True, vysota=66, interval=4)
            nadpis(gruppa, zagolovok, 22, 14, SERYY, True)
            element = pole_vvoda(gruppa, skryvat=skryvat)
            element.allow_copy = not skryvat
            return element

        login = pole_vhoda('Логин')
        parol = pole_vhoda('Пароль', True)
        blok(sprava, vysota=6)

        def voyti():
            try:
                baza = BazaUcheta(login.text.strip(), parol.text, self.obmen_na_seans)
            finally:
                parol.text = ''
                parol.reset_undo()
            self.otkryt_seans(baza)

        knopka(sprava, 'Войти', voyti, fon=SINIY, tsvet_teksta=BELYY, vysota=44, razmer=16)
        login.bind(on_text_validate=lambda *_: setattr(parol, 'focus', True))
        parol.bind(on_text_validate=lambda *_: self.vypolnit(voyti))
        blok(sprava)

    def o_podklyuchenii(self):
        sostoyanie = self.baza.sostoyanie
        opisanie = {
            BEZ_NASTROYKI: (
                'Данные сохраняются в локальной базе.\n'
                'Чтобы включить обмен, закройте программу и запустите nastroyka.bat. '
                'Выберите пункт 3 (Обмен), затем пункт 2 (автоматический обмен).'
            ),
            V_SETI: 'Удалённый сервер доступен. Изменения автоматически переносятся между базами.',
            BEZ_SETI: 'Удалённый сервер недоступен. Можно продолжать работу в локальной базе. Когда связь восстановится, программа отправит изменения автоматически.',
        }.get(sostoyanie)
        if not opisanie:
            svyaz = self.baza.svyaz
            opisanie = svyaz.soobshchenie if svyaz else self.baza.oshibka_nastroyki
            if sostoyanie == OSHIBKA:
                opisanie += (
                    '\nДля проверки запустите nastroyka.bat. '
                    'Выберите пункт 3 (Обмен), затем пункт 1 (проверка подключений).'
                )
        if self.obmen_na_seans and opisanie:
            opisanie += '\nОбмен включён до закрытия программы. Для повторного запуска выберите 3, затем 4 в nastroyka.bat.'
        soobshchenie(
            opisanie or 'Проверяем соединение и сверяем данные. Вы можете продолжать работу.',
            zagolovok=sostoyanie,
        )

    def obnovit_sostoyanie(self, _):
        if not self.baza:
            return False
        sostoyanie = self.baza.sostoyanie
        self.indikator.text = sostoyanie
        self.indikator.color = tsvet(MYATNYY if sostoyanie == V_SETI else '#FFD49A')

        svyaz = self.baza.svyaz
        if not svyaz or self.poslednee_obnovlenie == svyaz.obnovlenie:
            return
        if self.razdel not in ('Оборудование', 'Справочники'):
            return
        tablitsa = self.ekrany.tablitsa
        if tablitsa.vybrannaya or getattr(tablitsa.oblast, 'chernovik', False):
            return
        if self.razdel == 'Оборудование' and self.ekrany.filtry:
            return
        if any(isinstance(okno, Popup) for okno in Window.children):
            return
        self.poslednee_obnovlenie = svyaz.obnovlenie
        self.vypolnit(self.obnovit)

    def otkryt_seans(self, baza):
        self.baza = baza
        self.ekrany = Ekrany(baza, self.obnovit)
        self.poslednee_obnovlenie = 0
        self.otkryt_razdel('Оборудование')
        self.taymer = Clock.schedule_interval(self.obnovit_sostoyanie, 0.35)

    def obnovit(self):
        self.otkryt_razdel(self.razdel)

    def otkryt_razdel(self, nazvanie):
        self.ekrany.proverit_chernovik()
        zagolovok, pokazat = self.ekrany.razdely[nazvanie]
        self.baza.spravochniki()
        self.osnova.clear_widgets()
        self.razdel = nazvanie
        self.bokovoe_menyu()

        soderzhimoe = blok(self.osnova, True, otstup=[22, 21], interval=12)
        nadpis(soderzhimoe, 'Учёт техники    /    ' + nazvanie, 24, 14, SERYY)
        nadpis(soderzhimoe, zagolovok, 42, 28, TSVET_TEKSTA, True)
        pokazat(soderzhimoe)

    def bokovoe_menyu(self):
        menyu = blok(self.osnova, True, shirina=215, otstup=[14, 18], interval=6, fon=FON_MENYU, radius=0)
        logotip(menyu)
        for punkt in self.ekrany.razdely:
            ottenok = '#295363' if self.razdel == punkt else FON_MENYU
            knopka(
                menyu, punkt, partial(self.otkryt_razdel, punkt),
                fon=ottenok, tsvet_teksta=BELYY, vysota=46, razmer=16
            )
        blok(menyu)
        nadpis(menyu, self.baza.login, 26, 16, BELYY, True)
        rol = 'Специалист по учёту' if self.baza.zdanie else 'Администратор'
        nadpis(menyu, rol, 24, 14, MYATNYY)
        adres = self.baza.nazvaniya['building_id'].get(self.baza.zdanie, 'Все здания')
        abzats(menyu, adres, 13, '#C8DAE0')
        sostoyanie = self.baza.sostoyanie
        self.indikator = knopka(
            menyu, sostoyanie, self.o_podklyuchenii, fon='#204653',
            tsvet_teksta=MYATNYY if sostoyanie == V_SETI else '#FFD49A', vysota=31, razmer=13
        )
        knopka(menyu, 'Выйти', self.okno_vhoda, fon='#264958', tsvet_teksta=BELYY)


if __name__ == '__main__':
    Uchet().run()
