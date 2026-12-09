from kivy.config import Config
Config.set('graphics','width','1240')
Config.set('graphics','height','690')
Config.set('input','mouse','mouse,disable_multitouch')
from kivy.app import App
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.checkbox import CheckBox
from kivy.graphics import Color,RoundedRectangle,Rectangle
from kivy.utils import get_color_from_hex as rgb
from kivy.clock import Clock
from database import *
from reports import pdf

NAV='#153341'; INK='#173645'; BG='#F2F5F7'; BLUE='#2057E5'; LIGHT='#E4ECF2'
WHITE='#FFFFFF'; SUB='#496474'; MINT='#A0E8D4'; RED='#AB3545'; PALE='#DBE8FF'
Window.clearcolor=rgb(BG)
Window.minimum_width=1030
Window.minimum_height=580

def paint(w,c,r=6):
    with w.canvas.before:
        color=Color(*rgb(c))
        rect=RoundedRectangle(pos=w.pos,size=w.size,radius=[r]) if r else Rectangle(pos=w.pos,size=w.size)
    def sync(*_): rect.pos=w.pos; rect.size=w.size
    w.bind(pos=sync,size=sync)
    w.fill=color
    return w

def put(p,w,h=None,width=None):
    if h is not None: w.size_hint_y=None; w.height=h
    if width is not None: w.size_hint_x=None; w.width=width
    p.add_widget(w)
    return w

def box(p,vertical=False,h=None,width=None,gap=9,pad=0,bg=None,radius=6):
    w=put(p,BoxLayout(orientation='vertical' if vertical else 'horizontal',spacing=gap,padding=pad),h,width)
    return paint(w,bg,radius) if bg else w

def align(w):
    w.bind(size=lambda o,s:setattr(o,'text_size',(s[0]-12,s[1])))
    return w

def label(p,s,h=28,size=15,c=INK,bold=False,width=None):
    return put(p,align(Label(text=show(s),font_size=size,bold=bold,color=rgb(c),halign='left',valign='middle',shorten='\n' not in show(s),shorten_from='right')),h,width)

def paragraph(p,s,size=15,c=INK):
    w=put(p,Label(text=s,font_size=size,color=rgb(c),halign='left',valign='middle',padding=(6,5),size_hint_y=None))
    w.bind(width=lambda o,n:setattr(o,'text_size',(n,None)),texture_size=lambda o,t:setattr(o,'height',t[1]+4))
    return w

def scroll(p,cols=1):
    view=put(p,ScrollView(do_scroll_x=False,bar_width=6,scroll_type=['bars','content']))
    g=put(view,GridLayout(cols=cols,size_hint_y=None,spacing=9,padding=[1,2,9,4]))
    g.bind(minimum_height=g.setter('height'))
    return g

def btn(p,s,fn,w=None,bg=WHITE,c=INK,h=38,size=14):
    b=put(p,Button(text=s,valign='middle',halign='center',font_size=size,bold=True,color=rgb(c),background_normal='',background_down='',background_color=(0,0,0,0),shorten=True,shorten_from='right'),h,w)
    align(b)
    paint(b,bg)
    b.bind(on_press=lambda *_:setattr(b.fill,'rgba',rgb('#42739D' if c==WHITE else '#B8D3F8')),
           on_release=lambda *_:(setattr(b.fill,'rgba',rgb(bg)),App.get_running_app().safe(fn)))
    return b

def brand(p,icon_only=False):
    row=box(p,h=48,gap=4)
    icon=box(row,width=32)
    with icon.canvas:
        Color(*rgb(MINT))
        tile=RoundedRectangle(radius=[7],size=(31,31))
        Color(*rgb(NAV))
        bars=[RoundedRectangle(radius=[1.5],size=(4,7+5*j)) for j in range(3)]
    def place(*_):
        tile.pos=(icon.x,icon.y+8)
        for j,r in enumerate(bars): r.pos=(icon.x+7+j*6,icon.y+15)
    icon.bind(pos=place,size=place)
    if not icon_only: label(row,'Учет техники',48,19,WHITE,True)

