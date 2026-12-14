# MÓDULO: Registro y Procesamiento de Votos

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.database import get_db_connection
from app.models.schemas import VotoCreate
from app.api.v1.auth import get_current_voter


# Configuración del router

router = APIRouter(
    prefix="/votar",
    tags=["votos"]
)


# --- Registro de Voto ---

@router.post("/", status_code=status.HTTP_201_CREATED)
def registrar_voto(
    voto: VotoCreate,
    voter: dict = Depends(get_current_voter)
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

        with conn.cursor() as cursor:

            # Verificar que el candidato exista
            cursor.execute(
                """
                SELECT id, jornada
                FROM candidatos
                WHERE id = %s
                """,
                (voto.candidato_id,)
            )

            candidato = cursor.fetchone()

            if not candidato:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Candidato no encontrado"
                )

            # Registrar el voto asociado a la jornada del candidato
            cursor.execute(
                """
                INSERT INTO votos (
                    candidato_id,
                    jornada
                )
                VALUES (%s, %s)
                """,
                (
                    voto.candidato_id,
                    candidato["jornada"]
                )
            )

        # Confirmar transacción
        conn.commit()

        return {
            "mensaje": "Voto registrado correctamente"
        }

    except HTTPException:
        # Mantener los errores HTTP controlados
        if conn:
            conn.rollback()
        raise

    except Exception:
        # Revertir cambios ante cualquier error
        if conn:
            conn.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error al registrar el voto"
        )

    finally:
        # Cerrar conexión
        if conn:
            conn.close()