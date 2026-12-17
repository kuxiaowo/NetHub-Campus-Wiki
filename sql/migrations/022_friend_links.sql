BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS friend_link_visibility (
  link_key TEXT PRIMARY KEY NOT NULL,
  enabled INTEGER NOT NULL CHECK (enabled IN (0, 1))
);
PRAGMA user_version = 22;
COMMIT;
