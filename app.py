#!/usr/bin/env python3
"""
Template Janitor - Backend API
Flask application for managing Unraid Docker templates
"""

# Version information
__version__ = "1.5.15"
__version_info__ = (1, 5, 15)

from flask import send_from_directory
from flask import Flask, jsonify, request
from flask_cors import CORS
import docker
import requests
import os
import json
import difflib
import filecmp
import shutil
from datetime import datetime
from pathlib import Path
import re
import mimetypes
from functools import wraps
from urllib.parse import urlsplit
from werkzeug.security import safe_join
import ipaddress
import secrets
import time
import threading
import xml.etree.ElementTree as ET

# Configure MIME types for .jsx files
mimetypes.add_type('application/javascript', '.jsx')
mimetypes.add_type('application/javascript', '.js')

app = Flask(__name__)

# Security: Configure CORS properly - restrict to specific origins
ALLOWED_ORIGINS = [o.strip() for o in os.getenv('ALLOWED_ORIGINS', 'http://localhost:8889,http://localhost:5173').split(',') if o.strip()]
CORS(app, origins=ALLOWED_ORIGINS, supports_credentials=True)

# Security: API Key authentication
# If API_KEY isn't provided, a key is generated once and persisted in CONFIG_DIR so it
# survives container restarts (it was previously regenerated on every start).
def _load_or_create_api_key():
    env_key = os.getenv('API_KEY', '').strip()
    if env_key:
        return env_key
    config_dir = os.getenv('CONFIG_DIR', '/config')
    key_file = os.path.join(config_dir, 'api_key')
    try:
        with open(key_file, 'r', encoding='utf-8') as f:
            saved = f.read().strip()
            if saved:
                print(f"No API_KEY set. Using the saved key from {key_file}")
                return saved
    except OSError:
        pass
    key = secrets.token_urlsafe(32)
    try:
        os.makedirs(config_dir, exist_ok=True)
        fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(key)
        print(f"No API_KEY set. Generated a key and saved it to {key_file}")
    except OSError as e:
        print(f"WARNING: Could not persist generated API key ({e}); it will change on restart")
    print(f"API key: {key}")
    return key

# Optional opt-out of the login: DISABLE_AUTH=true. Only for a trusted LAN. Instead of the API key,
# requests are protected by Host and Origin checks (see _trusted_browser_request) so a website you
# visit cannot drive the app through your browser.
AUTH_DISABLED = os.getenv('DISABLE_AUTH', '').strip().lower() in ('1', 'true', 'yes', 'on')

if AUTH_DISABLED:
    API_KEY = ''
    print("WARNING: DISABLE_AUTH is on - no login is required. Anyone who can reach this port can "
          "manage your Docker containers and templates. Use only on a trusted network.")
else:
    API_KEY = _load_or_create_api_key()

# Security: throttle repeated failed authentication attempts (per client IP)
_FAILED_AUTH = {}
_FAILED_AUTH_LOCK = threading.Lock()
MAX_FAILED_AUTH = 10
FAILED_AUTH_WINDOW = 300  # seconds

def _client_ip():
    return request.remote_addr or 'unknown'

def _auth_blocked(ip):
    now = time.time()
    with _FAILED_AUTH_LOCK:
        attempts = [t for t in _FAILED_AUTH.get(ip, []) if now - t < FAILED_AUTH_WINDOW]
        _FAILED_AUTH[ip] = attempts
        return len(attempts) >= MAX_FAILED_AUTH

def _record_failed_auth(ip):
    with _FAILED_AUTH_LOCK:
        _FAILED_AUTH.setdefault(ip, []).append(time.time())

def _key_is_valid():
    key = request.headers.get('X-API-Key', '')
    return bool(API_KEY) and bool(key) and secrets.compare_digest(key.encode('utf-8'), API_KEY.encode('utf-8'))


# ---- Browser-request protection used when DISABLE_AUTH is on --------------------------------
# Hostnames that are only reachable on a LAN. Anything else (public DNS names) must be listed in
# ALLOWED_HOSTS or ALLOWED_ORIGINS, which blocks DNS-rebinding attacks from attacker-owned domains.
_LAN_SUFFIXES = ('.local', '.lan', '.home', '.home.arpa', '.internal', '.localdomain', '.localhost')
_EXTRA_HOSTS = {h.strip().lower() for h in os.getenv('ALLOWED_HOSTS', '').split(',') if h.strip()}
for _origin in ALLOWED_ORIGINS:
    try:
        _h = urlsplit(_origin).hostname
    except ValueError:  # malformed value such as an unreplaced "[IP]" placeholder: ignore it
        print(f"Warning: ignoring invalid ALLOWED_ORIGINS entry: {_origin!r}")
        continue
    if _h:
        _EXTRA_HOSTS.add(_h.lower())


def _host_is_allowed():
    host = urlsplit('//' + (request.host or '')).hostname
    if not host:
        return False
    host = host.lower()
    if host in _EXTRA_HOSTS or host == 'localhost':
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        pass
    return '.' not in host or host.endswith(_LAN_SUFFIXES)


def _trusted_browser_request():
    """(ok, reason). Rejects foreign Host headers and cross-site state-changing requests."""
    if not _host_is_allowed():
        return False, 'Host not allowed. Add it to ALLOWED_HOSTS to use this address.'
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        origin = request.headers.get('Origin')
        if origin:
            same_origin = urlsplit(origin).netloc.lower() == (request.host or '').lower()
            if not same_origin and origin not in ALLOWED_ORIGINS:
                return False, 'Cross-site request blocked'
        elif request.headers.get('Sec-Fetch-Site', 'same-origin') not in ('same-origin', 'none'):
            return False, 'Cross-site request blocked'
    return True, ''


def _request_authorized():
    """True if the caller may see privileged details / use protected endpoints."""
    if AUTH_DISABLED:
        return _trusted_browser_request()[0]
    return _key_is_valid()

# Security: Configure security headers
@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    # Everything (React, icons, fonts) is served locally, so no third-party origins are needed
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response

