CREATE TABLE user (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT NOT NULL UNIQUE,
  car TEXT NOT NULL UNIQUE CHECK (car IN ('petrol','electric')),   -- one car each
  password_hash TEXT NOT NULL, failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT);
CREATE TABLE rate (
  key TEXT NOT NULL CHECK (key IN ('shared_km','wear','petrol_use','petrol_price',
                                   'electric_use','electric_price')),
  from_month TEXT NOT NULL, value TEXT NOT NULL,                    -- Decimal as text
  set_by INTEGER NOT NULL REFERENCES user(id), set_at TEXT NOT NULL,
  PRIMARY KEY (key, from_month));
CREATE TABLE day (
  date TEXT PRIMARY KEY,
  car TEXT NOT NULL CHECK (car IN ('petrol','electric','none')),    -- none = separately
  updated_by INTEGER NOT NULL REFERENCES user(id), updated_at TEXT NOT NULL);
CREATE TABLE extra (
  id INTEGER PRIMARY KEY, form_id TEXT NOT NULL UNIQUE, date TEXT NOT NULL,
  amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
  owed_by INTEGER NOT NULL REFERENCES user(id), note TEXT NOT NULL,
  created_by INTEGER NOT NULL REFERENCES user(id), created_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE refuel (
  id INTEGER PRIMARY KEY, form_id TEXT NOT NULL UNIQUE, date TEXT NOT NULL,
  odometer INTEGER NOT NULL, millilitres INTEGER NOT NULL CHECK (millilitres > 0),
  total_minor INTEGER NOT NULL CHECK (total_minor > 0),
  is_full INTEGER NOT NULL DEFAULT 1, skip INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE settlement (
  month TEXT PRIMARY KEY,
  balance_minor INTEGER NOT NULL,     -- positive: the electric user owed the petrol user
  petrol_days INTEGER NOT NULL, petrol_day_minor INTEGER NOT NULL,
  electric_days INTEGER NOT NULL, electric_day_minor INTEGER NOT NULL,
  extras_minor INTEGER NOT NULL,
  prices_json TEXT NOT NULL,          -- everything the breakdown page shows, as of paying
  paid_by INTEGER NOT NULL REFERENCES user(id), paid_at TEXT NOT NULL);
