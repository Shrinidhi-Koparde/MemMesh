"""Health check endpoint verifying live database connectivity."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import check_db_connectivity, get_db

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    """Return service and database connectivity status without leaking secrets."""
    try:
        db_ok = check_db_connectivity(db)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "database": "unreachable"},
        )
    if not db_ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "database": "failed"},
        )
    return {
        "status": "healthy",
        "service": "MemoryMesh",
        "database": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
