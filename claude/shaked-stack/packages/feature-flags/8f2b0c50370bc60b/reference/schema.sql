-- Reference schema and resolver, plain SQL.
CREATE TABLE account (id TEXT PRIMARY KEY, is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE flag (
  name TEXT PRIMARY KEY, meaning TEXT NOT NULL,
  audience TEXT NOT NULL CHECK (audience IN ('none','admin','all')),
  value TEXT NOT NULL, chooser TEXT NOT NULL CHECK (chooser IN ('admin','user')));
-- pos 0 is the default.
CREATE TABLE flag_value (
  flag TEXT NOT NULL REFERENCES flag(name), pos INTEGER NOT NULL, value TEXT NOT NULL,
  choosable INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (flag, pos), UNIQUE (flag, value));
CREATE TABLE flag_override (flag TEXT NOT NULL, account TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (flag, account),
  FOREIGN KEY (flag, value) REFERENCES flag_value(flag, value));
CREATE TABLE flag_choice (flag TEXT NOT NULL, account TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (flag, account));
CREATE TABLE flag_log (at TEXT NOT NULL, actor TEXT NOT NULL, flag TEXT NOT NULL, account TEXT, field TEXT NOT NULL, old TEXT, new TEXT);

-- resolve(:flag, :account); :name parameters are SQLite style (Postgres uses $1, $2).
SELECT CASE
  WHEN f.audience = 'none' THEN d.value
  ELSE COALESCE(
    o.value,
    CASE WHEN f.chooser = 'user' AND covered THEN cv.value END,
    CASE WHEN covered THEN f.value END,
    d.value) END AS value
FROM (SELECT f.*, f.audience = 'all' OR (f.audience = 'admin' AND a.is_admin = 1) AS covered
      FROM flag f, account a WHERE f.name = :flag AND a.id = :account) f
JOIN flag_value d ON d.flag = f.name AND d.pos = 0
LEFT JOIN flag_override o ON o.flag = f.name AND o.account = :account
LEFT JOIN flag_choice c ON c.flag = f.name AND c.account = :account
LEFT JOIN flag_value cv ON cv.flag = f.name AND cv.value = c.value AND cv.choosable = 1;

