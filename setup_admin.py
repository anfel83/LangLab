"""Provision the sole LangLab administrator in the configured local library."""
import getpass

from library import ADMIN_USERNAME, LibraryError, provision_admin


def main():
    password = getpass.getpass(f'Password for {ADMIN_USERNAME}: ')
    try:
        provision_admin(password)
    except LibraryError as error:
        raise SystemExit(str(error))
    print(f'Administrator configured: {ADMIN_USERNAME}')


if __name__ == '__main__':
    main()
