

query = """
CREATE TABLE t (id INTEGER, val VARCHAR);

CREATE TABLE log (
    log_time TIMESTAMP DEFAULT current_timestamp,
    op VARCHAR,
    record_id INTEGER,
    changes JSON
);

-- 1. INSERT: old is null, new has the row
CREATE TRIGGER trg_insert
AFTER INSERT ON t
REFERENCING NEW TABLE AS n
FOR EACH STATEMENT
INSERT INTO log (op, record_id, changes)
SELECT
    'INSERT',
    n.id,
    json_object('old', NULL, 'new', to_json(n))
FROM n;

-- 2. UPDATE: both old and new are packed into the single JSON column
CREATE TRIGGER trg_update
AFTER UPDATE ON t
REFERENCING OLD TABLE AS o NEW TABLE AS n
FOR EACH STATEMENT
INSERT INTO log (op, record_id, changes)
SELECT
    'UPDATE',
    n.id,
    json_object('old', to_json(o), 'new', to_json(n))
FROM o JOIN n ON o.id = n.id;

-- 3. DELETE: old has the row, new is null
CREATE TRIGGER trg_delete
AFTER DELETE ON t
REFERENCING OLD TABLE AS o
FOR EACH STATEMENT
INSERT INTO log (op, record_id, changes)
SELECT
    'DELETE',
    o.id,
    json_object('old', to_json(o), 'new', NULL)
FROM o;


"""
