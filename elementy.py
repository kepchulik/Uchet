from functools import partial

from kivy.app import App
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex as tsvet

from pravila import tekst

FON_MENYU = '#153341'
TSVET_TEKSTA = '#173645'
FON = '#F2F5F7'
SINIY = '#2057E5'
SVETLYY = '#E4ECF2'
BELYY = '#FFFFFF'
SERYY = '#496474'
MYATNYY = '#A0E8D4'
KRASNYY = '#AB3545'
GOLUBOY = '#DBE8FF'
TSVETA_STATUSOV = {
    'Списано': KRASNYY,
    'В ремонте': '#A45B0D',
    'Потеряно': KRASNYY,
    'В эксплуатации': '#08725C',
}


def okrasit(element, fon, radius=6):
    with element.canvas.before:
        ottenok = Color(*tsvet(fon))
        if radius:
            pryamougolnik = RoundedRectangle(pos=element.pos, size=element.size, radius=[radius])
        else:
            pryamougolnik = Rectangle(pos=element.pos, size=element.size)

    def obnovit_fon(*_):
        pryamougolnik.pos = element.pos
        pryamougolnik.size = element.size

    element.bind(pos=obnovit_fon, size=obnovit_fon)
    element.zalivka = ottenok
    return element


def razmestit(roditel, element, vysota=None, shirina=None):
    if vysota is not None:
        element.size_hint_y = None
        element.height = vysota
    if shirina is not None:
        element.size_hint_x = None
        element.width = shirina
    roditel.add_widget(element)
    return element


def blok(roditel, vertikalno=False, vysota=None, shirina=None, interval=9, otstup=0, fon=None, radius=6):
    napravlenie = 'vertical' if vertikalno else 'horizontal'
    konteyner = BoxLayout(orientation=napravlenie, spacing=interval, padding=otstup)
    razmestit(roditel, konteyner, vysota, shirina)
    if fon:
        okrasit(konteyner, fon, radius)
    return konteyner


def vyrovnyat(element, razmer):
    element.text_size = (razmer[0] - 12, razmer[1])


def nadpis(roditel, stroka, vysota=28, razmer=15, tsvet_teksta=TSVET_TEKSTA, zhirnyy=False):
    podpis = tekst(stroka)
    metka = Label(
        text=podpis, font_size=razmer, bold=zhirnyy, color=tsvet(tsvet_teksta),
        halign='left', valign='middle', shorten='\n' not in podpis, shorten_from='right',
    )
    metka.bind(size=vyrovnyat)
    return razmestit(roditel, metka, vysota)


def abzats(roditel, stroka, razmer=15, tsvet_teksta=TSVET_TEKSTA):
    metka = Label(
        text=stroka, font_size=razmer, color=tsvet(tsvet_teksta),
        halign='left', valign='middle', padding=(6, 5), size_hint_y=None,
    )
    razmestit(roditel, metka)

    def perenesti_stroki(element, shirina):
        element.text_size = (shirina, None)

    def izmenit_razmer(element, razmer_teksta):
        element.height = razmer_teksta[1] + 4

    metka.bind(width=perenesti_stroki, texture_size=izmenit_razmer)
    return metka


def prokrutka(roditel, stolbtsy=1):
    prosmotr = ScrollView(do_scroll_x=False, bar_width=6, scroll_type=['bars', 'content'])
    razmestit(roditel, prosmotr)
    setka = GridLayout(cols=stolbtsy, size_hint_y=None, spacing=9, padding=[1, 2, 9, 4])
    razmestit(prosmotr, setka)
    setka.bind(minimum_height=setka.setter('height'))
    return setka


def knopka(roditel, stroka, deystvie, shirina=None, fon=BELYY, tsvet_teksta=None, vysota=38, razmer=14):
    if tsvet_teksta is None:
        tsvet_teksta = BELYY if fon in (SINIY, KRASNYY) else TSVET_TEKSTA
    pole = Button(
        text=stroka, font_size=razmer, bold=True, color=tsvet(tsvet_teksta),
        valign='middle', halign='center', shorten=True, shorten_from='right',
        background_normal='', background_down='', background_color=(0, 0, 0, 0),
    )
    razmestit(roditel, pole, vysota, shirina)
    pole.bind(size=vyrovnyat)
    okrasit(pole, fon)

    def nazhat(element):
        element.zalivka.rgba = tsvet('#42739D' if tsvet_teksta == BELYY else '#B8D3F8')

    def otpustit(element):
        element.zalivka.rgba = tsvet(fon)
        App.get_running_app().vypolnit(deystvie)

    pole.bind(on_press=nazhat, on_release=otpustit)
    return pole


