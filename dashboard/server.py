"""Local CloudGuard viewer. No cloud calls unless explicitly started with --live."""
import argparse
import json
import re
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
HOST = '127.0.0.1:8765'


def aws(*args):
    return subprocess.check_output(
        ['aws', *args, '--region', 'ap-south-1', '--profile', 'cloudguard', '--no-cli-pager'],
        text=True, timeout=35).strip()


def fetch():
    url = aws('cloudformation', 'describe-stacks', '--stack-name', 'cloudguard-api',
              '--query', "Stacks[0].Outputs[?OutputKey=='IncidentUrl'].OutputValue | [0]", '--output', 'text')
    if not re.fullmatch(r'https://[a-z0-9]+\.execute-api\.ap-south-1\.amazonaws\.com/v1/incidents', url):
        raise ValueError('Unexpected API endpoint')
    creds = json.loads(aws('configure', 'export-credentials', '--format', 'process'))
    if not creds.get('SessionToken'):
        raise ValueError('Use temporary AWS login credentials')
    # Credentials are passed over stdin, never to the browser or command line.
    config = 'user = "{}:{}"\nheader = "x-amz-security-token: {}"\n'.format(
        creds['AccessKeyId'], creds['SecretAccessKey'], creds['SessionToken'])
    result = subprocess.run(['curl','-q','-fsS','--max-time','28','--aws-sigv4',
                             'aws:amz:ap-south-1:execute-api','--config','-',url],
                            input=config, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


class Viewer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') != HOST or self.headers.get('Sec-Fetch-Site','none') not in ('same-origin','none'):
            return self.send_error(403)
        if self.path == '/':
            data = (ROOT/'index.html').read_bytes()
            mime = 'text/html; charset=utf-8'
        elif self.path == '/data':
            if self.headers.get('X-CloudGuard') != 'viewer':
                return self.send_error(403)
            try:
                payload = fetch() if self.server.live else json.loads((ROOT/'demo.json').read_text())
            except (ValueError, OSError, KeyError, subprocess.SubprocessError):
                return self.send_error(502, 'Check CLI login, IAM access, API stack and curl')
            payload['live'] = self.server.live
            data = json.dumps(payload).encode()
            mime = 'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    with HTTPServer(('127.0.0.1',8765), Viewer) as server:
        server.live = parser.parse_args().live
        print('http://'+HOST, 'AWS' if server.live else 'Offline demo', flush=True)
        server.serve_forever()
