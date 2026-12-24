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
from kivy.utils import get_color_from_hex as rgb

from rules import show

NAV = '#153341'
INK = '#173645'
BG = '#F2F5F7'
BLUE = '#2057E5'
LIGHT = '#E4ECF2'
WHITE = '#FFFFFF'
SUB = '#496474'
MINT = '#A0E8D4'
RED = '#AB3545'
PALE = '#DBE8FF'
STATUS_COLORS = {
    'Списано': RED,
    'В ремонте': '#A45B0D',
    'Потеряно': RED,
    'В эксплуатации': '#08725C',
}


def paint(w, c, r=6):
    with w.canvas.before:
        color = Color(*rgb(c))
        if r:
            rect = RoundedRectangle(pos=w.pos, size=w.size, radius=[r])
        else:
            rect = Rectangle(pos=w.pos, size=w.size)

    def sync(*_):
        rect.pos = w.pos
        rect.size = w.size

    w.bind(pos=sync, size=sync)
    w.fill = color
    return w


def put(p, w, h=None, width=None):
    if h is not None:
        w.size_hint_y = None
        w.height = h
    if width is not None:
        w.size_hint_x = None
        w.width = width
    p.add_widget(w)
    return w


def box(p, vertical=False, h=None, width=None, gap=9, pad=0, bg=None, radius=6):
    orientation = 'vertical' if vertical else 'horizontal'
    layout = BoxLayout(orientation=orientation, spacing=gap, padding=pad)
    put(p, layout, h, width)
    if bg:
        paint(layout, bg, radius)
    return layout


def align(w):
    def resize(widget, size):
        widget.text_size = (size[0] - 12, size[1])

    w.bind(size=resize)
    return w


def label(p, s, h=28, size=15, c=INK, bold=False, width=None):
    text = show(s)
    caption = Label(
        text=text,
        font_size=size,
        bold=bold,
        color=rgb(c),
        halign='left',
        valign='middle',
        shorten='\n' not in text,
        shorten_from='right',
    )
    return put(p, align(caption), h, width)


def paragraph(p, s, size=15, c=INK):
    caption = Label(
        text=s,
        font_size=size,
        color=rgb(c),
        halign='left',
        valign='middle',
        padding=(6, 5),
        size_hint_y=None,
    )
    put(p, caption)

    def wrap(widget, width):
        widget.text_size = (width, None)

    def resize(widget, texture_size):
        widget.height = texture_size[1] + 4

    caption.bind(width=wrap, texture_size=resize)
    return caption


def scroll(p, cols=1):
    view = ScrollView(do_scroll_x=False, bar_width=6, scroll_type=['bars', 'content'])
    put(p, view)
    grid = GridLayout(cols=cols, size_hint_y=None, spacing=9, padding=[1, 2, 9, 4])
    put(view, grid)
    grid.bind(minimum_height=grid.setter('height'))
    return grid


def btn(p, s, fn, w=None, bg=WHITE, c=INK, h=38, size=14):
    button = Button(
        text=s,
        valign='middle',
        halign='center',
        font_size=size,
        bold=True,
        color=rgb(c),
        background_normal='',
        background_down='',
        background_color=(0, 0, 0, 0),
        shorten=True,
        shorten_from='right',
    )
    put(p, button, h, w)
    align(button)
    paint(button, bg)

    def press(widget):
        widget.fill.rgba = rgb('#42739D' if c == WHITE else '#B8D3F8')

    def release(widget):
        widget.fill.rgba = rgb(bg)
        App.get_running_app().safe(fn)

    button.bind(on_press=press, on_release=release)
    return button


def brand(p, icon_only=False):
    row = box(p, h=48, gap=4)
    icon = box(row, width=32)
    with icon.canvas:
        Color(*rgb(MINT))
        tile = RoundedRectangle(radius=[7], size=(31, 31))
        Color(*rgb(NAV))
        bars = [RoundedRectangle(radius=[1.5], size=(4, 7 + 5 * j)) for j in range(3)]

    def place(*_):
        tile.pos = (icon.x, icon.y + 8)
        for j, bar in enumerate(bars):
            bar.pos = (icon.x + 7 + j * 6, icon.y + 15)

    icon.bind(pos=place, size=place)
    if not icon_only:
        label(row, 'Учет техники', 48, 19, WHITE, True)


def field(p, value='', pwd=False, hint=''):
    entry = TextInput(
        text=show(value),
        multiline=False,
        password=pwd,
        font_size=15,
        padding=[10, 10],
        background_normal='',
        background_active='',
        background_disabled_normal='',
        background_color=rgb(WHITE),
        foreground_color=rgb(INK),
        cursor_color=rgb(BLUE),
        hint_text=hint,
        write_tab=False,
    )
    return put(p, entry, 40)


