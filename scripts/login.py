"""Sign in and print an access token for trying the API.

You type the password yourself; it is not shown or saved.

Usage:
    python -m scripts.login you@example.com
"""

import sys
from getpass import getpass

from app.config import get_settings
from app.db.auth import create_public_client
from app.db.store import StoreError


def main() -> int:
    """Sign in and return a process exit code (0 means success)."""
    if len(sys.argv) != 2:
        print("Usage: python -m scripts.login you@example.com")
        return 2
    try:
        client = create_public_client(get_settings())
    except StoreError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    try:
        response = client.auth.sign_in_with_password(
            {"email": sys.argv[1], "password": getpass("Password: ")}
        )
    except Exception as error:  # Wrong password, unconfirmed user or network.
        print(f"Login failed: {error}", file=sys.stderr)
        return 1

    print(f"\nUser id: {response.user.id}")
    print("Access token (expires in about an hour; do not share it):\n")
    print(response.session.access_token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
