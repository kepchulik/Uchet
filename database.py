import re
from datetime import date, datetime
from configparser import ConfigParser
from pathlib import Path
import psycopg
from psycopg.rows import dict_row

BASE = Path(__file__).resolve().parent
STATES = ['На складе','В эксплуатации','В ремонте','Потеряно','Списано']
PHASES = ['Принято в ремонт','В работе','Не подлежит ремонту']
ROLES = ['Сотрудник','Мастер','Специалист по учету']
CAT = {
 'employee': ('Сотрудники','employee_id',dict(surname='Фамилия',name='Имя',patron='Отчество',date_of_birth='Дата рождения',position='Должность',employee_role='Роль',room_id='Здание и кабинет')),
 'building': ('Здания','building_id',dict(address='Адрес здания')),
 'room': ('Помещения','room_id',dict(building_id='Здание',floor='Этаж',room_number='Номер',room_type_id='Тип помещения')),
 'equipment_type': ('Типы техники','type_id',dict(type_name='Тип оборудования')),
 'equipment_model': ('Модели','model_id',dict(type_id='Тип оборудования',manufacturer='Производитель',model_name='Модель'))
}
ASSETS = """SELECT e.*,m.type_id,t.type_name,m.model_name,m.manufacturer,b.building_id,b.address,r.room_number,
 concat_ws(' ',p.surname,p.name,p.patron) person,w.writeoff_date,w.writeoff_reason,h.repair_status
 FROM equipment e JOIN equipment_model m USING(model_id) JOIN equipment_type t USING(type_id)
 JOIN room r ON r.room_id=e.room_id JOIN building b USING(building_id)
 LEFT JOIN employee p ON p.employee_id=e.employee_id LEFT JOIN write_off w ON w.equipment_id=e.equipment_id
 LEFT JOIN repair h ON h.equipment_id=e.equipment_id AND h.repair_end_date IS NULL ORDER BY e.inventory_num"""
HISTORY = """SELECT movement_date dt,concat_ws(' · ',coalesce(new_status,'Перемещение'),address,room_number,surname,name) detail
 FROM movement JOIN room USING(room_id) JOIN building USING(building_id) LEFT JOIN employee USING(employee_id) WHERE equipment_id=%(i)s
 UNION ALL SELECT repair_start_date,concat_ws(' · ','Ремонт',surname,name,failure_reason,repair_status,to_char(repair_end_date,'DD.MM.YYYY'))
 FROM repair LEFT JOIN employee ON employee_id=master_id WHERE equipment_id=%(i)s
 UNION ALL SELECT service_date,'Обслуживание · '||description FROM maintenance WHERE equipment_id=%(i)s
 UNION ALL SELECT writeoff_date,'Причина списания · '||writeoff_reason FROM write_off WHERE equipment_id=%(i)s
 UNION ALL SELECT start_date,concat_ws(' · ','Выдача',surname,name,address,room_number,'до '||to_char(end_date,'DD.MM.YYYY'))
 FROM operation JOIN employee USING(employee_id) JOIN room r ON r.room_id=operation.room_id JOIN building USING(building_id) WHERE equipment_id=%(i)s
 UNION ALL SELECT arrival_date,'Поступление' FROM equipment WHERE equipment_id=%(i)s ORDER BY 1 DESC"""

def show(x):
    return x.strftime('%d.%m.%Y') if isinstance(x,date) else str(x) if x is not None else ''

def day(s):
    if isinstance(s,date): return s
    for fmt in ('%d.%m.%Y','%Y-%m-%d'):
        try: return datetime.strptime(s,fmt).date()
        except (ValueError,TypeError): pass
    raise ValueError('Укажите существующую дату в формате ДД.ММ.ГГГГ.')

def matches(row,f):
    if any(v is not None and row[k]!=v for k,v in f.items() if k in ('type_id','building_id','room_id','employee_id','status')): return False
    if f.get('q') and not any(f['q'].casefold() in show(row[k]).casefold() for k in ('inventory_num','serial_num','model_name','manufacturer')): return False
    if f.get('kind'):
        dt=row['writeoff_date'] if f['kind']==2 else row['arrival_date']
        if not dt or not f['start']<=dt<=f['end']: return False
    return True

def totals(rows):
    return 'Всего  {}      •      Потеряно  {}      •      Списано  {}'.format(len(rows),sum(x['status']=='Потеряно' for x in rows),sum(x['status']=='Списано' for x in rows))

