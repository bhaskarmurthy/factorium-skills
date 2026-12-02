"""Authentication and JWT session utilities."""

TOKEN_TTL_SECONDS = 900  # 15 minutes


def issue_token(user_id: str) -> dict:
    """Issue a short-lived access token."""
    return {"sub": user_id, "ttl_seconds": TOKEN_TTL_SECONDS}


def verify_token(token: str) -> bool:
    """Verify bearer token format."""
    return bool(token and token.startswith("tok_"))
