CREATE FUNCTION organizer_directory() RETURNS TABLE (tenant_id uuid, name text)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT id, name FROM public.tenants t
    WHERE EXISTS (SELECT 1 FROM public.memberships m WHERE m.tenant_id=t.id)
    ORDER BY name
$$;
REVOKE ALL ON FUNCTION organizer_directory() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION organizer_directory() TO eventhub_registry;