class DB:
    def __init__(self,user,password,settings=None):
        cfg=ConfigParser()
        cfg.read(BASE/'config.ini',encoding='utf-8-sig')
        if not user or not password: raise ValueError('Введите логин и пароль.')
        self.user=user.lower()
        self.c=psycopg.connect(**(settings or dict(cfg['database'])),user=self.user,password=password,
            require_auth='scram-sha-256',connect_timeout=5,autocommit=True,row_factory=dict_row,
            options='-c search_path=pg_catalog,public -c statement_timeout=12000 -c lock_timeout=4000')
        try: self.scope=self.access()
        except Exception:
            self.c.close()
            raise

    def access(self):
        n=self.c.execute('SELECT vt.scope() AS n').fetchone()['n']
        if n is None: raise PermissionError('Доступ закрыт. Войдите заново.')
        return n

    def query(self,sql,args=None):
        if self.access()!=self.scope: raise PermissionError('Права изменены. Войдите заново.')
        cur=self.c.execute(sql,args)
        return cur.fetchall() if cur.description else []

    def directories(self):
        self.data={k:self.query(f'SELECT * FROM {k} ORDER BY {v[1]}') for k,v in CAT.items()}
        self.data['room_type']=self.query('SELECT * FROM room_type ORDER BY room_type_id')
        self.names={}
        for table,key,label in [
         ('building','building_id',lambda x:x['address']),
         ('room_type','room_type_id',lambda x:x['type_name']),
         ('room','room_id',lambda x:f"{self.names['building_id'][x['building_id']]} · {x['room_number']} ({self.names['room_type_id'][x['room_type_id']]})"),
         ('employee','employee_id',lambda x:' '.join(filter(None,[x['surname'],x['name'],x['patron']]))),
         ('equipment_type','type_id',lambda x:x['type_name']),
         ('equipment_model','model_id',lambda x:self.names['type_id'][x['type_id']]+' · '+x['model_name'])]:
            self.names[key]={x[key]:label(x) for x in self.data[table]}
        self.names['employee_role']={x:x for x in ROLES}
        self.names['status']={x:x for x in STATES}

    def catalog(self,t,pk,values=None):
        _,key,fields=CAT[t]
        if values is None:
            return self.query(f'DELETE FROM {t} WHERE {key}=%s',(pk,))
        data={k:values[k] for k in fields}
        if t=='employee': data['date_of_birth']=day(data['date_of_birth'])
        if t=='room':
            if not re.fullmatch('-?[0-9]{1,3}',data['floor']): raise ValueError('Этаж должен быть целым числом.')
        if pk:
            self.query(f"UPDATE {t} SET "+','.join(k+'=%s' for k in fields)+f" WHERE {key}=%s",[*data.values(),pk])
        else:
            self.query(f"INSERT INTO {t} ("+','.join(fields)+") VALUES ("+','.join(['%s']*len(fields))+")",list(data.values()))

    def save(self,a,v):
        for k in ['inventory_num','serial_num']:
            if not re.fullmatch(r'[a-zA-Zа-яА-ЯёЁ0-9][a-zA-Zа-яА-ЯёЁ0-9 ./_#()-]{0,49}',v[k]):
                raise ValueError('Номер должен начинаться с буквы или цифры. Максимум 50 символов.')
        args=[a.get('equipment_id'),a.get('revision'),v['inventory_num'],v['serial_num'],v['model_id'],
              day(v['arrival_date']),v.get('note'),v['room_id'],v.get('employee_id'),v['status'],
              day(v['dt']),v.get('reason'),v.get('phase')]
        return self.query('SELECT vt.save('+','.join(['%s']*13)+') AS id',args)[0]['id']

    def account(self,uid,v,delete=False):
        name=v.get('login','').lower()
        pwd=v.get('password')
        hashed=None
        if pwd:
            if len(pwd)<8: raise ValueError('Пароль должен содержать минимум 8 символов.')
            hashed=self.c.pgconn.encrypt_password(pwd.encode(),name.encode(),b'scram-sha-256').decode()
        self.query('SELECT vt.account(%s,%s,%s,%s,%s,%s,%s)',(uid,v.get('employee_id'),v.get('building_id'),name,hashed,v.get('blocked',False),delete))
