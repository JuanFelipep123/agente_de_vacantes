import re
import sqlite3
import yaml
from pathlib import Path
from typing import Dict, List, Any
from collections import Counter


class MarketInsightsAnalyzer:
    """
    Analizador del mercado laboral para Ingenieros de Sistemas y Desarrolladores.
    Revisa las vacantes tech recolectadas, detecta patrones comunes y brechas
    frente al CV actual, y genera un plan de estudio con temas específicos.
    """

    CATALOGO_TECH = [
        "python", "javascript", "typescript", "java", "c#", ".net", "php", "go",
        "sql", "postgresql", "mysql", "mongodb", "oracle", "redis",
        "docker", "kubernetes", "aws", "azure", "gcp", "linux", "terraform",
        "react", "angular", "vue", "node", "django", "fastapi", "flask", "spring boot",
        "git", "ci/cd", "rest", "graphql", "devops", "testing", "pytest",
        "power bi", "tableau", "seguridad", "redes", "langchain", "llm", "machine learning"
    ]

    MAPA_TEMAS = {
        "Pruebas de Software (Testing)": {
            "keywords": ["testing", "test", "pruebas unitarias", "unit tests", "pytest", "qa", "tdd", "cobertura", "automatización"],
            "temas_especificos": [
                "Pruebas unitarias en Python con Pytest (asserts, fixtures y parametrización)",
                "Pruebas de integración de APIs (TestClient en FastAPI/Flask) y uso de Mocks",
                "Cobertura de código (pytest-cov) e integración de tests en GitHub Actions"
            ]
        },
        "DevOps, Contenedores & Cloud": {
            "keywords": ["docker", "contenedor", "kubernetes", "aws", "azure", "gcp", "cloud", "linux", "ci/cd", "terraform", "github actions", "deploy"],
            "temas_especificos": [
                "AWS práctico para Backend: IAM Roles, EC2 + Security Groups, S3 (Pre-signed URLs) y RDS",
                "Orquestación de contenedores: Docker Compose avanzado y fundamentos de Kubernetes (Pods, Deployments, Services)",
                "Infraestructura como código (Terraform básico) y pipelines CI/CD en GitHub Actions"
            ]
        },
        "Arquitectura Backend & APIs": {
            "keywords": ["api", "apis", "rest", "restful", "fastapi", "flask", "django", "node", "express", "nestjs", "backend", "microservicios", "graphql", "redis"],
            "temas_especificos": [
                "Caché y colas asíncronas con Redis / Celery / SQS para tareas pesadas y llamadas a LLMs",
                "Seguridad en APIs (JWT, OAuth2, rate limiting, CORS, manejo global de errores)",
                "Arquitectura limpia y desacoplada en Python (FastAPI / Django REST Framework)"
            ]
        },
        "Bases de Datos & SQL": {
            "keywords": ["sql", "mysql", "postgresql", "postgres", "oracle", "sql server", "mongodb", "consultas sql", "modelado", "bases de datos", "relacional"],
            "temas_especificos": [
                "SQL intermedio/avanzado: JOINs múltiples, Window Functions, CTEs, GROUP BY / HAVING",
                "Optimización de consultas: EXPLAIN ANALYZE, índices compuestos y transacciones ACID",
                "Migraciones y manejo avanzado de ORMs (SQLAlchemy / Alembic / Prisma)"
            ]
        },
        "Inteligencia Artificial & Datos": {
            "keywords": ["ia", "ai", "llm", "langchain", "machine learning", "ml", "datos", "data", "power bi", "tableau", "rag", "embeddings"],
            "temas_especificos": [
                "Sistemas RAG en producción (embeddings, bases vectoriales como pgvector y evaluación de respuestas)",
                "Function Calling / Tool Use estructurado con salidas JSON validadas por Pydantic",
                "Evaluación y observabilidad de agentes de IA (control de alucinaciones, latencia y costos)"
            ]
        },
        "Frontend & Web Moderno": {
            "keywords": ["javascript", "typescript", "react", "angular", "vue", "html", "css", "tailwind", "frontend"],
            "temas_especificos": [
                "TypeScript estricto compartido entre backend y frontend (tipos, genéricos e interfaces)",
                "Manejo de estado y consumo optimizado de APIs en React (React Query / hooks personalizados)"
            ]
        }
    }

    def __init__(self, db_path: Path, perfil_path: Path):
        self.db_path = db_path
        self.perfil_path = perfil_path
        with open(perfil_path, "r", encoding="utf-8") as f:
            self.perfil = yaml.safe_load(f)
        nucleo = [s.lower() for s in self.perfil.get("stack_nucleo", [])]
        actual = [s.lower() for s in self.perfil.get("stack_actual", [])]
        self.stack_cv = set(nucleo + actual)

    def _conectar(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _contiene(self, texto: str, palabra: str) -> bool:
        return bool(re.search(r'(?<!\w)' + re.escape(palabra) + r'(?!\w)', texto, re.IGNORECASE))

    def generar_diagnostico(self) -> Dict[str, Any]:
        """
        Analiza las vacantes de tecnología/sistemas guardadas en la BD,
        cruza contra el CV y devuelve tendencias + brechas reales.
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT titulo, empresa, razones_match, habilidades_faltantes, IFNULL(descripcion, '')
                FROM vacantes
                WHERE LOWER(titulo) LIKE '%sistemas%'
                   OR LOWER(titulo) LIKE '%software%'
                   OR LOWER(titulo) LIKE '%developer%'
                   OR LOWER(titulo) LIKE '%desarrollador%'
                   OR LOWER(titulo) LIKE '%programador%'
                   OR LOWER(titulo) LIKE '%engineer%'
                   OR LOWER(titulo) LIKE '%backend%'
                   OR LOWER(titulo) LIKE '%frontend%'
                   OR LOWER(titulo) LIKE '%fullstack%'
                   OR LOWER(titulo) LIKE '%datos%'
                   OR LOWER(titulo) LIKE '%data%'
                   OR LOWER(titulo) LIKE '%python%'
                   OR fuente IN ('getonbrd', 'remoteok')
            """)
            filas = cursor.fetchall()

        total_vacantes = len(filas)
        if total_vacantes == 0:
            return {"total_analizadas": 0}

        conteo_categorias = Counter()
        tech_mercado = Counter()
        brechas_cv = Counter()

        for titulo, empresa, razones, faltantes, descripcion in filas:
            texto = f"{titulo} {razones} {faltantes} {descripcion}".lower()

            for categoria, data in self.MAPA_TEMAS.items():
                if any(self._contiene(texto, kw) for kw in data["keywords"]):
                    conteo_categorias[categoria] += 1

            for tech in self.CATALOGO_TECH:
                if self._contiene(texto, tech):
                    tech_mercado[tech] += 1
                    if tech not in self.stack_cv:
                        brechas_cv[tech] += 1

        ranking_categorias = []
        for cat, count in conteo_categorias.most_common():
            pct = round((count / total_vacantes) * 100, 1)
            ranking_categorias.append({
                "categoria": cat,
                "conteo": count,
                "porcentaje": pct,
                "temas_especificos": self.MAPA_TEMAS[cat]["temas_especificos"]
            })

        temas_prioritarios = [
            {
                "area": item["categoria"],
                "porcentaje_demanda": item["porcentaje"],
                "temas": item["temas_especificos"]
            }
            for item in ranking_categorias[:3]
        ]

        return {
            "total_analizadas": total_vacantes,
            "ranking_categorias": ranking_categorias,
            "temas_prioritarios": temas_prioritarios,
            "top_tech_comunes": tech_mercado.most_common(6),
            "top_brechas": brechas_cv.most_common(5),
        }

    def generar_reporte_telegram(self, diagnostico: Dict[str, Any]) -> str:
        total = diagnostico.get("total_analizadas", 0)
        if total == 0:
            return "ℹ️ Aún no hay suficientes ofertas de sistemas registradas para generar el reporte."

        lineas = [
            "🎓 <b>REPORTE DE ESTUDIO (CADA 4 DÍAS)</b>",
            f"<i>Análisis de <b>{total} ofertas tech/sistemas</b> acumuladas</i>\n",
            "📌 <b>ÁREAS MÁS COMUNES EN LAS VACANTES:</b>"
        ]

        for item in diagnostico["ranking_categorias"][:4]:
            barra = "🟩" * max(1, int(item["porcentaje"] / 20))
            lineas.append(f"• <b>{item['categoria']}:</b> {barra} <i>{item['porcentaje']}%</i>")

        top_brechas = diagnostico.get("top_brechas", [])
        if top_brechas:
            lineas.append("\n🚧 <b>LO MÁS PEDIDO QUE AÚN NO ESTÁ EN TU CV:</b>")
            for tech, freq in top_brechas:
                lineas.append(f"• <code>{tech.upper()}</code> — apareció en {freq} ofertas")

        lineas.append("\n🎯 <b>TEMAS ESPECÍFICOS PARA ESTUDIAR ESTOS 4 DÍAS:</b>\n")
        for idx, item in enumerate(diagnostico["temas_prioritarios"][:3], 1):
            lineas.append(f"<b>{idx}. {item['area']}</b> ({item['porcentaje_demanda']}%)")
            for t in item["temas"][:2]:
                lineas.append(f"   👉 <i>{t}</i>")
            lineas.append("")

        if top_brechas:
            brecha_1 = top_brechas[0][0].upper()
            lineas.append(f"💡 <b>Foco sugerido:</b> dedica estos 4 días a un mini ejercicio práctico de <b>{brecha_1}</b> para cerrar la brecha #1 frente a tu CV.")

        return "\n".join(lineas)