def modal(title, w=780, h=535):
    body = BoxLayout(orientation='vertical', padding=14, spacing=10)
    popup = Popup(
        title=title,
        title_color=rgb(INK),
        title_size=19,
        separator_color=rgb(LIGHT),
        content=body,
        size_hint=(None, None),
        size=(min(w, Window.width - 30), min(h, Window.height - 35)),
        background='',
        background_color=rgb(BG),
        auto_dismiss=False,
    )
    popup.open()
    return popup, body


def message(text, fn=None, title=None):
    if not title:
        title = 'Подтверждение' if fn else 'Учёт техники'
    popup, body = modal(title, 530, 260)
    paragraph(scroll(body), text, 16)
    bar = box(body, h=40)

    def confirm():
        popup.dismiss()
        if fn:
            fn()

    if fn:
        btn(bar, 'Отмена', popup.dismiss, bg=LIGHT)
    btn(bar, 'Подтвердить' if fn else 'Понятно', confirm, bg=BLUE, c=WHITE)


def _choose_option(button, title, opts, required):
    popup, body = modal(title, 640, 480)
    search = field(body, hint='Введите часть названия')
    area = scroll(body)

    def pick(key):
        button.val = key
        button.text = opts.get(key, 'Не выбрано')
        popup.dismiss()
        if hasattr(button, 'after'):
            button.after(key)

    def draw(*_):
        area.clear_widgets()
        if not required:
            btn(area, 'Не выбрано', lambda: pick(None), bg=LIGHT)
        query = search.text.casefold()
        for key, name in opts.items():
            if query in name.casefold():
                btn(area, name, lambda key=key: pick(key))
        if not area.children:
            label(area, 'Ничего не найдено')

    search.bind(text=draw)
    draw()
    btn(body, 'Отмена', popup.dismiss, bg=LIGHT)


class Form:

    def __init__(self, parent):
        self.parent = parent
        self.items = {}

    def add(self, k, title, value=None, opts=None, required=True, hint=''):
        group = box(self.parent, True, h=68, gap=3)
        label(group, title, 24, 13, SUB, True)
        if opts is not None:

            def choose():
                _choose_option(widget, title, opts, required)

            widget = btn(group, opts.get(value, 'Не выбрано'), choose, h=40)
            widget.val = value
        elif k == 'blocked':
            line = box(group, h=40, bg=NAV)
            widget = put(line, CheckBox(active=bool(value), color=rgb(WHITE)), 40, 46)
            status = label(line, '', 40, 14, WHITE, True)

            def update_status(_, active):
                status.text = 'Вход закрыт' if active else 'Вход разрешён'

            update_status(widget, widget.active)
            widget.bind(active=update_status)
        else:
            widget = field(group, value, k == 'password', hint)
        self.items[k] = (widget, title, required)
        return widget

    def values(self):
        data = {}
        for key, (widget, title, required) in self.items.items():
            if isinstance(widget, CheckBox):
                value = widget.active
            elif hasattr(widget, 'val'):
                value = widget.val
            elif key == 'password':
                value = widget.text or None
            else:
                value = widget.text.strip() or None
            if required and value is None:
                raise ValueError(f'Заполните поле «{title}». Продолжите ввод или нажмите «Отмена».')
            data[key] = value
        return data


class Table:

    def __init__(self, parent, headers, rows, render, action=None, weights=None):
        head = box(parent, h=42, bg=LIGHT, gap=1)
        for j, title in enumerate(headers):
            heading = label(head, title, None, 13, SUB, True)
            heading.size_hint_x = weights[j] if weights else 1

        self.area = scroll(parent)
        self.action = action
        self.selected = None
        self._selected_bar = None
        if not rows:
            label(self.area, 'Ничего не найдено', 54, 16, SUB)
        for row in rows:
            bar = box(self.area, h=66, bg=WHITE, gap=1)

            def select(row=row, bar=bar):
                self._select(row, bar)

            for j, value in enumerate(render(row)):
                text = show(value)
                color = STATUS_COLORS.get(text, INK)
                cell = btn(bar, text or '—', select, bg='#FFFFFF00', c=color, h=66, size=13)
                cell.shorten = False
                cell.bold = j == 0 or color != INK
                cell.halign = 'left'
                cell.padding = [3, 0]
                cell.size_hint_x = weights[j] if weights else 1

    def _select(self, row, bar):
        if self.selected is row and self.action:
            self.action()
            return
        if self._selected_bar is not None:
            self._selected_bar.fill.rgba = rgb(WHITE)
        bar.fill.rgba = rgb(PALE)
        self._selected_bar = bar
        self.selected = row

    def chosen(self):
        if self.selected is None:
            raise ValueError('Сначала выберите строку в таблице.')
        return self.selected
