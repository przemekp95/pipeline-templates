CREATE TABLE backup_probe (
    id integer PRIMARY KEY,
    value text NOT NULL
);
INSERT INTO backup_probe VALUES (1, 'synthetic data'), (2, 'second row');
