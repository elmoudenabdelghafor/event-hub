ALTER TABLE seat_holds ADD COLUMN event_info jsonb;
GRANT UPDATE(event_info) ON seat_holds TO booking_app;
CREATE INDEX buyer_orders ON booking_events ((payload->>'attendee_id'), occurred_at)
    WHERE kind='OrderCreated';

CREATE FUNCTION buyer_orders(buyer uuid) RETURNS TABLE (
    order_id uuid, event_id uuid, event_info jsonb, quantity integer, total_minor bigint,
    expires_at timestamptz, placed_at timestamptz, status text
) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT h.order_id, i.event_id, h.event_info, h.quantity,
        h.quantity::bigint * CASE WHEN e.schema_version=1
            THEN (e.payload->>'unit_price_mad')::bigint * 100
            ELSE (e.payload->>'unit_price_minor')::bigint END,
        h.expires_at, e.occurred_at,
        CASE last.kind WHEN 'HoldExpired' THEN 'Expired'
            WHEN 'PaymentSucceeded' THEN 'Paid'
            WHEN 'CompensationRequested' THEN 'Compensating'
            WHEN 'SeatsReleased' THEN CASE WHEN last.payload->>'refunded'='true'
                THEN 'Refunded' ELSE 'Failed' END ELSE last.kind END
    FROM public.booking_events e
    JOIN public.seat_holds h ON (h.tenant_id,h.order_id)=(e.tenant_id,e.stream_id)
    JOIN public.inventory i ON (i.tenant_id,i.ticket_type_id)=(h.tenant_id,h.ticket_type_id)
    JOIN LATERAL (SELECT kind,payload FROM public.booking_events b
        WHERE b.tenant_id=e.tenant_id AND b.stream_id=e.stream_id
        ORDER BY position DESC LIMIT 1) last ON true
    WHERE e.kind='OrderCreated' AND e.payload->>'attendee_id'=buyer::text
    ORDER BY e.occurred_at DESC
$$;
REVOKE ALL ON FUNCTION buyer_orders(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION buyer_orders(uuid) TO booking_app;
