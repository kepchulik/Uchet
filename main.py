import logging

from kivy.config import Config

Config.set('graphics', 'width', '1240')
Config.set('graphics', 'height', '690')
Config.set('graphics', 'minimum_width', '1030')
Config.set('graphics', 'minimum_height', '580')
Config.set('input', 'mouse', 'mouse,disable_multitouch')

import psycopg
from kivy.app import App
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup

from database import DB
from screens import Screens
from widgets import (
    BG,
    BLUE,
    INK,
    MINT,
    NAV,
    SUB,
    WHITE,
    box,
    brand,
    btn,
    field,
    label,
    message,
    paragraph,
    rgb,
)


class Uchet(App):
    title = 'Система учета средств вычислительной техники и оргтехники'

    def build(self):
        Window.clearcolor = rgb(BG)
        self.db = None
        self.base = BoxLayout()
        self.login()
        return self.base

    def safe(self, action):
        try:
            if self.db and action != self.login and self.db.access() != self.db.scope:
                raise PermissionError('Права изменены. Войдите заново.')
            action()
        except PermissionError as error:
            self.login()
            message(str(error))
        except (psycopg.OperationalError, psycopg.errors.InsufficientPrivilege) as error:
            if self.db:
                self.login()
            message(
                'Проверьте логин, пароль, доступ к PostgreSQL и config.ini. '
                'Для входа нужна активная учётная запись и проверка SCRAM.\n'
                + str(error).partition('\n')[0][:175]
            )
        except (psycopg.errors.UniqueViolation, psycopg.errors.DuplicateObject) as error:
            if error.diag.constraint_name in ('vt_inventory', 'equipment_inventory_num_key'):
                message(
                    'Этот инвентарный номер уже занят. Измените его в строке и сохраните ещё раз.'
                )
            else:
                message('Такой номер, логин, сотрудник или название уже используется.')
        except psycopg.errors.ForeignKeyViolation:
            message('Запись связана с другими данными. Проверьте справочники и историю операций.')
        except psycopg.errors.CheckViolation:
            message('Проверьте длину полей и допустимые значения.')
        except psycopg.Error as error:
            message(error.diag.message_primary or 'Ошибка базы данных.')
        except (ValueError, OSError) as error:
            message(str(error) or 'Не удалось выполнить действие.')
        except Exception:
            logging.getLogger(__name__).exception('Ошибка при выполнении действия')
            message('Не удалось выполнить действие. Подробности в окне консоли.')

    def on_stop(self):
        if self.db:
            self.db.close()
            self.db = None

    def login(self):
        for widget in list(Window.children):
            if isinstance(widget, Popup):
                widget.dismiss()
        self.on_stop()
        self.screens = None
        self.base.clear_widgets()

        left = box(self.base, True, pad=[40, 44], bg=NAV, radius=0)
        left.size_hint_x = 0.4
        box(left)
        brand(left, icon_only=True)
        heading = label(
            left,
            'Система учета\nсредств вычислительной\nтехники и оргтехники',
            150,
            32,
            WHITE,
            True,
        )

        def fit_title(_, width):
            heading.font_size = min(39, max(18, (width - 16) / 12.6))
            heading.height = heading.font_size * 4.8

        heading.bind(width=fit_title)
        box(left)
        right = box(self.base, True, pad=[max(58, int(Window.width * 0.095)), 22])
        right.size_hint_x = 0.6
        box(right)
        label(right, 'Вход в систему', 74, 31, INK, True)
        label(right, 'Логин', 23, 14, SUB, True)
        user = field(right)
        label(right, 'Пароль', 23, 14, SUB, True)
        password = field(right, pwd=True)
        box(right, h=16)

        def enter():
            self.db = DB(user.text.strip(), password.text)
            password.text = ''
            self.screens = Screens(self.db, self.refresh)
            self.page('Оборудование')

        btn(right, 'Войти', enter, bg=BLUE, c=WHITE, h=44, size=16)
        user.bind(on_text_validate=lambda *_: setattr(password, 'focus', True))
        password.bind(on_text_validate=lambda *_: self.safe(enter))
        box(right)

    def refresh(self):
        self.page(self.section)

    def page(self, name):
        title, display = self.screens.pages[name]
        self.db.directories()
        self.base.clear_widgets()
        self.section = name

        nav = box(self.base, True, width=215, pad=[14, 24], gap=7, bg=NAV, radius=0)
        brand(nav)
        for item in self.screens.pages:
            color = '#295363' if name == item else NAV
            btn(nav, item, lambda item=item: self.page(item), bg=color, c=WHITE, h=46, size=16)
        box(nav)
        label(nav, self.db.user, 26, 16, WHITE, True)
        role = 'Специалист по учёту' if self.db.scope else 'Администратор'
        label(nav, role, 24, 14, MINT)
        paragraph(nav, self.db.names['building_id'].get(self.db.scope, 'Все здания'), 13, '#C8DAE0')
        btn(nav, 'Выйти', self.login, bg='#264958', c=WHITE)

        body = box(self.base, True, pad=[22, 21], gap=12)
        label(body, 'Учёт техники    /    ' + name, 24, 14, SUB)
        label(body, title, 42, 28, INK, True)
        display(body)


if __name__ == '__main__':
    Uchet().run()
