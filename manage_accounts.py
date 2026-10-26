"""Local operator command. Never expose account provisioning as an AI tool."""
import argparse
import getpass
import json
import sqlite3
from auth_store import initialize_auth, create_account


def main():
    parser = argparse.ArgumentParser(description='Manage local ResolveDesk demo accounts.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init', help='Back up the database and add authentication tables.')
    create = commands.add_parser('create', help='Create one account without overwriting existing accounts.')
    create.add_argument('username')
    create.add_argument('--role', choices=['customer', 'staff'], required=True)
    create.add_argument('--customer-id')
    args = parser.parse_args()
    try:
        if args.command == 'init':
            backup = initialize_auth()
            print('Auth tables ready. Existing records kept.')
            print('Backup:', backup)
        else:
            password = getpass.getpass('Choose a demo-only password (15–128 characters): ')
            confirmation = getpass.getpass('Type it again: ')
            if password != confirmation:
                parser.exit(1, 'Passwords do not match. No account created.\n')
            result = create_account(args.username, password, args.role, args.customer_id)
            print(json.dumps(result, indent=2))
            print('Account created. Password was not printed or stored as plain text.')
    except (ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(1, f'Account setup failed: {exc}\n')


if __name__ == '__main__':
    main()
