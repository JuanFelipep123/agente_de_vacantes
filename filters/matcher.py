import re
import yaml
from pathlib import Path
from typing import Dict, Any, Tuple, List
from models.vacante import Vacante


class ProfileMatcher:
    # Catálogo amplio de tecnologías del mercado para detectar demanda y qué estudiar
    CATALOGO_TECH = [
        "python", "javascript", "typescript", "java", "c#", ".net", "php",
        "sql", "postgresql", "mysql", "mongodb", "oracle", "redis",
        "docker", "kubernetes", "aws", "azure", "gcp", "linux",
        "react", "angular", "vue", "node", "django", "fastapi", "flask", "spring boot",
        "git", "ci/cd", "rest", "graphql", "devops", "testing", "pytest",
        "power bi", "tableau", "excel", "seguridad", "redes", "terraform",
        "langchain", "llm", "machine learning"
    ]

    # Niveles de entrada
    KEYWORDS_ENTRY = ["practicante", "pasante", "práctica", "practica", "prácticas", "practicas",
                      "trainee", "intern", "internship", "junior", "jr", "aprendiz", "entry level"]

    # Palabras específicas de práctica / pasantía (para alerta inmediata local)
    KEYWORDS_PRACTICA = ["practicante", "pasante", "práctica", "practica", "prácticas", "practicas",
                         "aprendiz", "intern", "internship", "trainee"]

    # Área tecnológica (se evalúa en el título)
    KEYWORDS_TECH = [
        "ingeniería de sistemas", "ingenieria de sistemas", "ingeniero de sistemas",
        "sistemas", "software", "desarrollo de software", "desarrollador", "desarrolladora",
        "programador", "programación", "developer", "backend", "frontend", "fullstack", "full stack",
        "python", "tecnología", "tecnologia", "ti", "computación", "informática", "informatica",
        "datos", "data", "qa", "devops", "cloud", "aws", "inteligencia artificial", "ia", "ai",
        "machine learning", "engineer", "ingeniería de software", "ingenieria de software",
    ]

    def __init__(self, perfil_path: Path):
        with open(perfil_path, "r", encoding="utf-8") as f:
            self.perfil: Dict[str, Any] = yaml.safe_load(f)

        busqueda = self.perfil.get("busqueda", {})
        self.queries: Dict[str, List[str]] = busqueda.get("queries", {})
        self.palabras_excluir = [p.lower() for p in busqueda.get("palabras_excluir", [])]
        self.ciudades_presencial = [c.lower() for c in busqueda.get("ciudades_presencial_permitidas", ["manizales", "pereira"])]
        self.requerir_entrada = busqueda.get("requerir_nivel_entrada", True)
        self.max_anios = busqueda.get("max_anios_experiencia", 2)
        self.paises_no_validos = [p.lower() for p in busqueda.get("paises_no_validos", [])]

        self.stack_nucleo = [s.lower() for s in self.perfil.get("stack_nucleo", [])]
        self.stack_actual = [s.lower() for s in self.perfil.get("stack_actual", [])]
        self.stack_interes = [s.lower() for s in self.perfil.get("stack_interes", [])]
        self.umbral = self.perfil.get("scoring", {}).get("umbral_notificacion", 50)

    # ------------------------------------------------------------------ utilidades
    def _contiene(self, texto: str, palabra: str) -> bool:
        patron = r'(?<!\w)' + re.escape(palabra) + r'(?!\w)'
        return bool(re.search(patron, texto, re.IGNORECASE))

    def _anios_requeridos(self, texto: str) -> int:
        """Mayor número de años de experiencia exigidos en el texto (0 si no hay)."""
        mayor = 0
        for m in re.finditer(r'(\d+)\s*\+?\s*(?:años|anos|years?)\s*(?:de\s*)?(?:experiencia|experience)', texto, re.IGNORECASE):
            mayor = max(mayor, int(m.group(1)))
        return mayor

    def es_zona_permitida(self, vacante: Vacante) -> bool:
        """True si la oferta está en Manizales/Pereira (y su área inmediata)."""
        ubic = vacante.ubicacion.lower().strip()
        genericas = {"", "colombia", "latam", "no especificada"}
        if ubic not in genericas:
            return any(self._contiene(ubic, c) for c in self.ciudades_presencial)
        # Ubicación genérica: buscar la ciudad en el título o en el slug de la URL
        texto = f"{vacante.titulo} {vacante.url}".lower().replace("-", " ")
        return any(self._contiene(texto, c) for c in self.ciudades_presencial)

    def es_practica_sistemas_local(self, vacante: Vacante) -> bool:
        """
        True si es una práctica/pasantía de Ingeniería de Sistemas o afín
        de manera presencial (o híbrida) en Manizales o Pereira.
        """
        if vacante.modalidad.lower() not in ("presencial", "hibrido"):
            return False
        if not self.es_zona_permitida(vacante):
            return False

        titulo_lower = vacante.titulo.lower()
        desc_lower = vacante.descripcion.lower()

        if any(self._contiene(titulo_lower, p) for p in self.palabras_excluir):
            return False

        es_practica = any(self._contiene(titulo_lower, k) for k in self.KEYWORDS_PRACTICA)
        es_sistemas_titulo = any(self._contiene(titulo_lower, k) for k in self.KEYWORDS_TECH)
        es_sistemas_desc = any(self._contiene(desc_lower, k) for k in [
            "ingeniería de sistemas", "ingenieria de sistemas", "desarrollo de software",
            "ingeniería de software", "ingenieria de software", "programación", "programacion"
        ])
        return es_practica and (es_sistemas_titulo or es_sistemas_desc)

    # ------------------------------------------------------------------ evaluación
    def evaluar(self, vacante: Vacante) -> Tuple[bool, Vacante]:
        titulo_lower = vacante.titulo.lower()
        desc_lower = vacante.descripcion.lower()
        texto_completo = f"{titulo_lower}\n{desc_lower}\n{vacante.ubicacion.lower()}"

        # 1. Exclusión por palabras prohibidas en el título
        if any(self._contiene(titulo_lower, p) for p in self.palabras_excluir):
            return False, vacante

        # 2. Presencial solo en zonas permitidas
        if vacante.modalidad.lower() == "presencial" and not self.es_zona_permitida(vacante):
            return False, vacante

        # 2b. Híbrido/presencial ubicado en otro país (ej. híbrido en Chile) no es viable
        if vacante.modalidad.lower() != "remoto":
            ubic = vacante.ubicacion.lower()
            if any(self._contiene(ubic, p) for p in self.paises_no_validos):
                return False, vacante

        # 3. Experiencia exigida demasiado alta
        if self._anios_requeridos(texto_completo) > self.max_anios:
            return False, vacante

        # 4. Nivel de entrada obligatorio (título o descripción)
        entry_titulo = any(self._contiene(titulo_lower, k) for k in self.KEYWORDS_ENTRY)
        entry_desc = any(self._contiene(desc_lower, k) for k in self.KEYWORDS_ENTRY)
        if self.requerir_entrada and not (entry_titulo or entry_desc):
            return False, vacante

        score = 0
        razones: List[str] = []

        if entry_titulo:
            score += 35
            razones.append("Rol de práctica / junior")
        elif entry_desc:
            score += 15
            razones.append("La descripción menciona perfil junior/formativo")

        if any(self._contiene(titulo_lower, k) for k in self.KEYWORDS_TECH):
            score += 25
            razones.append("Área de Sistemas / Software")

        # Stack del CV: núcleo pesa 10, resto 4 (máximo 35)
        nucleo = [t for t in self.stack_nucleo if self._contiene(texto_completo, t)]
        otros = [t for t in self.stack_actual if self._contiene(texto_completo, t)]
        pts_stack = min(35, len(nucleo) * 10 + len(otros) * 4)
        if pts_stack:
            score += pts_stack
            razones.append(f"Coincide con tu CV: {', '.join(nucleo + otros)}")

        modalidad = vacante.modalidad.lower()
        if modalidad == "remoto":
            score += 20
            razones.append("100% remoto")
        elif modalidad == "hibrido":
            score += 10
            razones.append("Modalidad híbrida")
        else:
            razones.append(f"Presencial en tu zona ({vacante.ubicacion})")

        # Brechas: tecnologías pedidas que no tienes en el CV
        conocidas = set(self.stack_nucleo) | set(self.stack_actual)
        vacante.habilidades_faltantes = [
            t for t in self.CATALOGO_TECH
            if t not in conocidas and self._contiene(texto_completo, t)
        ]

        # Regla de Alerta Inmediata: práctica de Sistemas/Tech presencial en Manizales o Pereira
        if self.es_practica_sistemas_local(vacante):
            vacante.alerta_inmediata = True
            razones.insert(0, "🚨 Alerta directa: Práctica de Sistemas/Software en Manizales/Pereira")
            vacante.match_score = max(min(100, score), 90)
            vacante.razones_match = razones
            return True, vacante

        vacante.alerta_inmediata = False
        vacante.match_score = min(100, score)
        vacante.razones_match = razones
        return vacante.match_score >= self.umbral, vacante
