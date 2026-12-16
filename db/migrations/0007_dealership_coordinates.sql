-- Existing rows must be populated with verified coordinates before applying this migration.
ALTER TABLE dealerships
    ALTER COLUMN latitude SET NOT NULL,
    ALTER COLUMN longitude SET NOT NULL,
    ADD CONSTRAINT dealerships_latitude_range CHECK (latitude BETWEEN -90 AND 90),
    ADD CONSTRAINT dealerships_longitude_range CHECK (longitude BETWEEN -180 AND 180);
