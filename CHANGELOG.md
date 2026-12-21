# Changelog

> **Status: actively maintained.** TemplateJanitor (formerly Docker Template Manager) is the maintained, working continuation of the project. The last upstream release (v1.4.3) could no longer reach Docker on current Unraid and generated no usable API key; 1.5.5 fixes both and adds safety, security and UI work. Releases and fixes continue here.

## [1.5.19] - 2026-12-21

### Fixed
- Fewer image vulnerabilities: Debian 13 (trixie) Python 3.13 base, pip upgraded then removed from the image, base always re-pulled on publish

## [1.5.18] - 2026-12-21

### Changed
- Trivy scan job for the published image, trivy-action pinned to a full commit SHA (with a test)

## [1.5.17] - 2026-12-21

- Maintenance release.

## [1.5.16] - 2026-12-21

### Added
- App name is TemplateJanitor everywhere (template Name, UI, docs, release title)

## [1.5.15] - 2026-12-21

### Fixed
- Readable dark-mode theming for empty states and the Plugins warning; template notes explain the new Flash Config path can be added by hand

## [1.5.14] - 2026-12-21

### Added
- Plugins tab also covers plugins-error, folders a removed plugin points at (e.g. borg-backup) and unexplained folders, with clear warnings and typed confirmation for anything unconfirmed

## [1.5.13] - 2026-12-21

### Added
- Plugins tab to clean up removed plugin files and leftover plugin folders (restorable), with an optional /flash mapping

## [1.5.12] - 2026-12-21

### Added
- Delete Selected button on the Containers tab (removes only the container, never its image, appdata or template)

## [1.5.11] - 2026-12-19

### Fixed
- Running/Stopped filter, search and select-all now apply to the Containers tab

### Changed
- Do not depend on the oldest changelog entry still being in the template

## [1.5.10] - 2026-12-15

### Added
- Optionally also push the image to Docker Hub when DOCKERHUB_USERNAME and DOCKERHUB_TOKEN secrets exist

## [1.5.9] - 2026-12-10

### Changed
- Community Applications pulls the template from releases; remove the token-based sync

## [1.5.8] - 2026-12-02

### Added
- Review duplicate templates with a diff and choose which to remove
- Remove duplicates button deletes extra copies of a template (keeps my-&lt;Name&gt;.xml, backs up the rest)

### Fixed
- Browsers no longer keep an old UI after an update (version in asset URLs, no-cache)

## [1.5.7] - 2026-12-02

### Fixed
- Escape angle brackets in release notes so the Unraid template stays valid XML

## [1.5.6] - 2026-12-02

### Added
- Fix names button renames templates to my-`<Name>`.xml (e.g. restored copies with a date in the name)
- Deleted tab and API to restore deleted templates under their original names

### Fixed
- Template Name is template-janitor so Unraid creates appdata/template-janitor, not TemplateJanitor
- Select-all only selects visible rows; refuse deleting in-use templates without confirmation

### Changed
- Every publish bumps the version and writes the changelog automatically
- Sync the Unraid template to rcodehub/Unraid-CA-Apps after each publish
- Set MinVer 6.5.0 in the Unraid template
- CA template fields (License, ReadMe, search terms, profile), maintained-status changelog
- Move Unraid template to templates/template-janitor.xml and add Description
- Rename repository, image and paths to template-janitor
- Rename display name to Template Janitor; note relation to Previous Apps
- Condense readme to what the app actually does

## [1.5.5] - 2026-12-01

