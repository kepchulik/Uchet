SELECT session_user AS "Логин",
       pg_has_role(session_user,'vt_admin','USAGE') AS "Администратор",
       pg_has_role(session_user,'vt_staff','USAGE') AS "Специалист",
       vt.scope() AS "Здание (0 = все)",
       has_function_privilege(session_user,
         'vt.account(integer,integer,integer,text,text,boolean,boolean)','EXECUTE') AS "Управление логинами",
       has_table_privilege(session_user,'public.equipment','UPDATE') AS "Прямая правка таблицы",
       count(*) AS "Карточек",
       string_agg(inventory_num,', ' ORDER BY inventory_num) AS "Видимые номера"
FROM public.equipment;