def field(p,value='',pwd=False,hint=''):
    return put(p,TextInput(text=show(value),multiline=False,password=pwd,font_size=15,padding=[10,10],
       background_normal='',background_active='',background_disabled_normal='',background_color=rgb(WHITE),foreground_color=rgb(INK),
       cursor_color=rgb(BLUE),hint_text=hint,write_tab=False),40)

def modal(title,w=780,h=535):
    body=BoxLayout(orientation='vertical',padding=14,spacing=10)
    pop=Popup(title=title,title_color=rgb(INK),title_size=19,separator_color=rgb(LIGHT),content=body,
              size_hint=(None,None),size=(min(w,Window.width-30),min(h,Window.height-35)),
              background='',background_color=rgb(BG),auto_dismiss=False)
    pop.open()
    return pop,body

def message(text,fn=None,title=None):
    p,b=modal(title or ('Подтверждение' if fn else 'Учёт техники'),530,260)
    paragraph(scroll(b),text,16)
    bar=box(b,h=40)
    if fn: btn(bar,'Отмена',p.dismiss,bg=LIGHT)
    btn(bar,'Подтвердить' if fn else 'Понятно',lambda:(p.dismiss(),fn() if fn else None),bg=BLUE,c=WHITE)

class Form:
    def __init__(self,parent):
        self.parent=parent
        self.items={}
    def add(self,k,title,value=None,opts=None,required=True,hint=''):
        b=box(self.parent,True,h=68,gap=3)
        label(b,title,24,13,SUB,True)
        if opts is not None:
            def choose():
                p,z=modal(title,640,480)
                search=field(z,hint='Введите часть названия')
                area=scroll(z)
                def pick(key):
                    w.val=key; w.text=opts.get(key,'Не выбрано'); p.dismiss()
                    if hasattr(w,'after'): w.after(key)
                def draw(*args):
                    area.clear_widgets()
                    if not required: btn(area,'Не выбрано',lambda:pick(None),bg=LIGHT)
                    for key,name in opts.items():
                        if search.text.casefold() in name.casefold(): btn(area,name,lambda key=key:pick(key))
                    if not area.children: label(area,'Ничего не найдено')
                search.bind(text=draw); draw()
                btn(z,'Отмена',p.dismiss,bg=LIGHT)
            w=btn(b,opts.get(value,'Не выбрано'),choose,h=40)
            w.val=value
        elif k=='blocked':
            line=box(b,h=40,bg=NAV)
            w=put(line,CheckBox(active=bool(value),color=rgb(WHITE)),40,46)
            status=label(line,'Вход закрыт' if value else 'Вход разрешён',40,14,WHITE,True)
            w.bind(active=lambda _,v:setattr(status,'text','Вход закрыт' if v else 'Вход разрешён'))
        else: w=field(b,value,k=='password',hint)
        self.items[k]=(w,title,required)
        return w
    def values(self):
        data={}
        for k,(w,title,required) in self.items.items():
            if isinstance(w,CheckBox): v=w.active
            elif hasattr(w,'val'): v=w.val
            else: v=(w.text if k=='password' else w.text.strip()) or None
            if required and v is None: raise ValueError('Заполните поле «'+title+'». Продолжите ввод или нажмите «Отмена».')
            data[k]=v
        return data

def next_inventory(rows):
    # Берём последнее число в номере и сохраняем формат самой большой записи.
    best = None
    for row in rows:
        match = re.fullmatch(r'(.*?)([0-9]+)([^0-9]*)', row['inventory_num'].strip())
        if match:
            prefix, digits, suffix = match.groups()
            candidate = (int(digits), len(digits), prefix, suffix)
            if best is None or candidate > best:
                best = candidate
    if best is None:
        return 'ИНВ-001'
    number, width, prefix, suffix = best
    return prefix + str(number + 1).zfill(width) + suffix


