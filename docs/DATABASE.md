# Wiki 数据库

DATABASE_PATH 指向独立的 SQLite 文件。首次运行从 [sql/schema.sql](../sql/schema.sql) 创建版本 22。版本 21 在首次连接时自动添加友链开关表，保留原有内容。更早的版本仍需另存并使用空路径启动。

users.sub 为中央账号标识。登录与后续账号状态检查刷新 username、nickname。role 与 is_active 由 Wiki 管理。people 和 project_members 为管理员维护的项目成员及绑定关系，公开详情不返回绑定账号。项目动态、公告和媒体由管理员发布。访问审计统一在 Accounts。

## 当前表

- friend_link_visibility 保存友链页和各站的显示开关。没有记录时默认开启。

- users
- projects
- project_categories
- resources
- photo_activities
- photo_items
- project_members
- auth_sessions
- oidc_login_attempts
- backchannel_logout_events
- project_updates
