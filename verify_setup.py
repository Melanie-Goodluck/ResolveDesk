"""Verify first-run setup in a disposable copy; never open the working database."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent

# Executed in the disposable project after the documented initialization commands.
SMOKE = r'''
import secrets
from fastapi.testclient import TestClient
from auth_store import create_account
from api import app

password = secrets.token_urlsafe(32)
create_account('setupcustomer', password, 'customer', 'CUST-001')
create_account('setupstaff', password, 'staff')
with TestClient(app) as client:
    def check(path, expected=200, headers=None):
        response = client.get(path, headers=headers)
        assert response.status_code == expected, (path, response.status_code)
        return response
    check('/api/health/live')
    for path in ('/', '/staff', '/cases'):
        check(path)
    products = check('/api/products').json()['products']
    assert len(products) == 12, len(products)
    for product in products:
        pid = product['product_id']
        check('/api/products/' + pid)
        image = check('/static/products/' + pid + '-ai.png')
        assert image.content.startswith(b'\x89PNG\r\n\x1a\n'), pid
    check('/api/orders', 401)
    for username, role in (('setupcustomer', 'customer'), ('setupstaff', 'staff')):
        response = client.post('/api/auth/login', json={'username': username, 'password': password})
        assert response.status_code == 200, response.status_code
        headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
        assert check('/api/auth/me', headers=headers).json()['role'] == role
        if role == 'customer':
            check('/api/orders', headers=headers)
            check('/api/refund-requests', headers=headers)
            check('/api/support/cases', headers=headers)
            check('/api/staff/access-check', 403, headers)
        else:
            check('/api/staff/access-check', headers=headers)
            check('/api/staff/proposals', headers=headers)
            check('/api/staff/cases', headers=headers)
        assert client.post('/api/auth/logout', headers=headers).status_code == 200
        check('/api/auth/me', 401, headers)
print('PASS: fresh database, 12 product pages/images, customer/staff API access and logout.')
'''


def main():
    environment = os.environ.copy()
    # Never inherit an operator's live database override, including in Docker.
    environment.pop('RESOLVEDESK_DB_PATH', None)
    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
        environment.pop(name, None)
    with tempfile.TemporaryDirectory(prefix='resolvedesk-setup-') as folder:
        target = Path(folder)
        for source in ROOT.glob('*.py'):
            shutil.copy2(source, target / source.name)
        (target / 'data').mkdir()
        for name in ('orders.json', 'catalogue.json', 'product_details.json'):
            shutil.copy2(ROOT / 'data' / name, target / 'data' / name)
        shutil.copytree(ROOT / 'static', target / 'static')
        print('Checking a disposable copy. Your working database is not used.', flush=True)
        for command in (
            ['migrate_orders.py'], ['migrate_products.py'], ['manage_accounts.py', 'init'],
            ['-c', SMOKE],
        ):
            subprocess.run([sys.executable, *command], cwd=target, env=environment, check=True)
    print('Disposable files removed. Live Ollama inference and browser interaction were not tested.')


if __name__ == '__main__':
    main()
