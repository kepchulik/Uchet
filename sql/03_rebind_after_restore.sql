BEGIN;
DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM public.user_account a LEFT JOIN pg_roles p ON p.rolname=a.login
 WHERE p.oid IS NULL OR p.rolsuper OR p.rolcreaterole OR p.rolbypassrls OR
 NOT pg_has_role(p.oid,CASE WHEN a.role_id=1 THEN 'vt_admin'::name ELSE 'vt_staff'::name END,'MEMBER'))
 THEN RAISE EXCEPTION 'Проверьте наличие и права всех восстановленных ролей.'; END IF;
END $$;
ALTER TABLE public.user_account DROP CONSTRAINT user_account_pg_id_key;
UPDATE public.user_account a SET pg_id=p.oid,password_hash=p.rolpassword
 FROM pg_authid p WHERE p.rolname=a.login;
ALTER TABLE public.user_account ADD UNIQUE(pg_id);
COMMIT;
