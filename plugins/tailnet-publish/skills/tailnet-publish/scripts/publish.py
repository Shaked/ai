#!/usr/bin/env python3
"""Publish selected static documents without replacing unrelated Tailscale routes."""
import argparse
import datetime
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import plistlib
import urllib.request
import shutil
import subprocess
import sys
import uuid


def run(argv):
    result = subprocess.run(argv, capture_output=True, check=True)
    return result.stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(temp, path)


def serve_config(args):
    return json.loads(run([args.tailscale, 'serve', 'status', '--json']))


def identity(args):
    state = json.loads(run([args.tailscale, 'status', '--json']))
    if state.get('BackendState') != 'Running':
        raise RuntimeError('Tailscale is not running and connected.')
    node = state['Self']
    host = node['DNSName'].rstrip('.')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', host):
        raise RuntimeError('Unexpected Tailscale hostname.')
    ips = [str(ipaddress.ip_address(ip)) for ip in node['TailscaleIPs']]
    ip = next((ip for ip in ips if ':' not in ip), None)
    if not ip:
        raise RuntimeError('No IPv4 tailnet address is available for HTTPS verification.')
    return host, ip


def handler(config, host, route):
    return config.get('Web', {}).get(host + ':443', {}).get('Handlers', {}).get(route)


def check_owner(current, manifest):
    expected = {'Proxy': manifest['backend']} if manifest else None
    if current is not None and current != expected:
        raise RuntimeError('Route collision: this route is not owned by this publication.')


def unaffected(config, host, route):
    result = json.loads(json.dumps(config))
    result.get('Web', {}).get(host + ':443', {}).get('Handlers', {}).pop(route, None)
    web = result.get('Web', {})
    if host + ':443' in web and not web[host + ':443'].get('Handlers'):
        web.pop(host + ':443')
    if not web:
        result.pop('Web', None)
    tcp = result.get('TCP', {})
    if tcp.get('443') == {'HTTPS': True} and not any(site.endswith(':443') for site in web):
        tcp.pop('443')
    if not tcp:
        result.pop('TCP', None)
    return result


def set_route(args, route, target):
    run([args.tailscale, 'serve', '--yes', '--bg', '--https=443',
         '--set-path=' + route, str(target)])


def disable_route(args, route):
    run([args.tailscale, 'serve', '--yes', '--https=443', '--set-path=' + route, 'off'])


def verify(args, host, ip, route, expected, resource=''):
    url = f'https://{host}{route}/{resource}'
    body = run([args.curl, '--fail', '--silent', '--show-error', '--location',
                '--connect-timeout', '10', '--max-time', '30', '--retry', '2',
                '--resolve', f'{host}:443:{ip}', '--noproxy', '*', url])
    if digest(body) != expected:
        raise RuntimeError('HTTPS content does not match the selected document snapshot.')
    return url


def with_navigation(args, host, ip, page):
    """Add the host's own navigation script to the page, where the host has one at /nav.js."""
    try:
        script = run([args.curl, '--fail', '--silent', '--max-time', '10', '--resolve', f'{host}:443:{ip}',
                      '--noproxy', '*', f'https://{host}/nav.js'])
    except subprocess.CalledProcessError:
        return page
    line = b'<script src="/nav.js"></script>'
    if b'tailnet-nav' not in script or re.search(rb'<script[^>]*\ssrc=["\']?/nav\.js\b', page):
        return page
    # First in <head>, so the page has its theme before it shows. Where the page does not start the usual way, at the end,
    # because any other place can be inside a script or a drawing of the page.
    head = re.match(rb'\s*<!doctype html>\s*(<html[^>]*>\s*)?<head>(\s*<meta charset=[^>]*>)?', page, re.I)
    return page[:head.end()] + line + page[head.end():] if head else page + line


