"""Check on your real project that one user cannot reach another's data.

Needs two existing test users. You type their passwords; nothing is saved.
No Gemini quota is used.

Usage:
    python -m scripts.check_isolation first@example.com second@example.com
"""

import sys
import uuid
from getpass import getpass

from langchain_core.documents import Document
from supabase import Client

from app.config import get_settings
from app.db.auth import create_public_client, create_user_client, verify_token
from app.db.store import (
    StoreError,
    delete_document,
    list_documents,
    save_document,
    search_chunks,
)


def sign_in(email: str) -> tuple[Client, uuid.UUID]:
    """Sign in and return a database client for that user and the user id."""
    settings = get_settings()
    public = create_public_client(settings)
    session = public.auth.sign_in_with_password(
        {"email": email, "password": getpass(f"Password for {email}: ")}
    ).session
    user = verify_token(public, session.access_token)
    return create_user_client(settings, session.access_token), user.id


def main() -> int:
    """Run the checks. Returns 0 only if every check passes."""
    if len(sys.argv) != 3 or sys.argv[1] == sys.argv[2]:
        print("Usage: python -m scripts.check_isolation first@... second@...")
        return 2
    try:
        first, first_id = sign_in(sys.argv[1])
        second, second_id = sign_in(sys.argv[2])
    except Exception as error:
        print(f"Login failed: {error}", file=sys.stderr)
        return 1

    vector = [1.0] + [0.0] * 767
    chunk = Document(page_content="private note", metadata={"page": 1, "chunk_index": 0})
    fingerprint = f"isolation-{uuid.uuid4().hex}"
    try:
        document_id, _ = save_document(
            first, first_id, "isolation.pdf", fingerprint, [chunk], [vector]
        )
    except StoreError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    def second_cannot_write_as_first() -> bool:
        try:
            save_document(
                second, first_id, "x.pdf", fingerprint + "x", [chunk], [vector]
            )
        except StoreError:
            return True
        return False

    try:
        checks = {
            "Owner can search the document": any(
                r.document_id == document_id
                for r in search_chunks(first, first_id, vector, 20)
            ),
            "Other user does not see it in the list": all(
                d["id"] != document_id for d in list_documents(second, second_id)
            ),
            "Other user cannot search with the owner's id": not search_chunks(
                second, first_id, vector, 20
            ),
            "Other user cannot delete it": not delete_document(
                second, first_id, document_id
            ),
            "Other user cannot save as the owner": second_cannot_write_as_first(),
        }
    finally:
        delete_document(first, first_id, document_id)

    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
