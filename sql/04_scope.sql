ALTER TABLE public.building ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS active ON public.building;
CREATE POLICY active ON public.building FOR ALL TO vt_admin,vt_staff
    USING (vt.scope() IN (0,building_id))
    WITH CHECK (vt.scope() IN (0,building_id));

ALTER TABLE public.room ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS active ON public.room;
CREATE POLICY active ON public.room FOR ALL TO vt_admin,vt_staff
    USING (vt.scope() IN (0,building_id))
    WITH CHECK (vt.scope() IN (0,building_id));

ALTER TABLE public.employee ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS active ON public.employee;
CREATE POLICY active ON public.employee FOR ALL TO vt_admin,vt_staff
    USING (vt.scope()=0 OR vt.allowed(room_id))
    WITH CHECK (vt.scope()=0 OR vt.allowed(room_id));

CREATE OR REPLACE FUNCTION vt.transfer_warehouses()
RETURNS TABLE(room_id integer,address text,room_number text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT r.room_id,b.address,r.room_number
    FROM public.room r JOIN public.building b ON b.building_id=r.building_id
    WHERE r.room_type_id=2 AND vt.scope()<>0 AND r.building_id<>vt.scope()
    ORDER BY b.address,r.room_number,r.room_id
$$;

REVOKE ALL ON FUNCTION vt.transfer_warehouses() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION vt.transfer_warehouses() TO vt_admin,vt_staff;
