CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sub TEXT NOT NULL UNIQUE,
  username TEXT NOT NULL,
  nickname TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('admin','user')),
  is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  campus_verified INTEGER NOT NULL DEFAULT 0,
  last_seen_at TEXT, deleted_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  leader TEXT NOT NULL,
  members TEXT NOT NULL,
  category TEXT NOT NULL,
  year INTEGER NOT NULL,
  icon TEXT,
  description TEXT NOT NULL,
  media TEXT,
  cas_creativity INTEGER NOT NULL DEFAULT 0 CHECK (cas_creativity IN (0, 1)),
  cas_activity INTEGER NOT NULL DEFAULT 0 CHECK (cas_activity IN (0, 1)),
  cas_service INTEGER NOT NULL DEFAULT 0 CHECK (cas_service IN (0, 1)),
  popularity INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
, asset_dir TEXT);

CREATE TABLE project_categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  sort_order INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE resources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT,
  year INTEGER NOT NULL,
  category TEXT NOT NULL,
  label TEXT NOT NULL,
  hot INTEGER NOT NULL DEFAULT 0,
  downloads INTEGER NOT NULL DEFAULT 0,
  image TEXT NOT NULL,
  resource_url TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE photo_activities (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  activity TEXT NOT NULL,
  description TEXT NOT NULL,
  year INTEGER NOT NULL,
  hot INTEGER NOT NULL DEFAULT 0,
  downloads INTEGER NOT NULL DEFAULT 0,
  sort_order INTEGER NOT NULL DEFAULT 0,
  photo_dir TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
, cover_image TEXT);

CREATE TABLE photo_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  activity_id INTEGER NOT NULL,
  title TEXT NOT NULL,
  image_url TEXT NOT NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (activity_id) REFERENCES photo_activities(id) ON DELETE CASCADE
);

CREATE TABLE project_members (
  project_id INTEGER NOT NULL,
  person_id INTEGER NOT NULL,
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('leader', 'member')),
  display_name_snapshot TEXT NOT NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, contact_type TEXT
  CHECK (contact_type IS NULL OR contact_type IN ('wechat', 'phone', 'email', 'other')), contact_value TEXT,
  PRIMARY KEY (project_id, person_id),
  FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
  FOREIGN KEY (person_id) REFERENCES people(id) ON DELETE RESTRICT
);

CREATE TABLE "announcements" (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'published'
    CHECK (status IN ('published', 'archived')),
  is_pinned INTEGER NOT NULL DEFAULT 0 CHECK (is_pinned IN (0, 1)),
  view_count INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER,
  published_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE auth_sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token_hash TEXT NOT NULL UNIQUE,
  user_id INTEGER NOT NULL,
  sub TEXT,
  sid TEXT,
  created_at INTEGER NOT NULL,
  last_seen_at INTEGER NOT NULL,
  idle_expires_at INTEGER NOT NULL,
  absolute_expires_at INTEGER NOT NULL,
  revoked_at INTEGER,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE oidc_login_attempts (
  state_hash TEXT PRIMARY KEY,
  code_verifier TEXT NOT NULL,
  nonce TEXT NOT NULL,
  return_to TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);

CREATE TABLE backchannel_logout_events (
  jti TEXT PRIMARY KEY,
  received_at INTEGER NOT NULL
);

CREATE TABLE "people" (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  display_name TEXT NOT NULL,
  avatar_url TEXT,
  school_identifier_digest TEXT UNIQUE,
  user_id INTEGER,
  source_key TEXT UNIQUE,
  status TEXT NOT NULL DEFAULT 'provisional'
    CHECK (status IN ('provisional', 'claimed', 'archived')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE project_updates (
 id TEXT PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 content TEXT NOT NULL, images TEXT NOT NULL DEFAULT '[]', metadata TEXT NOT NULL DEFAULT '{}',
 sort_order INTEGER NOT NULL DEFAULT 0, created_at TEXT, operator_id INTEGER REFERENCES users(id)
);

CREATE INDEX idx_projects_category ON projects(category);

CREATE INDEX idx_projects_year ON projects(year);

CREATE INDEX idx_projects_popularity ON projects(popularity);

CREATE INDEX idx_project_categories_sort ON project_categories(is_active, sort_order, id);

CREATE INDEX idx_resources_category ON resources(category);

CREATE INDEX idx_resources_year ON resources(year);

CREATE INDEX idx_resources_hot ON resources(hot);

CREATE INDEX idx_resources_downloads ON resources(downloads);

CREATE INDEX idx_photo_activities_year ON photo_activities(year);

CREATE INDEX idx_photo_activities_hot ON photo_activities(hot);

CREATE INDEX idx_photo_activities_downloads ON photo_activities(downloads);

CREATE INDEX idx_photo_activities_sort ON photo_activities(sort_order, id);

CREATE INDEX idx_photo_items_activity ON photo_items(activity_id, sort_order);

CREATE TRIGGER project_categories_set_updated_at AFTER UPDATE ON project_categories
WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE project_categories SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER resources_set_updated_at AFTER UPDATE ON resources
WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE resources SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER photo_activities_set_updated_at AFTER UPDATE ON photo_activities
WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE photo_activities SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE INDEX idx_project_members_project ON project_members(project_id, sort_order, person_id);

CREATE INDEX idx_project_members_person ON project_members(person_id, project_id);

CREATE INDEX idx_announcements_public
  ON announcements(status, is_pinned DESC, published_at DESC, id DESC);

CREATE TRIGGER announcements_set_updated_at AFTER UPDATE ON announcements
WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE announcements SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE INDEX idx_auth_sessions_user ON auth_sessions(user_id);

CREATE INDEX idx_auth_sessions_sub ON auth_sessions(sub);

CREATE INDEX idx_auth_sessions_sid ON auth_sessions(sid);

CREATE INDEX idx_people_display_name ON people(display_name);

CREATE INDEX idx_people_status ON people(status);

CREATE INDEX idx_people_user ON people(user_id);

CREATE TRIGGER people_set_updated_at AFTER UPDATE ON people
WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE people SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE INDEX idx_project_updates_project ON project_updates(project_id,sort_order,id);

CREATE TRIGGER projects_set_updated_at AFTER UPDATE OF name,leader,members,category,year,icon,description,media,cas_creativity,cas_activity,cas_service,asset_dir ON projects
WHEN NEW.updated_at=OLD.updated_at AND (
 NEW.name IS NOT OLD.name OR NEW.leader IS NOT OLD.leader OR NEW.members IS NOT OLD.members OR
 NEW.category IS NOT OLD.category OR NEW.year IS NOT OLD.year OR NEW.icon IS NOT OLD.icon OR
 NEW.description IS NOT OLD.description OR NEW.media IS NOT OLD.media OR
 NEW.cas_creativity IS NOT OLD.cas_creativity OR NEW.cas_activity IS NOT OLD.cas_activity OR
 NEW.cas_service IS NOT OLD.cas_service OR NEW.asset_dir IS NOT OLD.asset_dir)
BEGIN UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=NEW.id; END;

CREATE TABLE friend_link_visibility (
  link_key TEXT PRIMARY KEY NOT NULL,
  enabled INTEGER NOT NULL CHECK (enabled IN (0, 1))
);

PRAGMA user_version = 22;