class Uchet(App):
    suggested_number = 'ИНВ-001' 
    title='Система учета средств вычислительной техники и оргтехники'
    db=None
    def build(self):
        self.base=BoxLayout()
        self.login()
        return self.base
    def safe(self,fn):
        try:
            if self.db and fn!=self.login and self.db.access()!=self.db.scope: raise PermissionError('Права изменены. Войдите заново.')
            fn()
        except (psycopg.OperationalError,PermissionError,psycopg.errors.InsufficientPrivilege) as ex:
            if self.db: self.login()
            message(str(ex) if isinstance(ex,PermissionError) else 'Проверьте логин, пароль, доступ к PostgreSQL и config.ini. Для входа нужна активная учётная запись и проверка SCRAM.\n'+str(ex).splitlines()[0][:175])
        except (psycopg.errors.UniqueViolation,psycopg.errors.DuplicateObject) as exc:
            if exc.diag.constraint_name in ('vt_inventory','equipment_inventory_num_key'):
                message('Этот инвентарный номер уже занят. Измените его в строке и сохраните ещё раз.')
            else:
                message('Такой номер, логин, сотрудник или название уже используется.')
        except psycopg.errors.ForeignKeyViolation: message('Запись связана с другими данными. Проверьте справочники и историю операций.')
        except psycopg.errors.CheckViolation: message('Проверьте длину полей и допустимые значения.')
        except psycopg.Error as ex: message(ex.diag.message_primary or 'Ошибка базы данных.')
        except Exception as ex: message(str(ex) or 'Не удалось выполнить действие.')
    def on_stop(self):
        if self.db: self.db.c.close()
    def login(self):
        for w in list(Window.children):
            if isinstance(w,Popup): w.dismiss()
        self.on_stop(); self.db=None
        self.selected=None; self.body=None; self.results=None
        self.base.clear_widgets()
        left=box(self.base,True,pad=[40,44],bg=NAV,radius=0)
        left.size_hint_x=.4
        box(left)
        brand(left,icon_only=True)
        heading=label(left,'Система учета\nсредств вычислительной\nтехники и оргтехники',150,32,WHITE,True)
        def fit_title(_,width):
            heading.font_size=min(39,max(18,(width-16)/12.6))
            heading.height=heading.font_size*4.8
        heading.bind(width=fit_title)
        box(left)
        right=box(self.base,True,pad=[max(58,int(Window.width*.095)),22]); right.size_hint_x=.6
        box(right); label(right,'Вход в систему',74,31,INK,True)
        label(right,'Логин',23,14,SUB,True); u=field(right)
        label(right,'Пароль',23,14,SUB,True); pw=field(right,pwd=True)
        box(right,h=16)
        def enter():
            self.db=DB(u.text.strip(),pw.text)
            pw.text=''
            self.page('Оборудование')
        btn(right,'Войти',enter,bg=BLUE,c=WHITE,h=44,size=16)
        u.bind(on_text_validate=lambda *_:setattr(pw,'focus',True))
        pw.bind(on_text_validate=lambda *_:self.safe(enter))
        box(right)
    def page(self,name):
        self.db.directories()
        self.base.clear_widgets(); self.section=name
        nav=box(self.base,True,width=215,pad=[14,24],gap=7,bg=NAV,radius=0)
        brand(nav)
        names=['Оборудование','Справочники','Отчёты','Помощь']
        if not self.db.scope: names.append('Пользователи')
        for item in names:
            btn(nav,item,lambda item=item:self.page(item),bg='#295363' if name==item else NAV,c=WHITE,h=46,size=16)
        box(nav)
        label(nav,self.db.user,26,16,WHITE,True)
        label(nav,'Специалист по учёту' if self.db.scope else 'Администратор',24,14,MINT)
        paragraph(nav,self.db.names['building_id'].get(self.db.scope,'Все здания'),13,'#C8DAE0')
        btn(nav,'Выйти',self.login,bg='#264958',c=WHITE)
        self.body=box(self.base,True,pad=[22,21],gap=12)
        label(self.body,'Учёт техники    /    '+name,24,14,SUB)
        label(self.body,{'Оборудование':'Реестр оборудования','Пользователи':'Управление пользователями','Помощь':'Руководство пользователя','Отчёты':'Параметры отчёта'}.get(name,name),42,28,INK,True)
        {'Оборудование':self.assets,'Справочники':self.catalog,'Пользователи':self.accounts,'Отчёты':self.reports,'Помощь':self.help_page}[name]()
    def table(self,parent,headers,rows,render,action=None,weights=None):
        head=box(parent,h=42,bg=LIGHT,gap=1)
        for j,t in enumerate(headers):
            label(head,t,None,13,SUB,True).size_hint_x=weights[j] if weights else 1
        area=scroll(parent)
        self.table_area=area
        self.selected=None
        def select(row,bar):
            if self.selected is row and action: action(); return
            for child in area.children: child.fill.rgba=rgb(WHITE)
            bar.fill.rgba=rgb(PALE); self.selected=row
        if not rows: label(area,'Ничего не найдено',54,16,SUB)
        for row in rows:
            bar=box(area,h=66,bg=WHITE,gap=1)
            for j,val in enumerate(render(row)):
                c={'Списано':RED,'В ремонте':'#A45B0D','Потеряно':RED,'В эксплуатации':'#08725C'}.get(show(val),INK)
                cell=btn(bar,show(val) or '—',lambda row=row,bar=bar:select(row,bar),bg='#FFFFFF00',c=c,h=66,size=13)
                cell.shorten=False; cell.bold=j==0 or c!=INK; cell.halign='left'; cell.padding=[3,0]
                cell.size_hint_x=weights[j] if weights else 1
    def chosen(self):
        if not self.selected: raise ValueError('Сначала выберите строку в таблице.')
        return self.selected
    def done(self,p):
        p.dismiss(); self.page(self.section)
    def assets(self,f=None):
        f=f or {}
        bar=box(self.body,h=40)
        btn(bar,'Карточка',lambda:self.card(self.chosen()))
        btn(bar,'Добавить',lambda:self.draft(),bg=BLUE,c=WHITE)
        btn(bar,'Поиск',lambda:self.filters(False))
        btn(bar,'Списать',lambda:self.card(self.chosen(),True),c=RED)
        def erase():
            a=self.chosen()
            def run():
                self.db.query('SELECT vt.erase(%s,%s)',(a['equipment_id'],a['revision']))
                self.page(self.section)
            message('Удалить ошибочное поступление '+a['inventory_num']+'?',run)
        btn(bar,'Удалить',erase,c=RED)
        self.results=box(self.body,True)
        self.show_rows(f)
    def show_rows(self,f):
        self.results.clear_widgets()
        rows=[a for a in self.db.query(ASSETS) if matches(a,f)]
        if not f.get('kind'):
            self.suggested_number=next_inventory(rows)
        info=box(self.results,h=38)
        label(info,totals(rows),36,14,SUB,True)
        if f.get('kind'):
            btn(info,'Сохранить PDF',lambda:self.export(f,rows),170,BLUE,WHITE)
        elif f: btn(info,'Сбросить поиск',lambda:self.show_rows({}),165,bg=LIGHT)
        keys=['inventory_num','serial_num','type_name','model_name','person','address','room_number','status']
        headers=['Инв. №','Серийный №','Тип','Модель','Сотрудник','Здание','Каб.','Статус']
        if f.get('kind')==2:
            keys[2]='writeoff_date'; keys[4]='writeoff_reason'; headers[2]='Списано'; headers[4]='Причина'
        self.table(self.results,headers,rows,lambda a:[a[k] for k in keys],lambda:self.card(self.chosen()),[1,1.1,1,1.6,1.35,1.4,.55,1.1])
    def draft(self,t=None):
        area=self.table_area
        if getattr(area,'draft',False):
            area.parent.scroll_y=1
            return
        area.draft=True
        wrap=BoxLayout(orientation='vertical',size_hint_y=None,height=220,padding=9,spacing=6)
        area.add_widget(paint(wrap,PALE),index=len(area.children))
        area.parent.scroll_y=1
        g=put(wrap,GridLayout(cols=4,spacing=6),144)
        f=Form(g)
        if t:
            for k,n in CAT[t][2].items():
                f.add(k,n,None,self.db.names.get(k),k!='patron',hint='ДД.ММ.ГГГГ' if k=='date_of_birth' else '')
        else:
            f.add('inventory_num','Инвентарный номер',self.suggested_number)
            f.add('serial_num','Серийный номер')
            f.add('model_id','Тип и модель',None,self.db.names['model_id'])
            rooms={x['room_id']:self.db.names['room_id'][x['room_id']] for x in self.db.data['room']
                   if x['room_type_id']==2 and self.db.scope in (0,x['building_id'])}
            f.add('room_id','Склад',next(iter(rooms)) if len(rooms)==1 else None,rooms)
            f.add('arrival_date','Дата поступления',date.today())
            f.add('note','Примечание',required=False)
        bar=box(wrap,h=40)
        box(bar)
        def cancel():
            area.remove_widget(wrap); area.draft=False
        def save():
            try: data=f.values()
            except ValueError as ex:
                pop,b=modal('Строка не сохранена',540,235)
                paragraph(b,str(ex))
                actions=box(b,h=40)
                btn(actions,'Отменить создание',lambda:(pop.dismiss(),cancel()))
                btn(actions,'Продолжить ввод',pop.dismiss,bg=BLUE,c=WHITE)
                return
            if t: self.db.catalog(t,None,data)
            else:
                data.update(status=STATES[0],dt=data['arrival_date'])
                self.db.save({},data)
            self.page(self.section)
        btn(bar,'Отмена',cancel,115)
        btn(bar,'Сохранить новую строку',save,228,BLUE,WHITE)

    def card(self,a,write=False):
        new=not a
        if write and a['status']=='Списано': raise ValueError('Оборудование уже списано.')
        p,b=modal('Новое поступление' if new else ('Списание • ' if write else 'Карточка • ')+a['inventory_num'],1090,640)
        area=box(b,gap=18)
        left=box(area,True); left.size_hint_x=.64
        g=scroll(left,2); f=Form(g); names=self.db.names
        f.add('inventory_num','Инвентарный номер',a.get('inventory_num',self.suggested_number))
        f.add('serial_num','Серийный номер',a.get('serial_num'))
        f.add('model_id','Тип и модель',a.get('model_id'),names['model_id'])
        f.add('arrival_date','Дата поступления',a.get('arrival_date',date.today()))
        state=f.add('status','Статус','Списано' if write else a.get('status',STATES[0]),names['status'])
        state.disabled=new or write
        rooms={x['room_id']:names['room_id'][x['room_id']] for x in self.db.data['room']
               if (not self.db.scope or x['building_id']==self.db.scope or x['room_type_id']==2)
               and (not new or (x['room_type_id']==2 and self.db.scope in (0,x['building_id'])))}
        room=f.add('room_id','Здание и помещение',a.get('room_id'),rooms)
        people={x['employee_id']:names['employee_id'][x['employee_id']]+' · '+x['employee_role'] for x in self.db.data['employee']}
        person=f.add('employee_id','Ответственный / мастер',a.get('employee_id'),people,False)
        dt=f.add('dt','Дата операции',date.today())
        note=f.add('note','Примечание',a.get('note'),required=False)
        reason=f.add('reason','Причина ремонта / списания',required=False)
        phase=f.add('phase','Статус ремонта',a.get('repair_status') or PHASES[0],{x:x for x in PHASES},False)
        def toggle(s):
            room.disabled=s in ('В ремонте','Списано','Потеряно')
            person.disabled=s not in ('В эксплуатации','В ремонте')
            reason.disabled=s not in ('Списано','В ремонте') or s==a.get('status')
            phase.disabled=s!='В ремонте'
            if s=='В ремонте' and a.get('status')!='В ремонте':
                person.val=None; person.text='Выберите мастера'
            if s=='В эксплуатации' and a.get('status')=='В ремонте':
                person.val=None; person.text='Выберите сотрудника'
        state.after=toggle; toggle(state.val)
        if new: dt.disabled=True
        right=box(area,True,pad=12,bg=WHITE); right.size_hint_x=.36
        label(right,'Поступление' if new else 'История операций',32,18,INK,True)
        hist=scroll(right)
        if new:
            paragraph(hist,'Выберите склад своего здания. Тип определяется выбранной моделью. Новые модели и помещения добавляются в справочниках.')
            paragraph(hist,'После сохранения откройте карточку, выберите «В эксплуатации», укажите кабинет и ответственного.')
        else:
            for x in self.db.query(HISTORY,{'i':a['equipment_id']}):
                label(hist,x['dt'],22,13,BLUE,True)
                paragraph(hist,x['detail'],14)
        if a.get('status')=='Списано':
            for w,_,_ in f.items.values(): w.disabled=True
        bar=box(b,h=40)
        btn(bar,'Отмена' if a.get('status')!='Списано' else 'Закрыть',p.dismiss,bg=LIGHT)
        if a.get('status')=='Списано': return
        if not new and not write and a['status']!='Потеряно':
            btn(bar,'Обслуживание',lambda:self.service(a,p))
            if a['status']!='В ремонте' and not write:
                def repair():
                    state.val=STATES[2]; state.text='В ремонте'; toggle(state.val)
                btn(bar,'Передать в ремонт',repair)
        def save():
            v=f.values()
            if v['status']=='В ремонте' and not v['phase']: raise ValueError('Укажите статус ремонта.')
            if new: v['dt']=v['arrival_date']
            def commit():
                self.db.save(a,v)
                self.done(p)
            if new: commit()
            else: message('Сохранить изменения для '+a['inventory_num']+'?\nСтатус — '+v['status']+'\nДата — '+v['dt'],commit)
        btn(bar,'Списать' if write else 'Сохранить',save,bg=RED if write else BLUE,c=WHITE)

    def service(self,a,card):
        p,b=modal('Техническое обслуживание',580,340)
        f=Form(b); f.add('dt','Дата обслуживания',date.today()); f.add('description','Выполненные работы')
        bar=box(b,h=40); btn(bar,'Отмена',p.dismiss)
        def save():
            v=f.values()
            self.db.query('SELECT vt.service(%s,%s,%s,%s)',(a['equipment_id'],a['revision'],day(v['dt']),v['description']))
            p.dismiss(); self.done(card)
        btn(bar,'Сохранить',save,bg=BLUE,c=WHITE)

    def catalog(self):
        tabs=box(self.body,h=40)
        t=getattr(self,'current_catalog','employee')
        for k,(title,key,fields) in CAT.items():
            def switch(k=k):
                self.current_catalog=k; self.page('Справочники')
            btn(tabs,title,switch,bg=BLUE if t==k else WHITE,c=WHITE if t==k else INK)
        title,key,fields=CAT[t]
        bar=box(self.body,h=41)
        search=field(bar,hint='Поиск по справочнику')
        def edit(a):
            p,b=modal(('Редактировать' if a else 'Добавить')+'  /  '+title,810,500)
            f=Form(scroll(b,2))
            for k,n in fields.items():
                f.add(k,n,a.get(k),self.db.names.get(k),k!='patron',hint='ДД.ММ.ГГГГ' if k=='date_of_birth' else '')
            bar=box(b,h=40); btn(bar,'Отмена',p.dismiss,bg=LIGHT)
            def save():
                data=f.values()
                def commit():
                    self.db.catalog(t,a.get(key),data); self.done(p)
                if a: message('Сохранить изменения в справочнике?',commit)
                else: commit()
            btn(bar,'Сохранить',save,bg=BLUE,c=WHITE)
        def delete():
            a=self.chosen()
            def run():
                self.db.catalog(t,a[key]); self.page(self.section)
            message('Удалить запись?\n'+' · '.join(map(show,render(a))),run)
        btn(bar,'Добавить',lambda:self.draft(t),130,BLUE,WHITE)
        btn(bar,'Редактировать',lambda:edit(self.chosen()),155)
        btn(bar,'Удалить',delete,110,c=RED)
        res=box(self.body,True)
        def render(a): return [self.db.names.get(k,{}).get(a[k],a[k]) for k in fields]
        def refresh(*_):
            res.clear_widgets()
            rows=[a for a in self.db.data[t] if search.text.casefold() in ' '.join(map(show,render(a))).casefold()]
            self.table(res,list(fields.values()),rows,render,lambda:edit(self.chosen()),[1,.8,1,1,1.3,1.3,1.8] if t=='employee' else None)
        search.bind(text=refresh); refresh()

    def accounts(self):
        rows=self.db.query('SELECT user_id,employee_id,building_id,login,is_blocked FROM user_account WHERE role_id=2 ORDER BY login')
        names=self.db.names
        def edit(a):
            p,b=modal('Учётная запись специалиста',760,450)
            f=Form(scroll(b,2))
            f.add('login','Логин',a.get('login'),hint='Латинские буквы, цифры, _')
            f.add('password','Пароль',required=not a,hint='Оставьте пустым без изменений' if a else 'Минимум 8 символов')
            f.add('building_id','Доступное здание',a.get('building_id'),names['building_id'])
            choices={x['employee_id']:names['employee_id'][x['employee_id']] for x in self.db.data['employee'] if x['employee_role']==ROLES[2]}
            f.add('employee_id','Специалист по учёту',a.get('employee_id'),choices)
            f.add('blocked','Временно заблокировать',a.get('is_blocked'),required=False)
            bar=box(b,h=40); btn(bar,'Отмена',p.dismiss,bg=LIGHT)
            def save():
                v=f.values()
                def commit():
                    self.db.account(a.get('user_id'),v); self.done(p)
                message('Сохранить учётную запись '+v['login']+'?',commit)
            btn(bar,'Сохранить',save,bg=BLUE,c=WHITE)
        def erase():
            a=self.chosen()
            def run():
                self.db.account(a['user_id'],{},True); self.page(self.section)
            message('Удалить логин PostgreSQL '+a['login']+'? Сотрудник останется в справочнике.',run)
        bar=box(self.body,h=40)
        btn(bar,'Создать',lambda:edit({}),bg=BLUE,c=WHITE)
        btn(bar,'Редактировать',lambda:edit(self.chosen()))
        btn(bar,'Удалить запись',erase,c=RED)
        self.table(self.body,['Логин','Сотрудник','Доступное здание','Состояние'],rows,
            lambda a:[a['login'],names['employee_id'][a['employee_id']],names['building_id'][a['building_id']],'Заблокирован' if a['is_blocked'] else 'Активен'],lambda:edit(self.chosen()))

    def filters(self,report):
        if report:
            p=None
            grid=put(self.body,GridLayout(cols=4,spacing=10),148)
        else:
            p,b=modal('Поиск оборудования',810,465)
            grid=scroll(b,2)
        f=Form(grid)
        if report:
            f.add('kind','Вид отчёта',1,{1:'Инвентаризация',2:'Списание'})
            f.add('start','Начало периода',date(2000,1,1))
            f.add('end','Конец периода',date.today())
        else:
            f.add('q','Инв. №, серийный № или модель',required=False)
            f.add('status','Статус',None,self.db.names['status'],False)
        for key,title in [('building_id','Здание'),('room_id','Кабинет'),('type_id','Тип оборудования'),('employee_id','Сотрудник')]:
            choices=self.db.names[key]
            if self.db.scope and key=='building_id': choices={self.db.scope:choices[self.db.scope]}
            if self.db.scope and key=='room_id':
                choices={x['room_id']:choices[x['room_id']] for x in self.db.data['room'] if x['building_id']==self.db.scope}
            f.add(key,title,self.db.scope or None if key=='building_id' else None,choices,False)
        def go():
            v=f.values()
            if report:
                v['start']=day(v['start']); v['end']=day(v['end'])
                if v['start']>v['end']: raise ValueError('Начало периода позже окончания.')
            self.show_rows(v)
            if p: p.dismiss()
        if report:
            wrap=box(grid,True,h=68); box(wrap,h=20)
            btn(wrap,'Сформировать отчёт',go,bg=BLUE,c=WHITE)
        else:
            bar=box(b,h=40); btn(bar,'Отмена',p.dismiss,bg=LIGHT)
            btn(bar,'Найти',go,bg=BLUE,c=WHITE)
        return go
    def reports(self):
        go=self.filters(True)
        self.results=box(self.body,True); go()
    def export(self,f,rows):
        from tkinter import Tk,filedialog
        root=Tk(); root.withdraw(); root.attributes('-topmost',True)
        try: path=filedialog.asksaveasfilename(parent=root,title='Сохранение отчёта',defaultextension='.pdf',filetypes=[('PDF','*.pdf')],initialfile='Отчёт_'+date.today().isoformat()+'.pdf')
        finally: root.destroy()
        if not path: return
        if self.db.access()!=self.db.scope: raise PermissionError('Права изменены.')
        title='Отчёт о списании оборудования' if f['kind']==2 else 'Отчёт об инвентаризации оборудования'
        params=[show(f['start'])+' — '+show(f['end'])]
        for k,txt in [('building_id','Все доступные здания'),('room_id','Все помещения'),('type_id','Все типы'),('employee_id','Все сотрудники')]:
            params.append(self.db.names[k].get(f[k],txt))
        pdf(path,rows,title,params,self.db.user)
        message('Отчёт сохранён. Откройте PDF для печати.\n'+path)
    def help_page(self):
        g=scroll(self.body)
        for title,txt in HELP:
            if title=='Управление пользователями' and self.db.scope: continue
            label(g,title,31,18,INK,True); paragraph(g,txt,15,SUB)

