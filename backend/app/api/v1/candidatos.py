# MÓDULO: Gestión y Consulta de Candidatos

from typing import List

import pymysql

from fastapi import APIRouter, HTTPException

from app.core.database import get_db_connection
from app.models import schemas


# Configuración del router

router = APIRouter(
    prefix="/candidatos",
    tags=["candidatos"]
)


# --- Endpoints ---

@router.get("/", response_model=List[schemas.Candidato])
def obtener_candidatos(jornada: str = None):

    conn = None

    try:
        # Obtener conexión con la base de datos
        conn = get_db_connection()

        if not conn:
            raise HTTPException(
                status_code=500,
                detail="Error de conexión a la base de datos"
            )

        # Ejecutar consulta
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:

            if jornada:
                # Consultar candidatos de una jornada específica
                cursor.execute(
                    """
                    SELECT *
                    FROM candidatos
                    WHERE jornada = %s
                    """,
                    (jornada,)
                )
            else:
                # Consultar todos los candidatos
                cursor.execute(
                    """
                    SELECT *
                    FROM candidatos
                    """
                )

            # Obtener resultados
            candidatos = cursor.fetchall()

            return candidatos

    finally:
        # Cerrar conexión
        if conn:
            conn.close()