# Security: Authentication decorator
def require_api_key(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if AUTH_DISABLED:
            ok, reason = _trusted_browser_request()
            if not ok:
                return jsonify({'error': reason}), 403
            return f(*args, **kwargs)
        ip = _client_ip()
        if _auth_blocked(ip):
            return jsonify({'error': 'Too many failed attempts. Try again later.'}), 429
        # Header only: keys in query strings end up in logs and browser history
        if not _key_is_valid():
            _record_failed_auth(ip)
            return jsonify({'error': 'Unauthorized - Invalid or missing API key'}), 401
        return f(*args, **kwargs)
    return decorated_function

# Security: Input validation helpers
def validate_filename(filename):
    """Validate filename to prevent path traversal"""
    if not filename:
        return False
    # Allow only alphanumeric, dots, hyphens, underscores
    if not re.match(r'^[a-zA-Z0-9._-]+$', filename):
        return False
    # Prevent directory traversal
    if '..' in filename or filename.startswith('/') or filename.startswith('\\'):
        return False
    # Must end with .xml for templates
    if not filename.endswith('.xml'):
        return False
    return True

def validate_container_name(name):
    """Docker container names: [a-zA-Z0-9][a-zA-Z0-9_.-]*"""
    return bool(name) and bool(re.match(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]*$', name)) and len(name) <= 128

def validate_backup_name(backup_name):
    """Validate backup name to prevent path traversal"""
    if not backup_name:
        return False
    # Allow only alphanumeric, hyphens
    if not re.match(r'^[a-zA-Z0-9-]+$', backup_name):
        return False
    if '..' in backup_name or '/' in backup_name or '\\' in backup_name:
        return False
    return True

def safe_path_join(base_dir, filename):
    """Safely join paths to prevent directory traversal"""
    try:
        # Use werkzeug's safe_join which prevents path traversal
        safe_path = safe_join(base_dir, filename)
        if safe_path is None or not safe_path.startswith(os.path.abspath(base_dir)):
            return None
        return safe_path
    except Exception:
        return None

# Configuration
TEMPLATE_DIR = os.getenv('TEMPLATE_DIR', '/templates')
BACKUP_DIR = os.getenv('BACKUP_DIR', '/backups')
CONFIG_DIR = os.getenv('CONFIG_DIR', '/config')

def ensure_directories():
    """Ensure required directories exist with proper error handling."""
    global BACKUP_DIR, CONFIG_DIR
    
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        os.makedirs(CONFIG_DIR, exist_ok=True)
    except PermissionError:
        # In CI/testing environments, use local directories
        if os.getenv('CI') or os.getenv('GITHUB_ACTIONS'):
            BACKUP_DIR = os.path.join(os.getcwd(), 'test_backups')
            CONFIG_DIR = os.path.join(os.getcwd(), 'test_config')
            os.makedirs(BACKUP_DIR, exist_ok=True)
            os.makedirs(CONFIG_DIR, exist_ok=True)
        else:
            print(f"Warning: Could not create directories {BACKUP_DIR}, {CONFIG_DIR}")
            print("Using current directory for backups and config")
            BACKUP_DIR = os.getcwd()
            CONFIG_DIR = os.getcwd()

# Initialize directories
ensure_directories()

# Backups are readable/writable by everyone by default (so any user on the Unraid box, SMB shares,
# or other containers can read, move or delete them). Set BACKUP_WORLD_ACCESS=false to disable.
BACKUP_WORLD_ACCESS = os.getenv('BACKUP_WORLD_ACCESS', 'true').strip().lower() not in ('0', 'false', 'no', 'off')

def relax_permissions(path):
    """chmod a path (and everything under it) to read/write for everyone. Best effort."""
    if not BACKUP_WORLD_ACCESS or not path or not os.path.exists(path):
        return
    try:
        if os.path.isdir(path):
            os.chmod(path, 0o777)
            for dirpath, dirnames, filenames in os.walk(path):
                for name in dirnames:
                    os.chmod(os.path.join(dirpath, name), 0o777)
                for name in filenames:
                    os.chmod(os.path.join(dirpath, name), 0o666)
        else:
            os.chmod(path, 0o666)
    except OSError as e:
        print(f"Warning: could not relax permissions on {path}: {e}")

relax_permissions(BACKUP_DIR)

# Initialize Docker client (lazy + retried, so a temporary failure isn't permanent)
docker_client = None
docker_error = None

def get_docker_client():
    """Return a working Docker client, (re)connecting if needed."""
    global docker_client, docker_error
    if docker_client is not None:
        return docker_client
    try:
        client = docker.from_env()
        client.ping()
        docker_client = client
        docker_error = None
    except Exception as e:
        docker_error = str(e)
        print(f"Warning: Could not connect to Docker: {e}")
    return docker_client

get_docker_client()


class DockerUnavailable(Exception):
    """Docker could not be reached"""


class TemplateManager:
    """Manages Docker template operations"""
    
    @staticmethod
    def get_all_templates():
        """Get all template files"""
        templates = []
        if not os.path.exists(TEMPLATE_DIR):
            return templates
            
        for filename in os.listdir(TEMPLATE_DIR):
            if filename.endswith('.xml'):
                filepath = os.path.join(TEMPLATE_DIR, filename)
                template_name = filename[:-4]  # Remove .xml
                
                templates.append({
                    'filename': filename,
                    'name': template_name,
                    'xml_name': TemplateManager.read_xml_name(filepath),
                    'path': filepath,
                    'size': os.path.getsize(filepath),
                    'modified': datetime.fromtimestamp(os.path.getmtime(filepath)).isoformat(),
                })
        
        return sorted(templates, key=lambda x: x['name'].lower())
    
    @staticmethod
    def read_xml_name(filepath):
        """Read the <Name> tag from a template (Unraid links templates to containers by it)"""
        try:
            if os.path.getsize(filepath) > 1024 * 1024:
                return None
            root = ET.parse(filepath).getroot()
            name_el = root.find('Name')
            if name_el is not None and name_el.text and name_el.text.strip():
                return name_el.text.strip()
        except Exception:
            pass
        return None

    @staticmethod
    def template_matches(template, container):
        """True if the container belongs to the template.

        Matching is additive (any strategy matches): the filename, the filename without
        Unraid's my-/wp- prefix, or the <Name> tag inside the XML, all case-insensitive.
        """
        name = template['name'].lower()
        candidates = {name, re.sub(r'^(my-|wp-)', '', name)}
        if template.get('xml_name'):
            candidates.add(template['xml_name'].lower())
        return container['name'].lower() in candidates

    @staticmethod
    def find_matching_container(template, containers):
        """Find the container that uses this template (template is a template dict)"""
        for container in containers:
            if TemplateManager.template_matches(template, container):
                return container
        return None

    @staticmethod
    def get_template_content(filename):
        """Read template XML content with security validation"""
        # Security: Validate filename
        if not validate_filename(filename):
            return None
        
        filepath = safe_path_join(TEMPLATE_DIR, filename)
        if filepath is None:
            return None
            
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            # Security: Don't expose detailed error messages
            print(f"Error reading template {filename}: {e}")
            return None


class ContainerManager:
    """Manages Docker container operations"""
    
    @staticmethod
    def get_all_containers(strict=False):
        """Get all containers (running and stopped).

        strict=True raises DockerUnavailable instead of returning an empty list when Docker
        can't be reached, so destructive features never mistake "no Docker" for "no containers".
        """
        if not get_docker_client():
            if strict:
                raise DockerUnavailable(docker_error or 'Docker not available')
            return []

        containers = []
        try:
            for container in get_docker_client().containers.list(all=True):
                try:
                    image = container.image.tags[0] if container.image.tags else container.image.id[:12]
                except Exception:
                    image = container.attrs.get('Config', {}).get('Image', 'unknown')
                containers.append({
                    'id': container.id[:12],
                    'name': container.name,
                    'image': image,
                    'status': container.status,
                    'state': container.attrs['State']['Status'],
                    'created': container.attrs['Created'],
                })
        except Exception as e:
            print(f"Error getting containers: {e}")
            if strict:
                raise DockerUnavailable(str(e))

        return sorted(containers, key=lambda x: x['name'].lower())

    @staticmethod
    def get_container_inspect(container_name):
        """Get detailed container information"""
        if not get_docker_client():
            return None
        
        try:
            container = get_docker_client().containers.get(container_name)
            return container.attrs
        except Exception as e:
            print(f"Error inspecting container {container_name}: {e}")
            return None


def redact_inspect(data):
    """Hide environment variable values (often passwords/API keys) in API responses"""
    try:
        data = json.loads(json.dumps(data))
        env = data.get('Config', {}).get('Env')
        if isinstance(env, list):
            data['Config']['Env'] = [e.split('=', 1)[0] + '=***' for e in env]
    except Exception:
        pass
    return data


class BackupManager:
    """Manages backup operations"""
    
    @staticmethod
    def create_backup(backup_name=None):
        """Create backup of all containers and templates"""
        if backup_name is None:
            backup_name = f"backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        
        backup_path = os.path.join(BACKUP_DIR, backup_name)
        if os.path.exists(backup_path):
            raise FileExistsError(f'Backup {backup_name} already exists')
        os.makedirs(backup_path)
        
        # Backup templates
        templates_backup = os.path.join(backup_path, 'templates')
        if os.path.exists(TEMPLATE_DIR):
            shutil.copytree(TEMPLATE_DIR, templates_backup, dirs_exist_ok=True)
        
        # Backup container configurations
        containers_backup = os.path.join(backup_path, 'containers')
        os.makedirs(containers_backup, exist_ok=True)
        
        containers = ContainerManager.get_all_containers()
        for container in containers:
            inspect_data = ContainerManager.get_container_inspect(container['name'])
            if inspect_data:
                inspect_file = os.path.join(containers_backup, f"{container['name']}.json")
                with open(inspect_file, 'w') as f:
                    json.dump(inspect_data, f, indent=2)
        
        # Create mapping file
        mapping_file = os.path.join(backup_path, 'container-template-mapping.json')
        mapping = BackupManager._create_mapping(containers)
        with open(mapping_file, 'w') as f:
            json.dump(mapping, f, indent=2)
        
        # Create metadata
        metadata = {
            'created': datetime.now().isoformat(),
            'container_count': len(containers),
            'template_count': len(TemplateManager.get_all_templates()),
            'name': backup_name
        }
        metadata_file = os.path.join(backup_path, 'metadata.json')
        with open(metadata_file, 'w') as f:
            json.dump(metadata, f, indent=2)

        relax_permissions(backup_path)
        return backup_name
    
    @staticmethod
    def _create_mapping(containers):
        """Create container to template mapping"""
        templates = TemplateManager.get_all_templates()
        mapping = []

        for container in containers:
            matched_template = None
            for template in templates:
                if TemplateManager.template_matches(template, container):
                    matched_template = template
                    break

            mapping.append({
                'container': container['name'],
                'template': matched_template['name'] if matched_template else None,
                'has_template': matched_template is not None
            })

        return mapping
    
    @staticmethod
    def list_backups():
        """List all available backups"""
        backups = []
        
        if not os.path.exists(BACKUP_DIR):
            return backups
        
        for backup_name in os.listdir(BACKUP_DIR):
            backup_path = os.path.join(BACKUP_DIR, backup_name)
            if os.path.isdir(backup_path):
                metadata_file = os.path.join(backup_path, 'metadata.json')
                
                # Skip housekeeping folders (deleted-templates, auto-cleanup, edited-templates)
                if not os.path.exists(metadata_file):
                    continue
                try:
                    with open(metadata_file, 'r') as f:
                        metadata = json.load(f)
                except (OSError, ValueError):
                    continue

                # Calculate size
                total_size = sum(
                    os.path.getsize(os.path.join(dirpath, filename))
                    for dirpath, _, filenames in os.walk(backup_path)
                    for filename in filenames
                )
                
                metadata['size'] = total_size
                metadata['path'] = backup_path
                backups.append(metadata)
        
        return sorted(backups, key=lambda x: x['created'], reverse=True)


# API Routes

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint - no authentication required"""
    connected = get_docker_client() is not None
    template_dir_exists = os.path.exists(TEMPLATE_DIR)
    healthy = connected and template_dir_exists

    body = {
        'status': 'healthy' if healthy else 'degraded',
        'docker': 'connected' if connected else 'disconnected',
        'template_dir': template_dir_exists,
        'timestamp': datetime.now().isoformat()
    }
    # Details (error text, paths) only for authenticated callers
    if _request_authorized():
        body['docker_error'] = None if connected else docker_error
        body['template_dir_writable'] = os.access(TEMPLATE_DIR, os.W_OK)
        body['backup_dir'] = BACKUP_DIR
    return jsonify(body), (200 if healthy else 503)

@app.route('/api/auth-status', methods=['GET'])
def auth_status():
    """Tells the UI whether it has to ask for the API key (public)"""
    return jsonify({'auth_required': not AUTH_DISABLED})


@app.route('/api/version', methods=['GET'])
def get_version():
    """Get current version information"""
    return jsonify({
        'version': __version__,
        'version_info': __version_info__,
        'build_date': datetime.now().isoformat()
    })

_UPDATE_CACHE = {}
UPDATE_REPO = os.getenv('UPDATE_REPO', 'rcodehub/template-janitor').strip()


def _parse_version(text):
    """'v1.5.0' -> (1, 5, 0); returns None if it isn't a plain numeric version."""
    try:
        return tuple(int(x) for x in text.strip().lstrip('vV').split('.'))
    except (ValueError, AttributeError):
        return None


def _latest_release():
    """Latest published release of UPDATE_REPO, falling back to the newest v* tag.

    Returns (tag, url, notes, published_at) or None when the repo has neither."""
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'template-janitor'}
    base = f'https://api.github.com/repos/{UPDATE_REPO}'
    r = requests.get(f'{base}/releases/latest', headers=headers, timeout=10)
    if r.status_code == 200:
        rel = r.json()
        return rel['tag_name'], rel['html_url'], rel.get('body', ''), rel.get('published_at')
    if r.status_code != 404:
        r.raise_for_status()
    r = requests.get(f'{base}/tags?per_page=30', headers=headers, timeout=10)
    r.raise_for_status()
    tags = [t['name'] for t in r.json() if _parse_version(t['name'])]
    if not tags:
        return None
    tag = max(tags, key=_parse_version)
    return tag, f'https://github.com/{UPDATE_REPO}/releases/tag/{tag}', '', None


@app.route('/api/check-updates', methods=['GET'])
def check_updates():
    """Check GitHub (UPDATE_REPO, this fork by default) for a newer release (cached for an hour)"""
    cached = _UPDATE_CACHE.get('value')
    if cached and time.time() - _UPDATE_CACHE['time'] < 3600:
        return jsonify(cached)

    base = {'current_version': __version__, 'repository': UPDATE_REPO}
    try:
        latest = _latest_release()
        if latest is None:
            result = dict(base, latest_version=__version__, update_available=False,
                          message='No releases published yet - you are on the latest code')
        else:
            tag, url, notes, published = latest
            latest_parts, current_parts = _parse_version(tag), _parse_version(__version__)
            available = bool(latest_parts and current_parts and latest_parts > current_parts)
            result = dict(base, latest_version=tag.lstrip('vV'), update_available=available,
                          release_url=url, release_notes=notes, published_at=published)
        _UPDATE_CACHE.update(value=result, time=time.time())
        return jsonify(result)
    except Exception as e:
        print(f"Error checking for updates: {e}")
        return jsonify(dict(base, error='Could not reach GitHub to check for updates')), 502


@app.route('/api/stats', methods=['GET'])
@require_api_key
def get_stats():
    """Get dashboard statistics"""
    templates = TemplateManager.get_all_templates()
    try:
        containers = ContainerManager.get_all_containers(strict=True)
    except DockerUnavailable:
        return jsonify({'error': 'Docker is not reachable'}), 503
    backups = BackupManager.list_backups()
    
    # Count matched and unmatched templates
    matched = 0
    unmatched = 0
    
    for template in templates:
        if TemplateManager.find_matching_container(template, containers):
            matched += 1
        else:
            unmatched += 1
    
    return jsonify({
        'total_templates': len(templates),
        'total_containers': len(containers),
        'matched_templates': matched,
        'unmatched_templates': unmatched,
        'total_backups': len(backups),
        'running_containers': len([c for c in containers if c['status'] == 'running']),
    })


@app.route('/api/templates', methods=['GET'])
@require_api_key
def list_templates():
    """List all templates with matching status"""
    templates = TemplateManager.get_all_templates()
    containers = ContainerManager.get_all_containers()
    duplicates = find_duplicates(templates)

    # Add matching information
    for template in templates:
        matched_container = TemplateManager.find_matching_container(
            template,
            containers
        )
        template['matched'] = matched_container is not None
        template['container'] = matched_container
        proper = proper_filename(template['filename'])
        template['proper_filename'] = proper
        template['needs_rename'] = bool(proper) and proper != template['filename']
        template['duplicate_of'] = duplicates.get(template['filename'])

    return jsonify(templates)


def proper_filename(filename):
    """The file name Unraid uses for a template: my-<Name from the XML>.xml (None if unknown/invalid)."""
    path = safe_path_join(TEMPLATE_DIR, filename)
    name = TemplateManager.read_xml_name(path) if path else None
    candidate = f'my-{name}.xml' if name else None
    return candidate if candidate and validate_filename(candidate) else None


def find_duplicates(templates):
    """{duplicate filename: filename to keep} for templates that describe the same app.

    Templates are grouped by the my-<Name>.xml name their XML <Name> gives them. In a group the
    file already called my-<Name>.xml is kept (it's the one Unraid uses); if none has that
    name, the newest is kept. Everything else in the group is a duplicate."""
    groups = {}
    for t in templates:
        key = proper_filename(t['filename'])
        if key:
            groups.setdefault(key, []).append(t)
    result = {}
    for key, members in groups.items():
        if len(members) < 2:
            continue
        keeper = next((m for m in members if m['filename'] == key), None) or \
            max(members, key=lambda m: m['modified'])
        for m in members:
            if m is not keeper:
                result[m['filename']] = keeper['filename']
    return result


@app.route('/api/templates/duplicates', methods=['POST'])
@require_api_key
def remove_duplicate_templates():
    """Remove duplicate templates (same <Name>, e.g. a restored copy next to the real one).
    Body: {"dry_run": true (default), "filenames": [optional subset to remove]}. The preview
    includes a unified diff (kept file -> duplicate) for duplicates whose content differs.
    The file to keep is chosen by find_duplicates(); every
    removed file is copied to deleted-templates/ first, so it can be restored from the Deleted tab."""
    data = request.get_json(silent=True) or {}
    dry_run = data.get('dry_run') is not False
    only = data.get('filenames')
    if only is not None and not (isinstance(only, list) and all(isinstance(f, str) for f in only)):
        return jsonify({'error': 'filenames must be a list'}), 400
    templates = {t['filename']: t for t in TemplateManager.get_all_templates()}
    dups = find_duplicates(list(templates.values()))
    if only is not None:
        dups = {d: k for d, k in dups.items() if d in only}

    items = []
    for dup, keep in sorted(dups.items()):
        dp, kp = safe_path_join(TEMPLATE_DIR, dup), safe_path_join(TEMPLATE_DIR, keep)
        if dp is None or kp is None:
            continue
        identical = filecmp.cmp(dp, kp, shallow=False)
        diff = []
        if not identical:
            try:
                with open(kp, encoding='utf-8', errors='replace') as fk, open(dp, encoding='utf-8', errors='replace') as fd:
                    diff = list(difflib.unified_diff(fk.read().splitlines(), fd.read().splitlines(),
                                                     fromfile=keep, tofile=dup, lineterm='', n=2))
            except OSError:
                diff = []
            if len(diff) > 300:
                diff = diff[:300] + [f'... diff shortened ({len(diff) - 300} more lines)']
        items.append({'filename': dup, 'keep': keep, 'identical': identical, 'diff': diff,
                      'duplicate_is_newer': templates[dup]['modified'] > templates[keep]['modified']})

    removed = []
    if not dry_run:
        backup_path = os.path.join(BACKUP_DIR, 'deleted-templates')
        os.makedirs(backup_path, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        for item in items:
            try:
                src = safe_path_join(TEMPLATE_DIR, item['filename'])
                dest = safe_path_join(backup_path, f"{stamp}-{item['filename']}")
                if src is None or dest is None:
                    continue
                shutil.copy2(src, dest)
                os.remove(src)
                removed.append(item['filename'])
            except Exception as e:
                print(f"Error removing duplicate {item['filename']}: {e}")
        relax_permissions(backup_path)
    return jsonify({'dry_run': dry_run, 'duplicates': items,
                    'removed': removed, 'count': len(removed) if not dry_run else len(items)})


@app.route('/api/templates/fix-names', methods=['POST'])
@require_api_key
def fix_template_names():
    """Rename templates whose file name is not my-<Name>.xml (for example copies restored with a
    timestamp in front). Body: {"dry_run": true (default), "filenames": [optional subset]}.
    Never overwrites: if the proper name is taken the template is skipped."""
    data = request.get_json(silent=True) or {}
    dry_run = data.get('dry_run') is not False
    only = data.get('filenames')
    if only is not None and not (isinstance(only, list) and all(isinstance(f, str) for f in only)):
        return jsonify({'error': 'filenames must be a list'}), 400

    # Newest first, so if two copies of one app exist the newest gets the proper name
    candidates = sorted(TemplateManager.get_all_templates(), key=lambda t: t['modified'], reverse=True)
    taken = {t['filename'] for t in candidates}
    renames, skipped = [], []
    for t in candidates:
        if only is not None and t['filename'] not in only:
            continue
        proper = proper_filename(t['filename'])
        if not proper or proper == t['filename']:
            continue
        if proper in taken:
            skipped.append({'filename': t['filename'], 'proper_filename': proper, 'reason': 'exists'})
            continue
        renames.append({'from': t['filename'], 'to': proper})
        taken.add(proper)

    done = []
    if not dry_run:
        for r in renames:
            try:
                src = safe_path_join(TEMPLATE_DIR, r['from'])
                dst = safe_path_join(TEMPLATE_DIR, r['to'])
                if src is None or dst is None or os.path.exists(dst):
                    skipped.append({'filename': r['from'], 'proper_filename': r['to'], 'reason': 'exists'})
                    continue
                os.rename(src, dst)
                done.append(r)
            except Exception as e:
                print(f"Error renaming {r['from']}: {e}")
                skipped.append({'filename': r['from'], 'proper_filename': r['to'], 'reason': 'error'})
    return jsonify({'dry_run': dry_run, 'renames': done if not dry_run else renames,
                    'skipped': skipped, 'count': len(done) if not dry_run else len(renames)})


@app.route('/api/templates/<filename>', methods=['GET'])
@require_api_key
def get_template(filename):
    """Get specific template details"""
    # Security: Validate filename
    if not validate_filename(filename):
        return jsonify({'error': 'Invalid filename'}), 400
    
    content = TemplateManager.get_template_content(filename)
    if content is None:
        return jsonify({'error': 'Template not found'}), 404
    
    return jsonify({
        'filename': filename,
        'content': content
    })


@app.route('/api/templates/<filename>', methods=['DELETE'])
@require_api_key
def delete_template(filename):
    """Delete a template file"""
    # Security: Validate filename
    if not validate_filename(filename):
        return jsonify({'error': 'Invalid filename'}), 400
    
    filepath = safe_path_join(TEMPLATE_DIR, filename)
    if filepath is None or not os.path.exists(filepath):
        return jsonify({'error': 'Template not found'}), 404

    # Safety: a template that belongs to an existing container is only deleted when the caller
    # explicitly confirms with ?force=true. If Docker can't be checked, refuse.
    if request.args.get('force', '').lower() != 'true':
        try:
            containers = ContainerManager.get_all_containers(strict=True)
        except DockerUnavailable:
            return jsonify({'error': 'Docker is not reachable; cannot check whether this template is in use'}), 503
        tpl = next((t for t in TemplateManager.get_all_templates() if t['filename'] == filename), None)
        if tpl and TemplateManager.find_matching_container(tpl, containers):
            return jsonify({'error': 'Template is in use by a container', 'in_use': True}), 409

    try:
        # Backup before delete
        backup_path = os.path.join(BACKUP_DIR, 'deleted-templates')
        os.makedirs(backup_path, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        backup_filename = f"{timestamp}-{filename}"
        backup_file = safe_path_join(backup_path, backup_filename)
        
        if backup_file is None:
            return jsonify({'error': 'Invalid backup path'}), 500
        
        shutil.copy2(filepath, backup_file)
        relax_permissions(backup_path)

        # Delete original
        os.remove(filepath)
        
        return jsonify({
            'success': True,
            'message': f'Template {filename} deleted'
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error deleting template: {e}")
        return jsonify({'error': 'Failed to delete template'}), 500


@app.route('/api/templates/<filename>/clone', methods=['POST'])
@require_api_key
def clone_template(filename):
    """Clone a template with a new name"""
    data = request.get_json(silent=True) or {}
    new_name = data.get('new_name', '').strip()
    
    # Security: Validate source filename
    if not validate_filename(filename):
        return jsonify({'error': 'Invalid source filename'}), 400
    
    # Security: Validate new filename
    if not new_name:
        return jsonify({'error': 'New name is required'}), 400
    
    # Ensure .xml extension
    if not new_name.endswith('.xml'):
        new_name += '.xml'
    
    if not validate_filename(new_name):
        return jsonify({'error': 'Invalid new filename. Use only letters, numbers, hyphens, underscores, and dots'}), 400
    
    # Get paths
    source_path = safe_path_join(TEMPLATE_DIR, filename)
    dest_path = safe_path_join(TEMPLATE_DIR, new_name)
    
    if source_path is None or dest_path is None:
        return jsonify({'error': 'Invalid file path'}), 400
    
    # Check source exists
    if not os.path.exists(source_path):
        return jsonify({'error': 'Source template not found'}), 404
    
    # Check destination doesn't exist
    if os.path.exists(dest_path):
        return jsonify({'error': f'Template {new_name} already exists'}), 409
    
    try:
        # Clone the file
        shutil.copy2(source_path, dest_path)
        
        return jsonify({
            'success': True,
            'filename': new_name,
            'message': f'Template cloned as {new_name}'
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error cloning template: {e}")
        return jsonify({'error': 'Failed to clone template'}), 500


@app.route('/api/templates/<filename>/edit', methods=['PUT'])
@require_api_key
def edit_template(filename):
    """Edit template content"""
    data = request.get_json(silent=True) or {}
    new_content = data.get('content', '').strip()
    
    # Security: Validate filename
    if not validate_filename(filename):
        return jsonify({'error': 'Invalid filename'}), 400
    
    if not new_content:
        return jsonify({'error': 'Content is required'}), 400

    # Reject malformed XML (a broken template breaks Unraid's Docker tab) and entity tricks
    if len(new_content) > 1024 * 1024 or '<!DOCTYPE' in new_content or '<!ENTITY' in new_content:
        return jsonify({'error': 'Invalid template content'}), 400
    try:
        ET.fromstring(new_content)
    except ET.ParseError as e:
        return jsonify({'error': f'Template is not valid XML: {e}'}), 400
    
    # Get file path
    filepath = safe_path_join(TEMPLATE_DIR, filename)
    
    if filepath is None:
        return jsonify({'error': 'Invalid file path'}), 400
    
    if not os.path.exists(filepath):
        return jsonify({'error': 'Template not found'}), 404
    
    try:
        # Backup original before editing
        backup_path = os.path.join(BACKUP_DIR, 'edited-templates')
        os.makedirs(backup_path, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        backup_filename = f"{timestamp}-{filename}"
        backup_file = safe_path_join(backup_path, backup_filename)
        
        if backup_file:
            shutil.copy2(filepath, backup_file)
            relax_permissions(backup_path)
        
        # Write new content atomically (temp file, then replace)
        tmp_path = filepath + '.tmp'
        with open(tmp_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        os.replace(tmp_path, filepath)
        
        return jsonify({
            'success': True,
            'message': f'Template {filename} updated successfully'
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error editing template: {e}")
        return jsonify({'error': 'Failed to edit template'}), 500


@app.route('/api/templates/<filename>/rename', methods=['PATCH'])
@require_api_key
def rename_template(filename):
    """Rename a template"""
    data = request.get_json(silent=True) or {}
    new_name = data.get('new_name', '').strip()
    
    # Security: Validate source filename
    if not validate_filename(filename):
        return jsonify({'error': 'Invalid source filename'}), 400
    
    # Security: Validate new filename
    if not new_name:
        return jsonify({'error': 'New name is required'}), 400
    
    # Ensure .xml extension
    if not new_name.endswith('.xml'):
        new_name += '.xml'
    
    if not validate_filename(new_name):
        return jsonify({'error': 'Invalid new filename. Use only letters, numbers, hyphens, underscores, and dots'}), 400
    
    # Get paths
    source_path = safe_path_join(TEMPLATE_DIR, filename)
    dest_path = safe_path_join(TEMPLATE_DIR, new_name)
    
    if source_path is None or dest_path is None:
        return jsonify({'error': 'Invalid file path'}), 400
    
    # Check source exists
    if not os.path.exists(source_path):
        return jsonify({'error': 'Source template not found'}), 404
    
    # Check destination doesn't exist
    if os.path.exists(dest_path):
        return jsonify({'error': f'Template {new_name} already exists'}), 409
    
    try:
        # Rename the file
        os.rename(source_path, dest_path)
        
        return jsonify({
            'success': True,
            'filename': new_name,
            'message': f'Template renamed to {new_name}'
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error renaming template: {e}")
        return jsonify({'error': 'Failed to rename template'}), 500


@app.route('/api/containers/<container_name>/start', methods=['POST'])
@require_api_key
def start_container(container_name):
    """Start a container"""
    # Security: Validate container name
    if not validate_container_name(container_name):
        return jsonify({'error': 'Invalid container name'}), 400
    
    if not get_docker_client():
        return jsonify({'error': 'Docker not available'}), 503
    
    try:
        container = get_docker_client().containers.get(container_name)
        container.start()
        
        return jsonify({
            'success': True,
            'message': f'Container {container_name} started'
        })
    except docker.errors.NotFound:
        return jsonify({'error': 'Container not found'}), 404
    except Exception as e:
        print(f"Error starting container: {e}")
        return jsonify({'error': 'Failed to start container'}), 500


@app.route('/api/containers/<container_name>/stop', methods=['POST'])
@require_api_key
def stop_container(container_name):
    """Stop a container"""
    # Security: Validate container name
    if not validate_container_name(container_name):
        return jsonify({'error': 'Invalid container name'}), 400
    
    if not get_docker_client():
        return jsonify({'error': 'Docker not available'}), 503
    
    try:
        container = get_docker_client().containers.get(container_name)
        container.stop()
        
        return jsonify({
            'success': True,
            'message': f'Container {container_name} stopped'
        })
    except docker.errors.NotFound:
        return jsonify({'error': 'Container not found'}), 404
    except Exception as e:
        print(f"Error stopping container: {e}")
        return jsonify({'error': 'Failed to stop container'}), 500


@app.route('/api/containers/<container_name>/restart', methods=['POST'])
@require_api_key
def restart_container(container_name):
    """Restart a container"""
    # Security: Validate container name
    if not validate_container_name(container_name):
        return jsonify({'error': 'Invalid container name'}), 400
    
    if not get_docker_client():
        return jsonify({'error': 'Docker not available'}), 503
    
    try:
        container = get_docker_client().containers.get(container_name)
        container.restart()
        
        return jsonify({
            'success': True,
            'message': f'Container {container_name} restarted'
        })
    except docker.errors.NotFound:
        return jsonify({'error': 'Container not found'}), 404
    except Exception as e:
        print(f"Error restarting container: {e}")
        return jsonify({'error': 'Failed to restart container'}), 500


@app.route('/api/containers/<container_name>', methods=['DELETE'])
@require_api_key
def delete_container(container_name):
    """Remove a container (its image and volumes/appdata are left alone).

    A running container is only removed with ?force=true (it is stopped first)."""
    if not validate_container_name(container_name):
        return jsonify({'error': 'Invalid container name'}), 400

    if not get_docker_client():
        return jsonify({'error': 'Docker not available'}), 503

    force = request.args.get('force', '').lower() == 'true'
    try:
        container = get_docker_client().containers.get(container_name)
        # Never remove the container this app itself runs in
        own = os.environ.get('HOSTNAME', '')
        if own and (container.id.startswith(own) or own.startswith(container.id[:12])):
            return jsonify({'error': 'Template Janitor cannot remove its own container'}), 409
        state = container.attrs.get('State', {}).get('Status', container.status)
        if state == 'running' and not force:
            return jsonify({'error': 'Container is running; stop it first or confirm the forced removal'}), 409
        container.remove(force=force)
        return jsonify({
            'success': True,
            'message': f'Container {container_name} removed'
        })
    except docker.errors.NotFound:
        return jsonify({'error': 'Container not found'}), 404
    except Exception as e:
        print(f"Error removing container: {e}")
        return jsonify({'error': 'Failed to remove container'}), 500


@app.route('/api/templates/cleanup', methods=['POST'])
@require_api_key
def cleanup_templates():
    """Clean up unused templates"""
    data = request.get_json(silent=True) or {}
    # Only an explicit JSON false performs deletions; anything else is a dry run
    dry_run = data.get('dry_run') is not False

    templates = TemplateManager.get_all_templates()
    try:
        # strict: never treat "Docker unreachable" as "no containers" (everything would look unused)
        containers = ContainerManager.get_all_containers(strict=True)
    except DockerUnavailable:
        return jsonify({'error': 'Docker is not reachable; refusing to determine unused templates'}), 503

    unused = []
    for template in templates:
        if not TemplateManager.find_matching_container(template, containers):
            unused.append(template)

    if not dry_run:
        deleted = []
        backup_path = os.path.join(BACKUP_DIR, 'auto-cleanup',
                                   datetime.now().strftime('%Y%m%d-%H%M%S'))
        for template in unused:
            try:
                filepath = os.path.join(TEMPLATE_DIR, template['filename'])
                
                # Backup before delete
                os.makedirs(backup_path, exist_ok=True)
                shutil.copy2(filepath, os.path.join(backup_path, template['filename']))
                relax_permissions(backup_path)
                
                # Delete
                os.remove(filepath)
                deleted.append(template['filename'])
            except Exception as e:
                print(f"Error deleting {template['filename']}: {e}")
        
        return jsonify({
            'success': True,
            'deleted': deleted,
            'count': len(deleted)
        })
    else:
        return jsonify({
            'dry_run': True,
            'unused_templates': unused,
            'count': len(unused)
        })


@app.route('/api/containers', methods=['GET'])
@require_api_key
def list_containers():
    """List all containers"""
    containers = ContainerManager.get_all_containers()
    templates = TemplateManager.get_all_templates()
    
    # Add template matching info
    for container in containers:
        matched_template = None
        for template in templates:
            if TemplateManager.template_matches(template, container):
                matched_template = template
                break
        
        container['has_template'] = matched_template is not None
        container['template'] = matched_template
    
    return jsonify(containers)


@app.route('/api/containers/<container_name>', methods=['GET'])
@require_api_key
def get_container(container_name):
    """Get specific container details"""
    # Security: Validate container name
    if not validate_container_name(container_name):
        return jsonify({'error': 'Invalid container name'}), 400
    
    inspect_data = ContainerManager.get_container_inspect(container_name)
    if inspect_data is None:
        return jsonify({'error': 'Container not found'}), 404
    
    return jsonify(redact_inspect(inspect_data))


# ---- Deleted templates: list and restore ------------------------------------------------------
_DELETED_PREFIX = re.compile(r'^(\d{8})-(\d{6})-(.+)$')


def list_deleted_templates():
    """Every template copy kept when something was deleted: single deletes (deleted-templates/,
    file name is '<timestamp>-<original name>') and bulk cleanups (auto-cleanup/<timestamp>/)."""
    found = []

    def add(rel_id, folder_name, filename, path, stamp_source):
        m = _DELETED_PREFIX.match(filename) if stamp_source == 'name' else None
        original = m.group(3) if m else filename
        if not validate_filename(original):
            return
        try:
            when = datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S') if m else \
                datetime.strptime(folder_name, '%Y%m%d-%H%M%S')
        except ValueError:
            when = datetime.fromtimestamp(os.path.getmtime(path))
        found.append({
            'id': rel_id,
            'filename': original,
            'deleted_at': when.isoformat(),
            'size': os.path.getsize(path),
            'source': 'cleanup' if rel_id.startswith('auto-cleanup/') else 'delete',
            'exists': os.path.exists(os.path.join(TEMPLATE_DIR, original)),
        })

    single = os.path.join(BACKUP_DIR, 'deleted-templates')
    if os.path.isdir(single):
        for name in os.listdir(single):
            p = os.path.join(single, name)
            if os.path.isfile(p):
                add(f'deleted-templates/{name}', '', name, p, 'name')
    bulk = os.path.join(BACKUP_DIR, 'auto-cleanup')
    if os.path.isdir(bulk):
        for folder in os.listdir(bulk):
            fp = os.path.join(bulk, folder)
            if os.path.isdir(fp):
                for name in os.listdir(fp):
                    p = os.path.join(fp, name)
                    if os.path.isfile(p):
                        add(f'auto-cleanup/{folder}/{name}', folder, name, p, 'folder')
    return sorted(found, key=lambda x: x['deleted_at'], reverse=True)


@app.route('/api/deleted-templates', methods=['GET'])
@require_api_key
def get_deleted_templates():
    """Deleted templates that can be restored (newest first)"""
    return jsonify(list_deleted_templates())


@app.route('/api/deleted-templates/restore', methods=['POST'])
@require_api_key
def restore_deleted_templates():
    """Restore deleted templates under their original names (no timestamp).
    Body: {"ids": [...], "overwrite": false}. An existing template with the same name is kept
    (reported as 'exists') unless overwrite is true; overwritten files are saved first."""
    data = request.get_json(silent=True) or {}
    ids = data.get('ids')
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        return jsonify({'error': 'ids must be a non-empty list'}), 400
    overwrite = data.get('overwrite') is True
    known = {d['id']: d for d in list_deleted_templates()}

    restored, skipped = [], []
    for rid in ids:
        entry = known.get(rid)
        if not entry:
            skipped.append({'id': rid, 'reason': 'not found'})
            continue
        source = safe_path_join(BACKUP_DIR, rid)
        target = safe_path_join(TEMPLATE_DIR, entry['filename'])
        if source is None or target is None or not os.path.isfile(source):
            skipped.append({'id': rid, 'reason': 'not found'})
            continue
        try:
            if os.path.exists(target):
                if not overwrite:
                    skipped.append({'id': rid, 'filename': entry['filename'], 'reason': 'exists'})
                    continue
                keep = os.path.join(BACKUP_DIR, 'edited-templates')
                os.makedirs(keep, exist_ok=True)
                shutil.copy2(target, os.path.join(keep, f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{entry['filename']}"))
                relax_permissions(keep)
            shutil.copy2(source, target)
            os.chmod(target, 0o644)
            os.remove(source)  # it is a live template again; the list should not offer it twice
            restored.append(entry['filename'])
        except Exception as e:
            print(f"Error restoring {rid}: {e}")
            skipped.append({'id': rid, 'filename': entry['filename'], 'reason': 'error'})
    return jsonify({'success': True, 'restored': restored, 'skipped': skipped, 'count': len(restored)})


# ---- Plugins: removed .plg files and leftover plugin data on the flash drive ------------------
# Unraid keeps installed plugins as /boot/config/plugins/<name>.plg (settings and files usually live
# in /boot/config/plugins/<name>/, but a plugin can use any folder, e.g. /boot/config/borg-backup).
# Uninstalling moves the .plg to /boot/config/plugins-removed/ and usually leaves its data behind.
# Mount /boot/config at FLASH_CONFIG_DIR (default /flash).
#
# Two tiers: "safe" (removed/failed .plg files and same-named leftover folders) and "review"
# (folders a removed plugin's .plg refers to, or folders nothing explains). Review items are never
# preselected, show when they were last changed, and need an explicit confirmation to delete.
FLASH_CONFIG_DIR = os.getenv('FLASH_CONFIG_DIR', '/flash')
_PLUGIN_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')
# Folders that belong to Unraid itself: never listed, never deletable from here
_PROTECTED_PLUGIN_DIRS = {'dynamix', 'dockerman', 'dynamix.my.servers'}
_PROTECTED_FLASH_DIRS = {'plugins', 'plugins-removed', 'plugins-error', 'ssh', 'ssl', 'wireguard', 'pools',
                         'shares', 'modprobe.d', 'default', 'history', 'rclone'}
_SAFE_KINDS = ('removed', 'error', 'leftover')
_REVIEW_KINDS = ('related', 'unknown')


def _plugins_dir():
    return os.path.join(FLASH_CONFIG_DIR, 'plugins')


def _removed_dir():
    return os.path.join(FLASH_CONFIG_DIR, 'plugins-removed')


def _error_dir():
    return os.path.join(FLASH_CONFIG_DIR, 'plugins-error')


def _kind_source_dir(kind):
    return {'removed': _removed_dir(), 'error': _error_dir(), 'leftover': _plugins_dir(),
            'unknown': _plugins_dir(), 'related': FLASH_CONFIG_DIR}[kind]


def _plugins_available():
    return os.path.isdir(_plugins_dir())


def _dir_info(path):
    """(total bytes, file count, newest modification time as ISO text) of a folder."""
    total, count, newest = 0, 0, os.path.getmtime(path)
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                st = os.stat(os.path.join(dirpath, f))
            except OSError:
                continue
            total += st.st_size
            count += 1
            newest = max(newest, st.st_mtime)
    return total, count, datetime.fromtimestamp(newest).isoformat()


def _read_plg_text(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            return f.read(2 * 1024 * 1024)
    except OSError:
        return ''


def _plg_entities(text):
    return dict(re.findall(r'<!ENTITY\s+([A-Za-z0-9_.-]+)\s+"([^"]*)"', text))


def _read_plg_info(path, text=None):
    """Version/author/support link from a .plg file (XML with optional DOCTYPE entities)."""
    info = {'version': '', 'author': '', 'support': ''}
    text = _read_plg_text(path) if text is None else text
    entities = _plg_entities(text)
    tag = re.search(r'<PLUGIN\b([^>]*)>', text[:65536], re.S)
    if not tag:
        return info
    for key in info:
        m = re.search(rf'\b{key}\s*=\s*"([^"]*)"', tag.group(1))
        if m:
            value = m.group(1)
            ref = re.fullmatch(r'&([A-Za-z0-9_.-]+);', value.strip())
            if ref:
                value = entities.get(ref.group(1), '')
            info[key] = value[:200]
    return info


def _plg_folder_refs(text):
    """Folders on the flash drive that a .plg mentions: (top-level names under /boot/config,
    names under /boot/config/plugins). Entities like &name; are filled in first."""
    entities = _plg_entities(text)
    for _ in range(3):
        text = re.sub(r'&([A-Za-z0-9_.-]+);', lambda m: entities.get(m.group(1), m.group(0)), text)
    top = set(re.findall(r'/boot/config/([A-Za-z0-9][A-Za-z0-9_.-]*)', text))
    under = set(re.findall(r'/boot/config/plugins/([A-Za-z0-9][A-Za-z0-9_.-]*)', text))
    return {t.lower(): t for t in top}, {u.lower(): u for u in under}


def scan_plugins():
    """Everything the Plugins tab shows: installed plugins plus the 'safe' and 'review' items."""
    plugins, removed_dir, error_dir = _plugins_dir(), _removed_dir(), _error_dir()
    names = sorted(os.listdir(plugins), key=str.lower) if os.path.isdir(plugins) else []
    installed, installed_stems = [], set()
    used_top, used_under = set(), set()          # folders an installed plugin refers to
    for n in names:
        p = os.path.join(plugins, n)
        if n.lower().endswith('.plg') and os.path.isfile(p) and _PLUGIN_NAME.match(n):
            text = _read_plg_text(p)
            installed_stems.add(n[:-4].lower())
            installed.append(dict(name=n[:-4], filename=n, **_read_plg_info(p, text)))
            top, under = _plg_folder_refs(text)
            used_top |= set(top)
            used_under |= set(under)

    def plg_files(folder):
        return sorted(os.listdir(folder), key=str.lower) if os.path.isdir(folder) else []

    removed, errors, removed_stems, related = [], [], {}, []
    for n in plg_files(removed_dir):
        p = os.path.join(removed_dir, n)
        if n.lower().endswith('.plg') and os.path.isfile(p) and _PLUGIN_NAME.match(n):
            text = _read_plg_text(p)
            stem = n[:-4]
            removed_stems[stem.lower()] = n
            removed.append(dict(kind='removed', name=n, plugin=stem, size=os.path.getsize(p),
                                modified=datetime.fromtimestamp(os.path.getmtime(p)).isoformat(),
                                reinstalled=stem.lower() in installed_stems, **_read_plg_info(p, text)))
            if stem.lower() in installed_stems:
                continue  # the plugin is installed again, so its folders are in use
            top, under = _plg_folder_refs(text)
            for key, folder in top.items():
                if key in _PROTECTED_FLASH_DIRS or key in used_top or key in installed_stems:
                    continue
                path = os.path.join(FLASH_CONFIG_DIR, folder)
                if os.path.isdir(path) and not os.path.islink(path):
                    related.append((folder, path, n))
    for n in plg_files(error_dir):
        p = os.path.join(error_dir, n)
        if n.lower().endswith('.plg') and os.path.isfile(p) and _PLUGIN_NAME.match(n):
            errors.append(dict(kind='error', name=n, plugin=n[:-4], size=os.path.getsize(p),
                               modified=datetime.fromtimestamp(os.path.getmtime(p)).isoformat(),
                               **_read_plg_info(p)))

    leftovers, unknown, claimed = [], [], set()
    for n in names:
        p = os.path.join(plugins, n)
        if not (os.path.isdir(p) and not os.path.islink(p) and _PLUGIN_NAME.match(n)):
            continue
        low = n.lower()
        if low in _PROTECTED_PLUGIN_DIRS or low in installed_stems or low in used_under:
            continue
        size, count, newest = _dir_info(p)
        row = {'name': n, 'size': size, 'files': count, 'modified': newest}
        if low in removed_stems:
            leftovers.append(dict(kind='leftover', because=removed_stems[low], **row))
            claimed.add(low)
        else:
            unknown.append(dict(kind='unknown', **row))
    # Folders a removed plugin's .plg refers to (e.g. /boot/config/borg-backup for borg-backup-ui)
    seen, related_rows = set(), []
    for folder, path, plg in related:
        if folder.lower() in seen:
            continue
        seen.add(folder.lower())
        size, count, newest = _dir_info(path)
        related_rows.append(dict(kind='related', name=folder, because=plg, size=size, files=count, modified=newest))
    return {'installed': installed, 'removed': removed, 'errors': errors, 'leftovers': leftovers,
            'related': related_rows, 'unknown': unknown}


@app.route('/api/plugins', methods=['GET'])
@require_api_key
def get_plugins():
    if not _plugins_available():
        return jsonify({'available': False, 'installed': [], 'removed': [], 'errors': [],
                        'leftovers': [], 'related': [], 'unknown': []})
    return jsonify(dict(available=True, **scan_plugins()))


def _plugin_candidates():
    """{(kind, name): source path} of everything that may be deleted right now."""
    scan = scan_plugins()
    out = {}
    for kind, key in (('removed', 'removed'), ('error', 'errors'), ('leftover', 'leftovers'),
                      ('related', 'related'), ('unknown', 'unknown')):
        for item in scan[key]:
            out[(kind, item['name'])] = os.path.join(_kind_source_dir(kind), item['name'])
    return out


@app.route('/api/plugins/delete', methods=['POST'])
@require_api_key
def delete_plugin_files():
    """Move plugin files/folders to BACKUP_DIR/deleted-plugins/ (restorable).
    Body: {"items": [{"kind": "removed|error|leftover|related|unknown", "name": "..."}],
           "confirmed_review": false}. 'related' and 'unknown' items are only moved when
    confirmed_review is true. Installed plugins are never touched."""
    data = request.get_json(silent=True) or {}
    items = data.get('items')
    if not isinstance(items, list) or not items or not all(
            isinstance(i, dict) and isinstance(i.get('kind'), str) and isinstance(i.get('name'), str) for i in items):
        return jsonify({'error': 'items must be a non-empty list of {kind, name}'}), 400
    if not _plugins_available():
        return jsonify({'error': 'Flash config folder is not mounted'}), 503
    confirmed = data.get('confirmed_review') is True
    allowed = _plugin_candidates()  # re-checked now, so nothing installed or protected can be removed
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    done, skipped = [], []
    for item in items:
        kind, name = item['kind'], item['name']
        src = allowed.get((kind, name))
        if src is None:
            skipped.append({'name': name, 'reason': 'not something that can be removed'})
        elif kind in _REVIEW_KINDS and not confirmed:
            skipped.append({'name': name, 'reason': 'needs confirmation'})
        else:
            dest_dir = os.path.join(BACKUP_DIR, 'deleted-plugins', stamp, kind)
            try:
                os.makedirs(dest_dir, exist_ok=True)
                shutil.move(src, os.path.join(dest_dir, name))
                done.append(name)
            except Exception as e:
                print(f"Error removing plugin file {name}: {e}")
                skipped.append({'name': name, 'reason': 'error'})
    relax_permissions(os.path.join(BACKUP_DIR, 'deleted-plugins'))
    return jsonify({'success': True, 'deleted': done, 'skipped': skipped, 'count': len(done)})


def list_deleted_plugins():
    base = os.path.join(BACKUP_DIR, 'deleted-plugins')
    found = []
    for stamp in sorted(os.listdir(base) if os.path.isdir(base) else [], reverse=True):
        for kind in _SAFE_KINDS + _REVIEW_KINDS:
            kdir = os.path.join(base, stamp, kind)
            for name in sorted(os.listdir(kdir) if os.path.isdir(kdir) else []):
                p = os.path.join(kdir, name)
                if not _PLUGIN_NAME.match(name):
                    continue
                try:
                    when = datetime.strptime(stamp, '%Y%m%d-%H%M%S').isoformat()
                except ValueError:
                    when = datetime.fromtimestamp(os.path.getmtime(p)).isoformat()
                target = os.path.join(_kind_source_dir(kind), name)
                found.append({'id': f'{stamp}/{kind}/{name}', 'name': name, 'kind': kind,
                              'deleted_at': when,
                              'size': _dir_info(p)[0] if os.path.isdir(p) else os.path.getsize(p),
                              'exists': os.path.exists(target)})
    return found


@app.route('/api/deleted-plugins', methods=['GET'])
@require_api_key
def get_deleted_plugins():
    return jsonify(list_deleted_plugins())


@app.route('/api/deleted-plugins/restore', methods=['POST'])
@require_api_key
def restore_deleted_plugins():
    """Put deleted plugin files back where they were. Body: {"ids": [...]}. Existing files are kept."""
    data = request.get_json(silent=True) or {}
    ids = data.get('ids')
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        return jsonify({'error': 'ids must be a non-empty list'}), 400
    if not _plugins_available():
        return jsonify({'error': 'Flash config folder is not mounted'}), 503
    known = {d['id']: d for d in list_deleted_plugins()}
    restored, skipped = [], []
    for rid in ids:
        entry = known.get(rid)
        if not entry:
            skipped.append({'id': rid, 'reason': 'not found'})
            continue
        src = safe_path_join(os.path.join(BACKUP_DIR, 'deleted-plugins'), rid)
        dest_dir = _kind_source_dir(entry['kind'])
        dest = os.path.join(dest_dir, entry['name'])
        if src is None or not os.path.exists(src):
            skipped.append({'id': rid, 'reason': 'not found'})
        elif os.path.exists(dest):
            skipped.append({'id': rid, 'name': entry['name'], 'reason': 'exists'})
        else:
            try:
                os.makedirs(dest_dir, exist_ok=True)
                shutil.move(src, dest)
                restored.append(entry['name'])
            except Exception as e:
                print(f"Error restoring {rid}: {e}")
                skipped.append({'id': rid, 'name': entry['name'], 'reason': 'error'})
    return jsonify({'success': True, 'restored': restored, 'skipped': skipped, 'count': len(restored)})


@app.route('/api/backups', methods=['GET'])
@require_api_key
def list_backups():
    """List all backups"""
    backups = BackupManager.list_backups()
    return jsonify(backups)


@app.route('/api/backups', methods=['POST'])
@require_api_key
def create_backup():
    """Create a new backup"""
    data = request.get_json(silent=True) or {}
    backup_name = data.get('name')
    
    # Security: Validate backup name if provided
    if backup_name and not validate_backup_name(backup_name):
        return jsonify({'error': 'Invalid backup name. Use only alphanumeric characters and hyphens'}), 400
    
    try:
        backup_name = BackupManager.create_backup(backup_name)
        return jsonify({
            'success': True,
            'backup_name': backup_name,
            'message': f'Backup created: {backup_name}'
        })
    except FileExistsError:
        return jsonify({'error': 'A backup with that name already exists'}), 409
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error creating backup: {e}")
        return jsonify({'error': 'Failed to create backup'}), 500


@app.route('/api/backups/<backup_name>', methods=['DELETE'])
@require_api_key
def delete_backup(backup_name):
    """Delete a backup"""
    # Security: Validate backup name
    if not validate_backup_name(backup_name):
        return jsonify({'error': 'Invalid backup name'}), 400
    
    backup_path = safe_path_join(BACKUP_DIR, backup_name)
    
    if backup_path is None or not os.path.exists(backup_path):
        return jsonify({'error': 'Backup not found'}), 404
    
    try:
        shutil.rmtree(backup_path)
        return jsonify({
            'success': True,
            'message': f'Backup {backup_name} deleted'
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error deleting backup: {e}")
        return jsonify({'error': 'Failed to delete backup'}), 500

@app.route('/api/backups/<backup_name>/restore', methods=['POST'])
@require_api_key
def restore_backup(backup_name):
    """Restore templates from a backup"""
    # Security: Validate backup name
    if not validate_backup_name(backup_name):
        return jsonify({'error': 'Invalid backup name'}), 400
    
    backup_path = safe_path_join(BACKUP_DIR, backup_name)
    if backup_path is None:
        return jsonify({'error': 'Invalid backup path'}), 400
        
    templates_backup_path = os.path.join(backup_path, 'templates')
    
    if not os.path.exists(backup_path):
        return jsonify({'error': 'Backup not found'}), 404
    
    if not os.path.exists(templates_backup_path):
        return jsonify({'error': 'Templates not found in backup'}), 404
    
    try:
        # Count templates to restore
        template_files = [f for f in os.listdir(templates_backup_path) 
                         if f.endswith('.xml') and validate_filename(f)]
        
        # Safety net: snapshot the current templates before overwriting them
        pre_restore = os.path.join(BACKUP_DIR, 'pre-restore',
                                   datetime.now().strftime('%Y%m%d-%H%M%S'))
        if os.path.exists(TEMPLATE_DIR):
            shutil.copytree(TEMPLATE_DIR, pre_restore, dirs_exist_ok=True)
            relax_permissions(pre_restore)

        # Copy templates back to templates directory
        restored_count = 0
        for template_file in template_files:
            src = safe_path_join(templates_backup_path, template_file)
            dst = safe_path_join(TEMPLATE_DIR, template_file)
            
            if src and dst:
                shutil.copy2(src, dst)
                restored_count += 1
        
        return jsonify({
            'success': True,
            'message': f'Restored {restored_count} templates from backup {backup_name}',
            'restored_count': restored_count
        })
    except Exception as e:
        # Security: Don't expose detailed error messages
        print(f"Error restoring backup: {e}")
        return jsonify({'error': 'Failed to restore backup'}), 500

@app.route('/')
@app.route('/index.html')
def index():
    """Serve the React app index page. The app version is added to the script/style URLs so a
    browser never keeps running an old UI after an update."""
    with open(os.path.join(app.root_path, 'static', 'index.html'), encoding='utf-8') as f:
        html_text = f.read().replace('__VERSION__', __version__)
    response = app.response_class(html_text, mimetype='text/html')
    response.headers['Cache-Control'] = 'no-cache'
    return response

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files (CSS, JS, etc)"""
    response = send_from_directory('static', filename)
    
    # Set correct MIME type for JavaScript files
    if filename.endswith('.jsx') or filename.endswith('.js'):
        response.headers['Content-Type'] = 'application/javascript; charset=utf-8'
    elif filename.endswith('.css'):
        response.headers['Content-Type'] = 'text/css; charset=utf-8'

    # Always revalidate (cheap 304 via ETag) so updated files are picked up right away
    response.headers['Cache-Control'] = 'no-cache'
    return response

@app.route('/favicon.ico')
def favicon():
    """Serve favicon or return 204 No Content"""
    return '', 204

if __name__ == '__main__':
    # Security: Disable debug mode in production
    debug_mode = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    if debug_mode:
        print("WARNING: Running in DEBUG mode. Disable in production!")
    
    # The Werkzeug debugger allows code execution: only ever bind it to localhost
    app.run(host='127.0.0.1' if debug_mode else '0.0.0.0', port=8889, debug=debug_mode)
    