def logotip(roditel, tolko_znak=False):
    stroka = blok(roditel, vysota=48, interval=4)
    znak = blok(stroka, shirina=32)
    with znak.canvas:
        Color(*tsvet(MYATNYY))
        plitka = RoundedRectangle(radius=[7], size=(31, 31))
        Color(*tsvet(FON_MENYU))
        stolbtsy = [RoundedRectangle(radius=[1.5], size=(4, 7 + 5 * nomer)) for nomer in range(3)]

    def raspolozhit(*_):
        plitka.pos = (znak.x, znak.y + 8)
        for nomer, stolbets in enumerate(stolbtsy):
            stolbets.pos = (znak.x + 7 + nomer * 6, znak.y + 15)

    znak.bind(pos=raspolozhit, size=raspolozhit)
    if not tolko_znak:
        nadpis(stroka, 'Учет техники', 48, 19, BELYY, True)


def pole_vvoda(roditel, znachenie='', skryvat=False, podskazka=''):
    vvod = TextInput(
        text=tekst(znachenie), hint_text=podskazka, password=skryvat, multiline=False, write_tab=False,
        font_size=15, padding=[10, 10], foreground_color=tsvet(TSVET_TEKSTA), cursor_color=tsvet(SINIY),
        background_normal='', background_active='', background_disabled_normal='', background_color=tsvet(BELYY),
    )
    return razmestit(roditel, vvod, 40)


def okno(zagolovok, shirina=780, vysota=535):
    soderzhimoe = BoxLayout(orientation='vertical', padding=14, spacing=10)
    dialog = Popup(
        title=zagolovok, title_color=tsvet(TSVET_TEKSTA), title_size=19,
        separator_color=tsvet(SVETLYY), background='', background_color=tsvet(FON),
        content=soderzhimoe, auto_dismiss=False, size_hint=(None, None),
        size=(min(shirina, Window.width - 30), min(vysota, Window.height - 35)),
    )
    dialog.open()
    return dialog, soderzhimoe


def soobshchenie(podpis, deystvie=None, zagolovok=None):
    if not zagolovok:
        zagolovok = 'Подтверждение' if deystvie else 'Учёт техники'
    dialog, soderzhimoe = okno(zagolovok, 530, 260)
    abzats(prokrutka(soderzhimoe), podpis, 16)
    panel = blok(soderzhimoe, vysota=40)

    def otvetit():
        dialog.dismiss()
        if deystvie:
            deystvie()

    if deystvie:
        knopka(panel, 'Отмена', dialog.dismiss, fon=SVETLYY)
    knopka(panel, 'Подтвердить' if deystvie else 'Понятно', otvetit, fon=SINIY)


def podtverdit(vopros, deystvie, obnovit, dialog=None):
    def vypolnit():
        deystvie()
        if dialog:
            dialog.dismiss()
        obnovit()

    soobshchenie(vopros, vypolnit)


def vybor_iz_spiska(pole, zagolovok, varianty, obyazatelno):
    dialog, soderzhimoe = okno(zagolovok, 640, 480)
    poisk = pole_vvoda(soderzhimoe, podskazka='Введите часть названия')
    oblast = prokrutka(soderzhimoe)

    def vybrat(klyuch):
        pole.znachenie = klyuch
        pole.text = varianty.get(klyuch, 'Не выбрано')
        dialog.dismiss()
        if hasattr(pole, 'posle_vybora'):
            pole.posle_vybora(klyuch)

    def pokazat_varianty(*_):
        oblast.clear_widgets()
        if not obyazatelno:
            knopka(oblast, 'Не выбрано', lambda: vybrat(None), fon=SVETLYY)
        zapros = poisk.text.casefold()
        for klyuch, nazvanie in varianty.items():
            if zapros in nazvanie.casefold():
                knopka(oblast, nazvanie, partial(vybrat, klyuch))
        if not oblast.children:
            nadpis(oblast, 'Ничего не найдено')

    poisk.bind(text=pokazat_varianty)
    pokazat_varianty()
    knopka(soderzhimoe, 'Отмена', dialog.dismiss, fon=SVETLYY)


