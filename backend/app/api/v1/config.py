# MÓDULO: Configuración Dinámica del Sistema (Live Update)

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.v1.auth import get_current_admin
from app.core.database import get_db_connection


# Configuración del router

router = APIRouter(
    prefix="/config",
    tags=["configuracion"]
)


# Modelos de solicitud

class ConfigUpdateRequest(BaseModel):
    valor: str


# --- Endpoints ---

@router.get("/live-update")
def get_live_update():

    conn = None

    try:
        # Obtener conexión con la base de datos
        conn = get_db_connection()

        if not conn:
            raise HTTPException(
                status_code=500,
                detail="Error de conexión a la base de datos"
            )

        # Consultar configuración actual
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT valor
                FROM configuracion
                WHERE clave = 'live_update'
                """
            )

            result = cursor.fetchone()

            # Si no existe configuración, Live Update queda activo
            live_update = (
                result["valor"].lower() == "true"
                if result
                else True
            )

            return {"live_update": live_update}

    finally:
        # Cerrar conexión
        if conn:
            conn.close()


@router.put("/live-update")
def set_live_update(
    req: ConfigUpdateRequest,
    admin: dict = Depends(get_current_admin)
):

    conn = None

    try:
        # Obtener conexión con la base de datos
        conn = get_db_connection()

        if not conn:
            raise HTTPException(
                status_code=500,
                detail="Error de conexión a la base de datos"
            )

        # Validar valor recibido
        valor = req.valor.lower()

        if valor not in {"true", "false"}:
            raise HTTPException(
                status_code=400,
                detail="El valor debe ser 'true' o 'false'"
            )

        # Actualizar configuración
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE configuracion
                SET valor = %s
                WHERE clave = 'live_update'
                """,
                (valor,)
            )

        # Confirmar cambios
        conn.commit()

        return {
            "mensaje": "Estado de Live Update actualizado correctamente",
            "live_update": valor == "true"
        }

    except HTTPException:
        # Mantener errores HTTP controlados
        raise

    except Exception:
        # Revertir cambios ante cualquier error
        if conn:
            conn.rollback()

        raise HTTPException(
            status_code=500,
            detail="Error al actualizar la configuración"
        )

    finally:
        # Cerrar conexión
        if conn:
            conn.close()