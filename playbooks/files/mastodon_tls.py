"""Manage only this playbook's nginx listener. Private material stays on the host."""
import argparse
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import tempfile
import time

SITE = Path('/etc/nginx/conf.d/mastodon-tls.conf')
BUNDLE = Path('/etc/nginx/mastodon-tls.pem')
MARKER = b'# Managed by mstdn-ansible tls.yml\n'


def render(domain, listen, port):
    if not re.fullmatch(r'(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+', domain):
        raise ValueError('Expected a DNS name')
    if listen not in ('127.0.0.1', '0.0.0.0') or not 1 <= port <= 65535 or port == 443:
        raise ValueError('Invalid endpoint')
    return MARKER + f"""map $http_upgrade $mastodon_tls_connection {{
    default upgrade;
    '' close;
}}
server {{
    listen {listen}:443 ssl;
    server_name {domain};
    ssl_certificate {BUNDLE};
    ssl_certificate_key {BUNDLE};
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 99m;
    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Host {domain};
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $mastodon_tls_connection;
        proxy_buffering off;
        proxy_read_timeout 3600s;
    }}
}}
""".encode()


def replace(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def nginx_test():
    result = subprocess.run(['nginx', '-t'], capture_output=True, check=True)
    if b'conflicting server name' in result.stderr:
        raise RuntimeError('An existing nginx site conflicts with this listener')


def probe(domain, context, leaf):
    with socket.create_connection(('127.0.0.1', 443), timeout=2) as conn:
        with context.wrap_socket(conn, server_hostname=domain) as tls:
            if tls.getpeercert(binary_form=True) != leaf:
                raise RuntimeError('Unexpected certificate on the TLS listener')
            tls.sendall(f'GET /health HTTP/1.1\r\nHost: {domain}\r\nConnection: close\r\n\r\n'.encode())
            if tls.makefile('rb').readline(1024).split()[1:2] != [b'200']:
                raise RuntimeError('TLS upstream health check failed')


def deploy(site, bundle, check, verify):
    if any(p.is_symlink() for p in (SITE, BUNDLE)):
        raise ValueError('Refusing a redirected listener or bundle')
    old_site = SITE.read_bytes() if SITE.exists() else None
    old_bundle = BUNDLE.read_bytes() if BUNDLE.exists() else None
    if (old_site is None) != (old_bundle is None) or (old_site is not None and not old_site.startswith(MARKER)):
        raise ValueError('Refusing an unmanaged site or incomplete installation')
    nginx_test()
    if old_site == site and old_bundle == bundle:
        verify()
        return
    print('TLS change')
    if check:
        return
    reload_requested = False
    try:
        replace(BUNDLE, bundle)
        replace(SITE, site)
        nginx_test()
        reload_requested = True
        subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
        for attempt in range(12):
            try:
                verify()
                return
            except (OSError, RuntimeError):
                if attempt == 11:
                    raise
                time.sleep(0.5)
    except Exception:
        replace(SITE, old_site)
        replace(BUNDLE, old_bundle)
        nginx_test()
        if reload_requested:
            subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('domain')
    parser.add_argument('certificate', type=Path)
    parser.add_argument('key', type=Path)
    parser.add_argument('listen')
    parser.add_argument('port', type=int)
    parser.add_argument('ca')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    site = render(args.domain, args.listen, args.port)
    if args.key.stat().st_mode & 0o077:
        raise ValueError('The supplied key must be private')
    verify = ['openssl', 'verify', '-purpose', 'sslserver', '-verify_hostname', args.domain]
    if args.ca != '-':
        verify += ['-CAfile', args.ca]
    subprocess.run([*verify, '-untrusted', args.certificate, args.certificate], check=True, capture_output=True)
    cert = args.certificate.read_bytes()
    leaf = ssl.PEM_cert_to_DER_cert(cert.split(b'-----END CERTIFICATE-----', 1)[0].decode() + '-----END CERTIFICATE-----')
    context = ssl.create_default_context(cafile=None if args.ca == '-' else args.ca)
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(args.certificate, args.key, password='')
    bundle = cert.rstrip() + b'\n' + args.key.read_bytes()
    deploy(site, bundle, args.check, lambda: probe(args.domain, context, leaf))


if __name__ == '__main__':
    main()
