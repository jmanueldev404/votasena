# MÓDULO: Consolidación y Cálculo de Resultados Electorales

from fastapi import APIRouter, Depends, HTTPException

from app.core.database import get_db_connection
from app.api.v1.auth import get_current_admin


# Configuración del router

router = APIRouter(
    prefix="/resultados",
    tags=["resultados"]
)


# --- Consulta y Cálculo de Resultados ---

@router.get("/")
def get_resultados(
    jornada: str = None,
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

        # Ejecutar consulta de resultados
        with conn.cursor() as cursor:

            if jornada and jornada != "Todas":
                # Obtener resultados de una jornada específica
                query = """
                    SELECT
                        c.id,
                        c.nombre,
                        c.color,
                        c.imagen_url,
                        c.numero_tarjeton,
                        c.jornada,
                        COUNT(v.id) AS votos
                    FROM candidatos c
                    LEFT JOIN votos v
                        ON c.id = v.candidato_id
                    WHERE c.jornada = %s
                    GROUP BY
                        c.id,
                        c.nombre,
                        c.color,
                        c.imagen_url,
                        c.numero_tarjeton,
                        c.jornada
                    ORDER BY votos DESC
                """

                cursor.execute(
                    query,
                    (jornada,)
                )

            else:
                # Obtener resultados de todas las jornadas
                query = """
                    SELECT
                        c.id,
                        c.nombre,
                        c.color,
                        c.imagen_url,
                        c.numero_tarjeton,
                        c.jornada,
                        COUNT(v.id) AS votos
                    FROM candidatos c
                    LEFT JOIN votos v
                        ON c.id = v.candidato_id
                    GROUP BY
                        c.id,
                        c.nombre,
                        c.color,
                        c.imagen_url,
                        c.numero_tarjeton,
                        c.jornada
                    ORDER BY votos DESC
                """

                cursor.execute(query)

            # Obtener resultados
            resultados = cursor.fetchall()

        # Calcular total de votos
        total_votos = sum(
            resultado["votos"]
            for resultado in resultados
        )

        # Calcular porcentajes y formatear tarjetones
        for resultado in resultados:

            # Calcular porcentaje de votos
            resultado["porcentaje"] = (
                round(
                    (resultado["votos"] / total_votos) * 100,
                    1
                )
                if total_votos > 0
                else 0.0
            )

            # Formatear número de tarjetón con dos dígitos
            resultado["tarjeton_formateado"] = (
                str(resultado["numero_tarjeton"]).zfill(2)
            )

        # Retornar resultados consolidados
        return {
            "total_votos": total_votos,
            "resultados": resultados
        }

    finally:
        # Cerrar conexión
        if conn:
            conn.close()