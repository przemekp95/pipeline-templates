DO $$
BEGIN
    IF (SELECT array_agg(value ORDER BY id) FROM backup_probe)
        IS DISTINCT FROM ARRAY['synthetic data', 'second row'] THEN
        RAISE EXCEPTION 'Restored fixture data did not match';
    END IF;
END
$$;
