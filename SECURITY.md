# Security Guide

## What's protected

- API key authentication on every endpoint except `/api/health` and `/api/version` (header `X-API-Key` only - keys in URLs are not accepted)
- Constant-time key comparison and throttling of repeated failed attempts (10 per 5 minutes per IP)
- Path traversal protection and input validation on all file and container names
- Edited templates must be valid XML; every delete, edit, cleanup and restore keeps a backup first
- Container environment variables (often secrets) are masked in API responses
- Backups are readable/writable by everyone by default (`BACKUP_WORLD_ACCESS=true`). Backup files include each container's full settings (including environment variables), so keep the backups share off the internet, or set `BACKUP_WORLD_ACCESS=false`
- Strict Content-Security-Policy: scripts, styles and fonts are served by the app itself (no third-party CDNs)
- CORS restricted to `ALLOWED_ORIGINS`
- Dependencies pinned and audited (`pip-audit`), weekly Trivy scan and Dependabot updates

## The API key

**Your API key is a password - and with the Docker socket mounted, it effectively grants control of Docker on your server.**

- Leave `API_KEY` empty to auto-generate: a key is created on first start, printed in the container log, and saved to `<config dir>/api_key` (`appdata/docker-template-manager/config/api_key` on Unraid). It is reused on every restart.
- Or set your own: `openssl rand -base64 32`
- Lost it? Read the file above, or delete it (and clear `API_KEY`) and restart to generate a new one.

## Running without a login (opt-out)

If you'd rather not type a key on a trusted home network, set `DISABLE_AUTH=true` (Unraid template → *Disable login*). The app then asks for nothing, but still:
- rejects requests whose `Host` is not a LAN address (private IP, `localhost`, single-word names like `tower`, `*.local`/`*.lan`) unless listed in `ALLOWED_HOSTS` - this blocks DNS-rebinding attacks;
- rejects state-changing requests that come from another website (`Origin` / `Sec-Fetch-Site` checks), so a page you visit cannot stop containers or delete templates through your browser.

What it does **not** do: stop other devices on your network. Everyone who can reach port 8889 gets full control of Docker and your templates. Don't use it on shared or untrusted networks, and never expose the port to the internet.

## Best practices

1. Never share your API key
2. Do **not** expose port 8889 to the internet - local network only, or reach it through a VPN
3. Keep the container updated
4. Be aware the Docker socket mount (`:ro` or not) gives the app full Docker API access

## Troubleshooting

- **401 Unauthorized** - key missing or wrong; see "The API key" above
- **429 Too many failed attempts** - wait 5 minutes (or restart the container)
- **Docker disconnected** - check `/api/health`; the socket must be mapped and the container must run as root

## Reporting a vulnerability

Please do **not** open a public issue. Use GitHub's private vulnerability reporting:
<https://github.com/rcodehub/docker-template-manager/security/advisories/new>

For history of security-related changes see [CHANGELOG.md](CHANGELOG.md).
