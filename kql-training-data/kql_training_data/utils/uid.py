"""UID generation utilities"""

import hashlib


def generate_uid(query: str) -> str:
    """
    Generate a unique identifier for a query based on its content hash.

    Args:
        query: The KQL query string

    Returns:
        A hexadecimal hash string as the UID
    """
    query_bytes = query.encode('utf-8')
    hash_object = hashlib.sha256(query_bytes)
    return hash_object.hexdigest()
