BEGIN;
CREATE OR REPLACE FUNCTION vt.guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
 IF TG_TABLE_NAME='room' THEN
  IF (OLD.building_id,OLD.room_type_id) IS DISTINCT FROM (NEW.building_id,NEW.room_type_id)
   AND (EXISTS(SELECT FROM equipment WHERE room_id=OLD.room_id) OR EXISTS(SELECT FROM movement WHERE room_id=OLD.room_id)
   OR EXISTS(SELECT FROM operation WHERE room_id=OLD.room_id) OR EXISTS(SELECT FROM employee WHERE room_id=OLD.room_id))
   THEN RAISE EXCEPTION 'Нельзя менять здание или тип занятого помещения.'; END IF;
 ELSE
  IF NEW.date_of_birth>=current_date THEN RAISE EXCEPTION 'Проверьте дату рождения.'; END IF;
  IF NEW.employee_role IS DISTINCT FROM OLD.employee_role
   AND 'Специалист по учету' IN (NEW.employee_role,OLD.employee_role)
   AND NOT pg_has_role(session_user,'vt_admin','USAGE')
   THEN RAISE EXCEPTION 'Назначать и снимать роль «Специалист по учету» может только администратор.'; END IF;
  IF NEW.employee_role<>'Специалист по учету' AND EXISTS(SELECT FROM user_account WHERE employee_id=NEW.employee_id AND role_id=2)
   THEN RAISE EXCEPTION 'Сначала удалите учётную запись специалиста.'; END IF;
  IF (NEW.employee_role,NEW.room_id) IS DISTINCT FROM (OLD.employee_role,OLD.room_id)
   AND EXISTS(SELECT FROM equipment WHERE status='В ремонте' AND employee_id=NEW.employee_id)
   THEN RAISE EXCEPTION 'Сначала завершите ремонт у мастера.'; END IF;
 END IF;
 RETURN NEW;
END $$;
COMMIT;
