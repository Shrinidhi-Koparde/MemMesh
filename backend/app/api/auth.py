"""Authentication routes with rate limiting, lockout protection, and anti-enumeration."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_access_token, hash_password, needs_rehash, verify_password
from app.models import AuditLog, User
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new standard user. Role is strictly forced to 'user' server-side."""
    settings = get_settings()
    enforce_rate_limit(request, scope="auth_register", limit=settings.auth_rate_limit_per_minute)

    norm_email = payload.email.strip().lower()
    norm_username = payload.username.strip()

    existing = db.scalar(
        select(User).where(
            or_(User.email == norm_email, User.username == norm_username)
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration could not be completed with the provided email or username.",
        )

    user = User(
        email=norm_email,
        username=norm_username,
        password_hash=hash_password(payload.password),
        role="user",  # Server-enforced default; privilege escalation impossible
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(
        AuditLog(
            actor_id=user.user_id,
            action="auth.register",
            resource_type="user",
            resource_id=str(user.user_id),
            audit_metadata={"role": "user"},
        )
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.user_id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email or username and return a signed JWT."""
    settings = get_settings()
    enforce_rate_limit(
        request,
        scope="auth_login",
        limit=settings.auth_rate_limit_per_minute,
        extra_key=payload.identifier,
    )

    ident = payload.identifier.strip()
    user = db.scalar(
        select(User).where(
            or_(User.email == ident.lower(), User.username == ident)
        )
    )

    now = datetime.now(timezone.utc)
    if user is None:
        # Constant-ish work to reduce timing side-channel
        verify_password(payload.password, "$argon2id$v=19$m=65536,t=2,p=2$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if user.locked_until is not None:
        locked = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked > now:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account temporarily locked due to repeated failed login attempts.",
            )

    if not verify_password(payload.password, user.password_hash) or not user.is_active:
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.add(
            AuditLog(
                actor_id=user.user_id,
                action="auth.login_failed",
                resource_type="user",
                resource_id=str(user.user_id),
                audit_metadata={"failed_attempts": user.failed_login_attempts},
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    db.add(
        AuditLog(
            actor_id=user.user_id,
            action="auth.login_success",
            resource_type="user",
            resource_id=str(user.user_id),
            audit_metadata={},
        )
    )
    db.commit()

    token = create_access_token(user.user_id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user profile."""
    return UserOut.model_validate(current_user)
