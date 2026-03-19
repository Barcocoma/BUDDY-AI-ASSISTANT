"""
CLI helper to create or update storage keys.
"""

from __future__ import annotations

import argparse
import sys

from memory_api.config import get_settings
from memory_api.db import Database
from memory_api.security import hash_storage_key


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register or rotate a storage key for the Memory API."
    )
    parser.add_argument("storage_name", help="Logical storage identifier")
    parser.add_argument("storage_key", help="Secret key to associate with the storage")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    settings = get_settings()
    database = Database(
        settings.database_url,
        ivfflat_lists=settings.ivfflat_lists,
        ivfflat_probes=settings.ivfflat_probes,
    )
    salt, key_hash = hash_storage_key(args.storage_key)
    storage_id = database.upsert_storage_key(
        storage_name=args.storage_name, key_salt=salt, key_hash=key_hash
    )
    database.close()
    print(
        f"Storage '{args.storage_name}' registered/updated (storage_id={storage_id})."
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