def ensure_server(args, root):
    """One loopback Caddy server, with launchd persistence on this Mac."""
    marker = digest(str(root).encode())[:24]
    url = f'http://127.0.0.1:{args.server_port}/__tailnet_publisher_health'
    def healthy():
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.read().decode() != marker:
                    raise RuntimeError('The document server port belongs to another service.')
                return True
        except urllib.error.HTTPError as error:
            raise RuntimeError('The document server port belongs to another service.') from error
        except urllib.error.URLError:
            return False
    if healthy():
        return
    config = {
        'admin': {'disabled': True},
        'apps': {'http': {'servers': {'documents': {
            'listen': [f'127.0.0.1:{args.server_port}'],
            'routes': [
                {'match': [{'path': ['/__tailnet_publisher_health']}],
                 'handle': [{'handler': 'static_response', 'body': marker}], 'terminal': True},
                {'handle': [{'handler': 'headers', 'response': {'set': {
                    'X-Content-Type-Options': ['nosniff'], 'Referrer-Policy': ['no-referrer']}}},
                    {'handler': 'file_server', 'root': str(root / 'public')}]}]
        }}}}
    }
    config_path = root / 'server.json'
    save(config_path, config)
    if sys.platform == 'darwin':
        label = 'local.tailnet-pages.' + marker
        agent = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
        agent.parent.mkdir(parents=True, exist_ok=True)
        job = {'Label': label, 'ProgramArguments': [args.caddy, 'run', '--config', str(config_path)],
               'RunAtLoad': True, 'KeepAlive': True, 'ProcessType': 'Background',
               'StandardOutPath': str(root / 'server.log'), 'StandardErrorPath': str(root / 'server.log')}
        if agent.exists() and plistlib.loads(agent.read_bytes()) != job:
            raise RuntimeError('A different launch agent already uses the publication service name.')
        agent.write_bytes(plistlib.dumps(job))
        target = f'gui/{os.getuid()}'
        active = subprocess.run(['launchctl', 'print', target + '/' + label], capture_output=True)
        if active.returncode:
            run(['launchctl', 'bootstrap', target, str(agent)])
        else:
            run(['launchctl', 'kickstart', target + '/' + label])
    else:
        run([args.caddy, 'start', '--config', str(config_path)])
    # Bounded readiness polling. No service or route is replaced on port conflict.
    import time
    for _ in range(20):
        if healthy():
            return
        time.sleep(0.25)
    raise RuntimeError('The loopback document server did not become ready.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['publish', 'status', 'remove'])
    parser.add_argument('html', nargs='?', metavar='document', help='HTML or Markdown file to publish')
    parser.add_argument('--slug', required=True)
    parser.add_argument('--asset', action='append', default=[])
    parser.add_argument('--markdown-source', type=Path, help='Companion .md source for HTML view/copy controls')
    parser.add_argument('--state-dir', type=Path, default=Path.home() / '.local/share/tailnet-pages')
    parser.add_argument('--tailscale', default=shutil.which('tailscale') or '/opt/homebrew/bin/tailscale')
    parser.add_argument('--server-port', type=int, default=8082)
    parser.add_argument('--caddy', default=shutil.which('caddy') or '/opt/homebrew/bin/caddy')
    parser.add_argument('--node', default=shutil.which('node') or 'node', help='Node.js for Markdown rendering only')
    parser.add_argument('--curl', default=shutil.which('curl') or '/usr/bin/curl')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', args.slug) or len(args.slug) > 80:
        parser.error('Use a slug of at most 80 lowercase letters, digits, and hyphens.')
    root = args.state_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        perform(args, root)


def perform(args, root):
    route = '/docs/' + args.slug
    host, ip = identity(args)
    before = serve_config(args)
    if before.get('AllowFunnel', {}).get(host + ':443'):
        raise RuntimeError('Port 443 has public Funnel enabled. Publication requires a private Serve port.')
    item = root / args.slug
    record = item / 'publication.json'
    manifest = json.loads(record.read_text()) if record.exists() else None
    if manifest and (manifest['hostname'] != host or manifest['route'] != route):
        raise RuntimeError('Publication belongs to another hostname or route.')
    current = handler(before, host, route)
    check_owner(current, manifest)
    if handler(before, host, route + '/') is not None:
        raise RuntimeError('Route collision: another publisher owns this route with a trailing slash.')
    if args.action == 'status':
        if not manifest or not current:
            raise RuntimeError('No active managed publication exists for this slug.')
        ensure_server(args, root)
        url = verify(args, host, ip, route, manifest['sha256'])
        result = {'url': url, 'sha256': manifest['sha256'], 'status': 'verified'}
        if manifest.get('format') == 'markdown' or manifest.get('markdown_sha256'):
            result['markdown_url'] = verify(args, host, ip, route, manifest.get('markdown_sha256', manifest['source_sha256']), 'source.md')
            result['markdown_view_url'] = url + '?view=md'
        print(json.dumps(result, indent=2))
        return
    if args.action == 'remove':
        if not manifest:
            raise RuntimeError('No managed publication exists for this slug.')
        if current:
            disable_route(args, route)
        after = serve_config(args)
        if handler(after, host, route) is not None:
            raise RuntimeError('Route removal did not complete.')
        if unaffected(before, host, route) != unaffected(after, host, route):
            raise RuntimeError('Unrelated Serve configuration changed. Inspect Serve status.')
        print('Removed managed route. Snapshots retained. Existing routes preserved.')
        return
    if not args.html:
        raise RuntimeError('publish requires an HTML or Markdown file path.')
    source = Path(args.html).expanduser().resolve(strict=True)
    if source.suffix.lower() not in ('.html', '.htm', '.md', '.markdown') or not source.is_file():
        raise RuntimeError('Select an existing HTML or Markdown file.')
    is_markdown = source.suffix.lower() in ('.md', '.markdown')
    source_bytes = source.read_bytes()
    companion = getattr(args, 'markdown_source', None)
    if is_markdown and companion:
        raise RuntimeError('Markdown input already provides its own source. Use --markdown-source with HTML only.')
    markdown_source = source if is_markdown else Path(companion).expanduser().resolve(strict=True) if companion else None
    markdown_bytes = None
    if markdown_source:
        if markdown_source.suffix.lower() not in ('.md', '.markdown') or not markdown_source.is_file():
            raise RuntimeError('The companion Markdown source must be an existing .md or .markdown file.')
        markdown_bytes = markdown_source.read_bytes()
        markdown_bytes.decode('utf-8')
        command = [args.node, str(Path(__file__).with_name('render-markdown.cjs')), str(markdown_source)]
        if not is_markdown:
            command.append(str(source))
        rendered = run(command)
    else:
        rendered = source_bytes
    rendered = with_navigation(args, host, ip, rendered)
    assets = []
    for name in args.asset:
        relative = Path(name)
        reserved = {'index.html', 'source.md'} if markdown_source else {'index.html'}
        if relative.is_absolute() or '..' in relative.parts or relative.as_posix().casefold() in reserved:
            raise RuntimeError('Assets require relative paths without traversal or generated-file replacement.')
        candidate = source.parent / relative
        if any(p.is_symlink() for p in [candidate, *candidate.parents] if p != source.parent.parent):
            raise RuntimeError('Asset symlinks are not supported.')
        candidate.resolve(strict=True).relative_to(source.parent)
        if not candidate.is_file():
            raise RuntimeError('Each asset must be an explicit file.')
        assets.append((relative, candidate))
    version = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    snapshot = root / 'public' / args.slug / version
    snapshot.mkdir(parents=True, mode=0o700)
    (snapshot / 'index.html').write_bytes(rendered)
    if markdown_source:
        (snapshot / 'source.md').write_bytes(markdown_bytes)
    for relative, candidate in assets:
        target = snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, target)
    expected = digest((snapshot / 'index.html').read_bytes())
    backend = f'http://127.0.0.1:{args.server_port}/{args.slug}/{version}'
    ensure_server(args, root)
    try:
        set_route(args, route, backend)
        after = serve_config(args)
        if handler(after, host, route) != {'Proxy': backend}:
            raise RuntimeError('The new route does not point to the publication snapshot.')
        if unaffected(before, host, route) != unaffected(after, host, route):
            raise RuntimeError('Unrelated Serve configuration changed. Inspect Serve status.')
        url = verify(args, host, ip, route, expected)
        markdown_url = verify(args, host, ip, route, digest(markdown_bytes), 'source.md') if markdown_source else None
        manifest = dict(hostname=host, route=route, url=url, snapshot=str(snapshot),
                        backend=backend, source=str(source), sha256=expected, assets=args.asset, published_at=version,
                        format='markdown' if is_markdown else 'html', source_sha256=digest(source_bytes))
        if markdown_url:
            manifest['markdown_url'] = markdown_url
            manifest['markdown_view_url'] = url + '?view=md'
            manifest['markdown_source'] = str(markdown_source)
            manifest['markdown_sha256'] = digest(markdown_bytes)
        record.parent.mkdir(parents=True, exist_ok=True)
        save(record, manifest)
    except Exception:
        # Restore only our route. Never restore or reset the whole Serve configuration.
        try:
            if current:
                set_route(args, route, current['Proxy'])
            else:
                disable_route(args, route)
        except Exception as rollback:
            print('Route rollback also failed: ' + str(rollback), file=sys.stderr)
        raise
    result = {'url': url, 'sha256': expected, 'existing_routes': 'preserved', 'snapshot': str(snapshot)}
    if markdown_url:
        result['markdown_url'] = markdown_url
        result['markdown_view_url'] = url + '?view=md'
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print('Publication failed: ' + str(error), file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            print(error.stderr.decode(errors='replace').strip(), file=sys.stderr)
        sys.exit(1)