First release of the maintained project ([rcodehub/template-janitor](https://github.com/rcodehub/template-janitor)), based on upstream v1.4.3 by Qballjos.

### ✨ UI and features
- **Renamed to Template Janitor** (display name, UI, docs, repository, image and appdata folder).
- **Modern UI:** new colour palette with WCAG-AA contrast in both dark and light themes. Fixed unreadable elements: the nearly invisible sidebar logo, the "Unused" badges (grey on pink at 50% opacity), orange-on-orange buttons with white text, and native checkboxes. Cleaner cards, tables, inputs, modals and focus rings.
- **New logo:** larger, original "forked + updated" icon (a fork with an update arrow), shipped as SVG for the UI and PNG for the Unraid template, favicon and home-screen icon.
- **Update check:** reads this fork's GitHub releases (falls back to `v*` tags; override with `UPDATE_REPO`) and now says "up to date", "no releases yet" or "could not reach GitHub" instead of staying silent.
- **Optional login opt-out:** `DISABLE_AUTH=true` removes the API-key login for trusted networks (the UI detects it via `/api/auth-status` and goes straight to the dashboard). Host and Origin checks block DNS-rebinding and cross-site requests; `ALLOWED_HOSTS` adds extra hostnames. Authentication stays **on** by default.
- **Backups open to everyone by default:** the backups folder and every backup, deleted-template copy and pre-restore snapshot are readable and writable by all users. Disable with `BACKUP_WORLD_ACCESS=false`; `UMASK` (default `000`) controls files created by the app.

### 🐛 Fixes
- **Docker connection:** the container ran as a non-root user and got `PermissionError(13)` on the Docker socket, leaving the UI empty. It now runs as root (required for the socket and Unraid folders) and reconnects automatically if Docker is temporarily unavailable.
- **API key auto-generation:** Unraid passes `API_KEY=` as an empty string, which was treated as a real (blank) key, so nothing could log in and no key was ever shown. Blank now means "generate": the key is created on first start, logged, saved to `config/api_key` and reused on restart.
- **Backup mapping:** the container-to-template mapping saved in backups never matched `my-*.xml` templates.
- **Update check:** `requests` was never imported, so `/api/check-updates` always failed; it now points at this fork and is cached for an hour.
- Container names containing dots are accepted; housekeeping folders (`deleted-templates`, `auto-cleanup`, `edited-templates`) no longer appear as backups; creating a backup with an existing name returns 409 instead of silently merging.
- Compose/CI health checks now fail when the app is unhealthy; `docker-compose.local.yml` had a wrong health URL, hard-coded IP and paths that did not match the app.

### ↩️ Undelete
- New **Deleted** tab lists every template you deleted (single deletes and bulk cleanups) and restores them under their **original file name** (the timestamp is removed). "Restore all missing" brings back the newest copy of each. A template with the same name is never overwritten without asking, and a replaced file is saved first. API: `GET /api/deleted-templates`, `POST /api/deleted-templates/restore`.

### 🛡️ Safety
- **Select-all fix:** the header checkbox selected every template in the folder even when the list was filtered (e.g. "Unused only"), so deleting the "selected" templates could remove templates that are in use. It now selects only the rows shown. Bulk delete lists the files, warns separately about templates in use and skips them unless you confirm, and reports the real count.
- **In-use guard:** deleting a template that belongs to a container is refused (409) unless explicitly forced; deleting also refuses when Docker can't be checked.
- **Cleanup guard:** unused-template detection and cleanup refuse to run (503) when Docker is unreachable, so an unreachable Docker can no longer make every template look unused. Cleanup is a dry run unless `dry_run` is explicitly `false`.
- Templates are matched to containers by file name **and** by the `<Name>` inside the XML.
- Restoring a backup first snapshots the current templates to `pre-restore/`; edited templates must be valid XML and are written atomically.

### 🔒 Security
- API key: constant-time comparison, header only (query-string keys removed), failed-attempt throttling (429), generated key persisted with `0600` permissions.
- Container environment variables are masked in `/api/containers/<name>`. (Backup inspect files contain the full container settings and follow the open backup permissions above.)
- `/api/health` returns only basic status publicly (503 when degraded); error details and paths need the API key.
- React 19.3.1 and the Lineicons 4.0 font are bundled locally; no third-party CDN scripts remain and the Content-Security-Policy is `'self'` only.
- Runs under gunicorn instead of the Flask development server; `FLASK_DEBUG` can no longer expose the debugger on all interfaces.
- Dependencies updated to patched versions (Flask 3.1.3, flask-cors 6.0.5, docker 7.2.0, requests 2.34.2, gunicorn 27.0.1, Werkzeug 3.1.9) - `pip-audit` reports no known vulnerabilities.

### 🧹 Repository
- Removed: duplicate `env.example` (weak example key), broken `.versionrc`, unneeded `.hadolint.yaml`, duplicate `.github/SECURITY_POLICY.md`, the `branch-protection` workflow (shell-injection risk), the unused Vite/React `package.json` dependencies and the GitHub Pages project site (`pages.yml`, `docs/index.html`).
- The Unraid template and icon reach `rcodehub/Unraid-CA-Apps` for Community Applications by that repository pulling them from each GitHub release (no tokens or secrets in this repository).
- Workflows reduced to two (plus the template sync): `ci.yml` (tests, Dockerfile lint, image build with a real-socket smoke test, Trivy scan, plus a weekly image scan) and `publish.yml` (pushes `:latest` on every push to `main`; a `v*` tag also publishes the version tag and a GitHub release). Nothing commits back to the repository, and `requirements.txt` is no longer rewritten automatically.
- Added `tests/` (pytest), a real `.dockerignore`, pinned the Trivy action.
- `templates/template-janitor.xml`, compose files, docs and workflows now point at the fork; removed the unimplemented `BACKUP_RETENTION_DAYS` and the ineffective `FLASK_DEBUG` option from the template.

## [1.4.0] - 2025-10-23

### 🎉 Major Features

**Professional UI Redesign:**
- *arr-style sidebar navigation (240px)
- Fixed left sidebar with logo
- Top bar with page title and actions
- Professional appearance matching Sonarr/Radarr
- More content space and better layout

**Theme Toggle:**
- Dark mode (default) and Light mode
- Toggle in sidebar footer
- Persists in localStorage
- Smooth transitions between themes

**Container Management:**
- Start/Stop/Restart containers from UI
- Color-coded buttons (green/red/orange)
- Loading states and success/error messages
- Bulk container operations

**Mobile Responsive:**
- Hamburger menu button
- Slide-out sidebar
- Overlay backdrop
- Touch-friendly buttons
- Full responsive layout

**Template Editor:**
- Hybrid form-based and raw XML editor
- Form fields for basic info, ports, volumes, environment
- Toggle between form editor and raw XML
- Better user experience for template editing

**Enhanced Sections:**
- Templates: Individual actions underneath clicked rows
- Containers: Individual actions underneath clicked rows  
- Backups: Individual actions underneath clicked rows
- Bulk operations for all sections
- Sortable tables for all data

**Migration Guides:**
- vDisk → Folder migration guide
- Folder → vDisk migration guide
- Step-by-step instructions with DTM integration
- Professional documentation

## [1.2.0] - 2025-10-21

### 🎉 New Features

**Search & Filter:**
- Real-time template search by name or container
- Filter by status: All/Matched/Unused
- Sort by: Name, Size, or Date Modified
- Shows filtered count (e.g., "5/20 templates")
- Clear search button

**Dashboard Enhancements:**
- Pie chart visualization for template status
- Visual breakdown of matched vs unused templates
- Color-coded legend with percentages
- Responsive chart design

**UI Improvements:**
- Logo and favicon added
- Version number updated to v1.2.0
- Better mobile responsiveness
- Improved filter bar design

### Added
- Search functionality in templates tab
- Filter dropdown for template status
- Sort dropdown for template ordering
- SVG pie chart component
- Logo (png/logo.png)
- Favicon (png/favicon.png)

### Changed
- Footer version: 1.0 → 1.2.0
- Updated README with v1.2.0 features
- Improved templates page layout
- Enhanced dashboard visual appeal

---

## [1.1.0] - 2025-10-19

### 🔒 Security Update - All 11 Vulnerabilities Fixed

- ✅ API key authentication required
- ✅ Path traversal protection
- ✅ Input validation
- ✅ Security headers
- ✅ CORS restrictions
- ✅ Updated all dependencies
- ✅ Error sanitization

### 📦 Dependencies Updated

- Flask: 3.0.0 → 3.1.0
- flask-cors: 4.0.0 → 5.0.0
- docker: 7.0.0 → 7.1.0
- requests: 2.31.0 → 2.32.3
- gunicorn: 21.2.0 → 23.0.0
- vite: 4.4.0 → 5.4.11
- React: 18.2.0 → 18.3.1

### ⬆️ Upgrading from 1.0.0

1. Update container
2. Check logs for API key
3. Save your key
4. Access WebUI with key

**No data loss - templates and backups preserved!**

---

## [1.0.0] - Initial Release

- Dashboard with stats
- Template management
- Smart container matching
- Template cleanup
- One-click backups
- Backup restore
- Container monitoring
- Modern web UI
