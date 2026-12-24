BEGIN;
SET LOCAL search_path = pg_catalog, public, pg_temp;
SET LOCAL lock_timeout = '5s';

LOCK TABLE equipment, operation, movement, repair, write_off, maintenance, employee, room
    IN SHARE ROW EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM equipment e
        JOIN operation o USING (equipment_id)
        JOIN movement m USING (equipment_id)
        JOIN room cabinet ON cabinet.room_id = e.room_id
        JOIN employee old_person ON old_person.employee_id = e.employee_id
        JOIN room old_room ON old_room.room_id = old_person.room_id
        JOIN employee new_person ON new_person.employee_id = 3
        JOIN room new_room ON new_room.room_id = new_person.room_id
        WHERE e.equipment_id = 1 AND e.inventory_num = 'ИНВ-001' AND e.serial_num = 'SN-001'
          AND e.revision = 1 AND e.model_id = 1 AND e.status = 'В эксплуатации'
          AND e.arrival_date = DATE '2026-10-31' AND e.note = 'забыл'
          AND e.room_id = 3 AND cabinet.building_id = 2 AND cabinet.room_number = '201'
          AND e.employee_id = 2 AND old_person.surname = 'Петров' AND old_room.building_id = 1
          AND new_person.surname = 'Смирнов' AND new_person.name = 'Алексей'
          AND new_room.building_id = cabinet.building_id
          AND o.operation_id = 5 AND o.room_id = e.room_id AND o.employee_id = e.employee_id
          AND o.start_date = e.arrival_date AND o.end_date IS NULL
          AND m.movement_id = 9 AND m.room_id = e.room_id AND m.employee_id = e.employee_id
          AND m.movement_date = e.arrival_date AND m.new_status IS NULL
          AND (SELECT count(*) FROM operation WHERE equipment_id = 1) = 1
          AND (SELECT count(*) FROM movement WHERE equipment_id = 1) = 1
          AND NOT EXISTS (SELECT FROM repair WHERE equipment_id = 1)
          AND NOT EXISTS (SELECT FROM write_off WHERE equipment_id = 1)
    ) THEN
        UPDATE equipment SET employee_id = 3, revision = revision + 1 WHERE equipment_id = 1;
        UPDATE operation SET employee_id = 3 WHERE operation_id = 5 AND equipment_id = 1;
        UPDATE movement SET employee_id = 3, new_status = 'В эксплуатации'
        WHERE movement_id = 9 AND equipment_id = 1;
        RAISE NOTICE 'ИНВ-001 — исправлены карточка, выдача и перемещение.';
    ELSE
        RAISE NOTICE 'ИНВ-001 — пропущено. Данные уже исправлены или отличаются от исходных.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM equipment e
        JOIN operation o USING (equipment_id)
        JOIN movement m USING (equipment_id)
        JOIN repair r USING (equipment_id)
        JOIN write_off w USING (equipment_id)
        JOIN room storage ON storage.room_id = e.room_id
        JOIN employee recipient ON recipient.employee_id = o.employee_id
        JOIN room workplace ON workplace.room_id = recipient.room_id
        JOIN employee master ON master.employee_id = 4
        JOIN room workshop ON workshop.room_id = master.room_id
        WHERE e.equipment_id = 4 AND e.inventory_num = 'ИНВ-004' AND e.serial_num = 'SN-004'
          AND e.revision = 1 AND e.model_id = 1 AND e.status = 'Списано'
          AND e.arrival_date = DATE '2026-10-31' AND e.employee_id IS NULL AND e.note IS NULL
          AND e.room_id = 2 AND storage.building_id = 1 AND storage.room_type_id = 2
          AND o.operation_id = 3 AND o.room_id = 3 AND o.employee_id = 2
          AND o.start_date = e.arrival_date AND o.end_date = DATE '2026-11-02'
          AND recipient.surname = 'Петров' AND workplace.building_id = storage.building_id
          AND master.surname = 'Волков' AND master.name = 'Антон' AND master.employee_role = 'Мастер'
          AND workshop.room_id = 1 AND workshop.building_id = storage.building_id
          AND workshop.room_number = '101'
          AND m.movement_id = 11 AND m.room_id = e.room_id AND m.employee_id IS NULL
          AND m.movement_date = e.arrival_date AND m.new_status IS NULL
          AND r.repair_id = 2 AND r.master_id = 1 AND r.repair_start_date = e.arrival_date
          AND r.repair_status = 'В работе' AND r.repair_end_date = DATE '2026-11-07'
          AND r.failure_reason = 'Не отвечает на действия пользователя. Включается'
          AND w.writeoff_id = 1 AND w.writeoff_date = e.arrival_date
          AND w.writeoff_reason = 'Восстановление оборудования'
          AND (SELECT count(*) FROM operation WHERE equipment_id = 4) = 1
          AND (SELECT count(*) FROM movement WHERE equipment_id = 4) = 1
          AND (SELECT count(*) FROM repair WHERE equipment_id = 4) = 1
          AND NOT EXISTS (SELECT FROM maintenance WHERE equipment_id = 4)
    ) THEN
        UPDATE equipment SET revision = revision + 1 WHERE equipment_id = 4;
        UPDATE operation SET room_id = 1 WHERE operation_id = 3 AND equipment_id = 4;
        UPDATE repair
        SET master_id = 4, repair_start_date = DATE '2026-11-02', repair_status = 'Не подлежит ремонту'
        WHERE repair_id = 2 AND equipment_id = 4;
        UPDATE write_off
        SET writeoff_date = DATE '2026-11-07', writeoff_reason = 'Оборудование не подлежит ремонту'
        WHERE writeoff_id = 1 AND equipment_id = 4;
        UPDATE movement SET movement_date = DATE '2026-11-07', new_status = 'Списано'
        WHERE movement_id = 11 AND equipment_id = 4;
        RAISE NOTICE 'ИНВ-004 — согласованы выдача, ремонт, перемещение и списание.';
    ELSE
        RAISE NOTICE 'ИНВ-004 — пропущено. Данные уже исправлены или отличаются от исходных.';
    END IF;
END $$;
COMMIT;

SELECT n.num AS "Номер", e.status AS "Состояние", p.surname AS "Ответственный",
       master.surname AS "Мастер", r.repair_status AS "Результат ремонта",
       to_char(r.repair_start_date, 'DD.MM.YYYY') AS "Начало ремонта",
       to_char(r.repair_end_date, 'DD.MM.YYYY') AS "Конец ремонта",
       to_char(w.writeoff_date, 'DD.MM.YYYY') AS "Списание"
FROM (VALUES ('ИНВ-001'), ('ИНВ-004')) n(num)
LEFT JOIN public.equipment e ON e.inventory_num = n.num
LEFT JOIN public.employee p ON p.employee_id = e.employee_id
LEFT JOIN public.repair r ON r.equipment_id = e.equipment_id
LEFT JOIN public.employee master ON master.employee_id = r.master_id
LEFT JOIN public.write_off w ON w.equipment_id = e.equipment_id
ORDER BY n.num, r.repair_start_date;