HELP=[
 ('Карточка оборудования','Нажмите на строку и выберите «Карточка» или нажмите на неё повторно. Справа находится история операций. Для поиска введите часть номера или модели и выберите фильтры.'),
 ('Поступление и выдача','Добавьте тип и модель в справочниках. В реестре нажмите «Добавить», проверьте предложенный инвентарный номер, укажите серийный номер, дату и склад. Для выдачи откройте карточку, выберите «В эксплуатации», кабинет, ответственного и дату операции.'),
 ('Перемещение','Измените помещение или ответственного. Для другого здания выберите «На складе» и склад получателя. После передачи карточка будет доступна специалисту нового здания.'),
 ('Ремонт и обслуживание','Нажмите «Передать в ремонт», укажите мастера, причину и дату. Кабинет определяется по мастеру. Для возврата выберите «В эксплуатации», кабинет и получателя. Услуги без смены статуса вносите через «Обслуживание».'),
 ('Потеря и списание','Выберите «Потеряно» и дату обнаружения. При обнаружении техники оформите выдачу или возврат на склад. Для списания нужны дата, причина и подтверждение. Списанная карточка сохраняется. Удалить можно ошибочное поступление без дальнейших операций.'),
 ('Справочники','Создайте здание, его склад и кабинеты, затем сотрудников. В строке поиска можно ввести часть адреса, фамилии или должности. Даты вводятся в формате ДД.ММ.ГГГГ.'),
 ('Отчёты','Укажите вид, период и фильтры, нажмите «Сформировать отчёт». Проверьте результат и выберите «Сохранить PDF». В графе наличия можно ставить отметки на распечатке.'),
 ('Управление пользователями','Присвойте сотруднику роль «Специалист по учету». В разделе «Пользователи» создайте логин и выберите здание. Для блокировки отредактируйте запись, установите флажок и сохраните.'),
 ('Выход','Нажмите «Выйти» в нижней части боковой панели. Соединение с базой закроется.')]
if __name__=='__main__':
    Uchet().run()
