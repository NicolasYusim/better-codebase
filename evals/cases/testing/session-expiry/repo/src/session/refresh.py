from .model import Session


SESSION_TTL_SECONDS = 30 * 24 * 60 * 60


def refresh_session(session: Session, now_ms: int, store) -> Session:
    session.expires_at = now_ms + SESSION_TTL_SECONDS
    store.save(session)
    return session
