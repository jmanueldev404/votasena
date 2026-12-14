# MÓDULO: Generación y Exportación de Reportes (Excel & PDF)

import io

import pymysql

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.core.database import get_db_connection
from app.api.v1.auth import get_current_admin


# Configuración del router

router = APIRouter(
    prefix="/exportar",
    tags=["exportar"]
)


# --- Consulta de Resultados Consolidados ---

def obtener_resultados_completos(jornada: str = None):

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
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:

            if jornada and jornada != "Todas":
                # Obtener resultados de una jornada específica
                cursor.execute(
                    """
                    SELECT
                        c.nombre,
                        c.numero_tarjeton,
                        c.jornada,
                        COUNT(v.id) AS total_votos
                    FROM candidatos c
                    LEFT JOIN votos v
                        ON c.id = v.candidato_id
                    WHERE c.jornada = %s
                    GROUP BY
                        c.id,
                        c.nombre,
                        c.numero_tarjeton,
                        c.jornada
                    ORDER BY
                        c.jornada,
                        total_votos DESC
                    """,
                    (jornada,)
                )

            else:
                # Obtener resultados de todas las jornadas
                cursor.execute(
                    """
                    SELECT
                        c.nombre,
                        c.numero_tarjeton,
                        c.jornada,
                        COUNT(v.id) AS total_votos
                    FROM candidatos c
                    LEFT JOIN votos v
                        ON c.id = v.candidato_id
                    GROUP BY
                        c.id,
                        c.nombre,
                        c.numero_tarjeton,
                        c.jornada
                    ORDER BY
                        c.jornada,
                        total_votos DESC
                    """
                )

            # Obtener resultados
            return cursor.fetchall()

    finally:
        # Cerrar conexión
        if conn:
            conn.close()


# --- Exportación a Excel ---

@router.get("/excel")
def exportar_excel(
    jornada: str = None,
    admin: dict = Depends(get_current_admin)
):

    # Importar dependencia únicamente cuando se utiliza
    try:
        from openpyxl import Workbook

    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="openpyxl no está instalado"
        )

    # Obtener resultados
    resultados = obtener_resultados_completos(jornada)

    # Crear libro de Excel
    wb = Workbook()
    ws = wb.active

    # Definir nombre de la hoja
    ws.title = (
        f"Resultados {jornada}"
        if jornada and jornada != "Todas"
        else "Resultados Oficiales"
    )

    # Encabezados
    ws.append([
        "Candidato",
        "Nº Tarjetón",
        "Jornada",
        "Votos Obtenidos"
    ])

    # Agregar resultados
    for resultado in resultados:
        ws.append([
            resultado["nombre"],
            resultado["numero_tarjeton"],
            resultado["jornada"],
            resultado["total_votos"]
        ])

    # Ajustar ancho de columnas
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 15
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 20

    # Preparar archivo en memoria
    output = io.BytesIO()

    wb.save(output)
    output.seek(0)

    # Descargar archivo
    return StreamingResponse(
        output,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": (
                "attachment; "
                "filename=Resultados_VotaSena.xlsx"
            )
        }
    )


# --- Exportación a PDF ---

@router.get("/pdf")
def exportar_pdf(
    jornada: str = None,
    admin: dict = Depends(get_current_admin)
):

    # Importar dependencia únicamente cuando se utiliza
    try:
        from fpdf import FPDF

    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="fpdf2 no está instalado"
        )

    # Obtener resultados
    resultados = obtener_resultados_completos(jornada)

    # Crear documento PDF
    pdf = FPDF()
    pdf.add_page()

    # Paleta institucional
    verde_sena = (57, 169, 0)
    gris_oscuro = (50, 50, 50)

    # --- Encabezado ---

    # Franja superior
    pdf.set_fill_color(*verde_sena)
    pdf.rect(0, 0, 210, 15, "F")

    # Título principal
    pdf.set_y(25)
    pdf.set_font("Arial", style="B", size=18)
    pdf.set_text_color(*verde_sena)

    pdf.cell(
        0,
        10,
        "SENA - SISTEMA INTEGRADO DE ELECCIONES",
        align="C",
        ln=True
    )

    # Subtítulo
    pdf.set_font("Arial", size=12)
    pdf.set_text_color(100, 100, 100)

    titulo_jornada = (
        f"Jornada: {jornada}"
        if jornada and jornada != "Todas"
        else "Consolidado General"
    )

    pdf.cell(
        0,
        10,
        f"Reporte Oficial de Resultados | {titulo_jornada}",
        align="C",
        ln=True
    )

    pdf.ln(10)

    # --- Cabecera de Tabla ---

    pdf.set_font("Arial", style="B", size=11)
    pdf.set_fill_color(240, 240, 240)
    pdf.set_text_color(*gris_oscuro)
    pdf.set_draw_color(200, 200, 200)

    anchos = [80, 25, 40, 40]

    encabezados = [
        "Candidato",
        "No.",
        "Jornada",
        "Total Votos"
    ]

    for ancho, encabezado in zip(anchos, encabezados):
        pdf.cell(
            ancho,
            12,
            encabezado,
            border=1,
            fill=True,
            align="C"
        )

    pdf.ln()

    # --- Filas de Resultados ---

    pdf.set_font("Arial", size=10)
    pdf.set_fill_color(250, 250, 250)
    pdf.set_text_color(*gris_oscuro)

    alternar_fila = False

    for resultado in resultados:

        # Preparar datos
        nombre = (
            str(resultado["nombre"])
            .encode("latin-1", "replace")
            .decode("latin-1")
        )

        jornada_txt = (
            str(resultado["jornada"])
            .encode("latin-1", "replace")
            .decode("latin-1")
        )

        numero = str(resultado["numero_tarjeton"])
        votos = str(resultado["total_votos"])

        # Nombre del candidato
        pdf.cell(
            anchos[0],
            12,
            f"  {nombre}",
            border=1,
            fill=alternar_fila,
            align="L"
        )

        # Número de tarjetón
        pdf.cell(
            anchos[1],
            12,
            numero,
            border=1,
            fill=alternar_fila,
            align="C"
        )

        # Jornada
        pdf.cell(
            anchos[2],
            12,
            jornada_txt,
            border=1,
            fill=alternar_fila,
            align="C"
        )

        # Total de votos
        pdf.set_font("Arial", style="B", size=11)
        pdf.set_text_color(*verde_sena)

        pdf.cell(
            anchos[3],
            12,
            votos,
            border=1,
            fill=alternar_fila,
            align="C"
        )

        # Restaurar formato
        pdf.set_font("Arial", size=10)
        pdf.set_text_color(*gris_oscuro)

        alternar_fila = not alternar_fila

        pdf.ln()

    # --- Pie del Documento ---

    pdf.ln(15)

    pdf.set_font("Arial", style="I", size=9)
    pdf.set_text_color(150, 150, 150)

    pdf.cell(
        0,
        5,
        "Generado automáticamente por el Sistema de Votación VotaSena.",
        align="C"
    )

    # Convertir PDF a memoria
    output = io.BytesIO(bytes(pdf.output()))
    output.seek(0)

    # Descargar archivo PDF
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                "attachment; "
                "filename=Resultados_VotaSena.pdf"
            )
        }
    )