class Forma:
    def __init__(self, roditel):
        self.roditel = roditel
        self.polya = {}

    def filtr(self, klyuch, podpis, varianty, znachenie=None):
        return self.dobavit(klyuch, podpis, znachenie, varianty, obyazatelno=False)

    def dobavit(self, klyuch, zagolovok, znachenie=None, varianty=None, obyazatelno=True, podskazka=''):
        gruppa = blok(self.roditel, True, vysota=68, interval=3)
        nadpis(gruppa, zagolovok, 24, 13, SERYY, True)
        if varianty is not None:

            def vybrat():
                vybor_iz_spiska(element, zagolovok, varianty, obyazatelno)

            element = knopka(gruppa, varianty.get(znachenie, 'Не выбрано'), vybrat, vysota=40)
            element.znachenie = znachenie
        elif klyuch == 'blocked':
            panel = blok(gruppa, vysota=40, fon=FON_MENYU)
            element = razmestit(panel, CheckBox(active=bool(znachenie), color=tsvet(BELYY)), 40, 46)
            podpis_statusa = nadpis(panel, '', 40, 14, BELYY, True)

            def obnovit_sostoyanie(_, aktiven):
                podpis_statusa.text = 'Вход закрыт' if aktiven else 'Вход разрешён'

            obnovit_sostoyanie(element, element.active)
            element.bind(active=obnovit_sostoyanie)
        else:
            element = pole_vvoda(gruppa, znachenie, klyuch == 'password', podskazka)
        self.polya[klyuch] = (element, zagolovok, obyazatelno)
        return element

    def znacheniya(self):
        dannye = {}
        for klyuch, (element, zagolovok, obyazatelno) in self.polya.items():
            if isinstance(element, CheckBox):
                znachenie = element.active
            elif hasattr(element, 'znachenie'):
                znachenie = element.znachenie
            elif klyuch == 'password':
                znachenie = element.text or None
            else:
                znachenie = element.text.strip() or None
            if obyazatelno and znachenie is None:
                raise ValueError(f'Заполните поле «{zagolovok}». Продолжите ввод или нажмите «Отмена».')
            dannye[klyuch] = znachenie
        return dannye


class Tablitsa:
    def __init__(self, roditel, zagolovki, stroki, yacheyki, otkryt=None, doli=None):
        shapka = blok(roditel, vysota=42, fon=SVETLYY, interval=1)
        for nomer, zagolovok in enumerate(zagolovki):
            zagolovok_stolbtsa = nadpis(shapka, zagolovok, None, 13, SERYY, True)
            zagolovok_stolbtsa.size_hint_x = doli[nomer] if doli else 1
        self.oblast = prokrutka(roditel)
        self.otkryt = otkryt
        self.vybrannaya = None
        self._vydelennaya_panel = None
        if not stroki:
            nadpis(self.oblast, 'Ничего не найдено', 54, 16, SERYY)
        for stroka in stroki:
            panel = blok(self.oblast, vysota=66, fon=BELYY, interval=1)
            vydelit = partial(self._vydelit, stroka, panel)
            for nomer, znachenie in enumerate(yacheyki(stroka)):
                podpis = tekst(znachenie)
                ottenok = TSVETA_STATUSOV.get(podpis, TSVET_TEKSTA)
                yacheyka = knopka(
                    panel, podpis or '—', vydelit, fon='#FFFFFF00', tsvet_teksta=ottenok, vysota=66, razmer=13
                )
                yacheyka.shorten = False
                yacheyka.bold = nomer == 0 or ottenok != TSVET_TEKSTA
                yacheyka.halign = 'left'
                yacheyka.padding = [3, 0]
                yacheyka.size_hint_x = doli[nomer] if doli else 1

    def _vydelit(self, stroka, panel):
        if self.vybrannaya is stroka and self.otkryt:
            self.otkryt()
            return
        if self._vydelennaya_panel is not None:
            self._vydelennaya_panel.zalivka.rgba = tsvet(BELYY)
        panel.zalivka.rgba = tsvet(GOLUBOY)
        self._vydelennaya_panel = panel
        self.vybrannaya = stroka

    def proverit_chernovik(self):
        if getattr(self.oblast, 'chernovik', False):
            raise ValueError('Сначала сохраните новую строку или отмените её создание.')

    def vybrannaya_stroka(self):
        self.proverit_chernovik()
        if self.vybrannaya is None:
            raise ValueError('Сначала выберите строку в таблице.')
        return self.vybrannaya
