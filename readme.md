# Template Janitor for Unraid

![Version](https://img.shields.io/badge/version-1.5.14-blue.svg)
![Unraid](https://img.shields.io/badge/Unraid-Compatible-orange.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

A small web UI for Unraid that finds **unused Docker templates** (`my-*.xml` files with no matching container), cleans them up safely, and lets you manage the rest. Maintained fork of [Qballjos/docker-template-manager](https://github.com/Qballjos/docker-template-manager).

> **Good to know:** this is essentially a friendly front end for removing unused templates. You can do the same from the **Previous Apps** tab in Unraid's Community Applications (it lists templates of containers you've removed, and you can delete them there). Template Janitor does it in one clean view, matches by the `<Name>` inside the XML too, backs up before deleting, and adds template editing, cloning and container controls.

## What it does

- **Finds unused templates** in `/boot/config/plugins/dockerMan/templates-user`. A template counts as used when a container matches its file name or the `<Name>` inside the XML.
- **Cleans up removed plugins** (optional, use with care): the Plugins tab lists old `.plg` files from `plugins-removed` and `plugins-error` and the folders those plugins left behind. Folders that a removed plugin's install file points at, or that nothing explains, are shown separately as "check before deleting" and need you to type DELETE. Installed plugins are never touched, and removed items can be restored. Map `/boot/config` to `/flash` to enable it.
- **Cleans up safely:** the cleanup is a dry run unless you confirm, every deleted template is backed up first, and it refuses to run if Docker can't be reached.
- **Edits templates:** form or raw XML (validated before saving), clone and rename.
- **Backs up and restores** templates. Backups are readable and writable by everyone by default, so you can browse them over SMB.
- **Starts, stops and restarts** containers.
- Dashboard, search, sortable tables, dark/light theme, works on mobile.

## Install

### Unraid (recommended)

1. **Docker** tab → **Add Container** → in the *Template* field paste
   `https://raw.githubusercontent.com/rcodehub/template-janitor/main/templates/template-janitor.xml`
   (or copy `templates/template-janitor.xml` to `/boot/config/plugins/dockerMan/templates-user/my-template-janitor.xml`).
2. Leave the default paths, leave **API Key** empty (or type a password) → **Apply**.
3. Click **WebUI** and log in. If you left the key empty, it's printed in the container log (Docker tab → container icon → **Logs**) and saved to `appdata/template-janitor/config/api_key`.

### Docker Compose

Use `docker-compose.ghcr.yml` from this repo, or:

```yaml
services:
  template-janitor:
    image: ghcr.io/rcodehub/template-janitor:latest
    container_name: template-janitor
    ports:
      - "8889:8889"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - /boot/config/plugins/dockerMan/templates-user:/templates
      - /mnt/user/appdata/template-janitor/backups:/backups
      - /mnt/user/appdata/template-janitor/config:/config
    environment:
      - TZ=America/New_York
      # - API_KEY=your-password   # leave unset to auto-generate (see container log)
    restart: unless-stopped
```

### Docker run

```bash
docker run -d --name template-janitor -p 8889:8889 \
  -v /var/run/docker.sock:/var/run/docker.sock:ro \
  -v /boot/config/plugins/dockerMan/templates-user:/templates \
  -v /mnt/user/appdata/template-janitor/backups:/backups \
  -v /mnt/user/appdata/template-janitor/config:/config \
  -e TZ=America/New_York --restart unless-stopped \
  ghcr.io/rcodehub/template-janitor:latest
```

Local development: see [DEVELOPMENT.md](DEVELOPMENT.md).

## Login

The API key is just a password. Leave it empty to have one generated (printed once in the log, saved in the config folder and reused on restart), or set `API_KEY` to any password you like. It does not need to be random or a hash. To change it: stop the container, delete `config/api_key` (and clear `API_KEY` if set), start again.

On a trusted home network you can skip the login with `DISABLE_AUTH=true`. See [SECURITY.md](SECURITY.md) for what that does and doesn't protect.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `API_KEY` | auto-generated | Login password |
| `DISABLE_AUTH` | false | `true` = no login (trusted LAN only) |
| `ALLOWED_HOSTS` | - | Extra hostnames allowed when `DISABLE_AUTH` is on |
| `ALLOWED_ORIGINS` | `http://localhost:8889` | CORS origins; the bundled UI is same-origin, so rarely needed |
| `BACKUP_WORLD_ACCESS` | true | Backups readable/writable by everyone; `false` keeps source permissions |
| `UMASK` | 000 | Permissions of files the app creates |
| `UPDATE_REPO` | rcodehub/template-janitor | GitHub repo the update check reads |
| `TZ` | America/New_York | Timezone |

Default paths: templates `/boot/config/plugins/dockerMan/templates-user`, backups and config under `/mnt/user/appdata/template-janitor/`. Only change them for a custom template location.

## Troubleshooting

- **401 Unauthorized / lost key:** read `config/api_key` or the first-start log. Reset by deleting that file (and clearing `API_KEY`) and restarting.
- **Containers list empty / "Docker disconnected":** open `http://<server>:8889/api/health` (it should say `"docker": "connected"`; add your key as an `X-API-Key` header to see the error text). Make sure `/var/run/docker.sock` is mapped; the container must run as root (the default).
- **Template directory not found:** check the templates path mapping and that `/boot/config/plugins/dockerMan/templates-user` exists.
- **Can't open the WebUI:** is the container running, is port 8889 free, did you hard-refresh the browser (Ctrl+F5)?
- **`DISABLE_AUTH` returns 403:** you're opening it through a hostname that isn't a LAN address; add it to `ALLOWED_HOSTS`.

## Security

The Docker socket gives this app full control of Docker (`:ro` doesn't restrict it), so anyone who can log in can start/stop containers and edit templates. Keep port 8889 off the internet and use a VPN for remote access. Details, and what is hardened, are in [SECURITY.md](SECURITY.md).

## More

- [CHANGELOG.md](CHANGELOG.md) · [docs/api.md](docs/api.md) · [DEVELOPMENT.md](DEVELOPMENT.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
- Bugs and requests: [GitHub Issues](https://github.com/rcodehub/template-janitor/issues)
- MIT License. Originally created by Jos Visser; fork maintained by rcodehub.
