import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.database import get_db_connection


# Configuración de JWT

SECRET_KEY = "votasena_secreto_super_seguro_2026"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 12

router = APIRouter(prefix="/auth", tags=["auth"])
security = HTTPBearer()


# --- Modelos Pydantic ---

class AuthRequest(BaseModel):
    tipo: str
    codigo: str


class UpdateCodeRequest(BaseModel):
    nuevo_codigo: str


# --- Gestión de Credenciales ---

def get_hash(rol: str) -> str | None:
    """Obtiene el hash del código correspondiente a un rol desde la BD."""
    conn = get_db_connection()

    if not conn:
        return None

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT codigo_hash
                FROM credenciales
                WHERE rol = %s
                """,
                (rol,),
            )
            row = cursor.fetchone()
            return row["codigo_hash"] if row else None
    finally:
        conn.close()


def verify_code(plain_code: str, rol: str) -> bool:
    """Verifica si un código en texto plano coincide con el hash guardado."""
    stored_hash = get_hash(rol)

    if not stored_hash:
        return False

    try:
        return bcrypt.checkpw(
            plain_code.encode("utf-8"),
            stored_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def set_voto_code(new_code: str) -> None:
    """Genera el hash y actualiza el código de votación en la base de datos."""
    new_hash = bcrypt.hashpw(
        new_code.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")

    conn = get_db_connection()

    if not conn:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo conectar con la base de datos",
        )

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO credenciales (rol, codigo_hash)
                VALUES ('voto', %s)
                ON DUPLICATE KEY UPDATE
                    codigo_hash = %s
                """,
                (new_hash, new_hash),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --- Control de Sesiones e Invalidación de Tokens ---

def get_min_iat() -> int:
    """Obtiene el timestamp mínimo de emisión válido para los tokens."""
    conn = get_db_connection()

    if not conn:
        return 0

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT valor
                FROM configuracion
                WHERE clave = 'min_iat'
                """
            )
            row = cursor.fetchone()
            return int(row["valor"]) if row and row["valor"] else 0
    finally:
        conn.close()


def set_min_iat(timestamp: int) -> None:
    """Guarda el timestamp actual para revocar todos los tokens emitidos previamente."""
    conn = get_db_connection()

    if not conn:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo conectar con la base de datos",
        )

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO configuracion (clave, valor)
                VALUES ('min_iat', %s)
                ON DUPLICATE KEY UPDATE
                    valor = %s
                """,
                (str(timestamp), str(timestamp)),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --- Utilidades JWT ---

def create_access_token(data: dict) -> str:
    """Crea un token JWT firmado con fecha de emisión y expiración."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)

    payload = data.copy()
    payload.update({"iat": int(now.timestamp()), "exp": expire})

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """Valida el token Bearer JWT y verifica si la sesión ha sido revocada."""
    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )

        token_iat = int(payload.get("iat", 0))
        min_iat = get_min_iat()

        if token_iat < min_iat:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión revocada",
            )

        return payload

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido",
        )


# --- Dependencias de Control de Acceso (RBAC) ---

def get_current_admin(payload: dict = Depends(verify_token)) -> dict:
    """Verifica que el usuario autenticado tenga rol de administrador."""
    if payload.get("rol") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos de administrador",
        )

    return payload


def get_current_voter(payload: dict = Depends(verify_token)) -> dict:
    """Verifica que el usuario tenga un rol con acceso de votación o administración."""
    if payload.get("rol") not in {"admin", "voto"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos para esta acción",
        )

    return payload


# --- Endpoints / Rutas API ---

@router.post("/verificar")
def verificar_codigo(req: AuthRequest):
    """Autentica a un usuario según su rol y código de acceso, devolviendo un JWT."""
    roles_permitidos = {"admin", "voto"}

    if req.tipo not in roles_permitidos:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tipo de autenticación inválido",
        )

    if not verify_code(req.codigo, req.tipo):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Código inválido",
        )

    token = create_access_token({"rol": req.tipo})

    return {"valido": True, "token": token, "rol": req.tipo}


@router.get("/codigo-voto")
def obtener_codigo_voto(admin: dict = Depends(get_current_admin)):
    """Retorna el estado del código de votación (protegido para admins)."""
    return {"codigo": "***"}


@router.put("/codigo-voto")
def actualizar_codigo_voto(
    req: UpdateCodeRequest,
    admin: dict = Depends(get_current_admin),
):
    """Actualiza el código de acceso para los votantes."""
    if not req.nuevo_codigo.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El nuevo código no puede estar vacío",
        )

    set_voto_code(req.nuevo_codigo)
    return {"mensaje": "Código de votación actualizado correctamente"}


@router.post("/revocar-sesiones")
def revocar_sesiones(voter: dict = Depends(get_current_voter)):
    """Invalida globalmente todos los tokens de sesión emitidos antes de este instante."""
    now_timestamp = int(time.time())
    set_min_iat(now_timestamp)

    return {
        "mensaje": "Todas las sesiones han sido revocadas correctamente",
        "revocado_desde": now_timestamp,
    }