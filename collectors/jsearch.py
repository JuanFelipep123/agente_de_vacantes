import os
import requests
from typing import List, Optional
from datetime import datetime
from collectors.base import BaseCollector
from models.vacante import Vacante


class JSearchCollector(BaseCollector):
    """
    Recolector basado en JSearch (RapidAPI / Google for Jobs).
    Indexa ofertas de LinkedIn, Indeed, Glassdoor, Magneto y páginas de carreras de empresas.
    """

    BASE_URL = "https://jsearch.p.rapidapi.com/search-v2"
    API_HOST = "jsearch.p.rapidapi.com"

    def __init__(self, api_key: Optional[str] = None):
        super().__init__(nombre="jsearch")
        self.api_key = api_key or os.getenv("RAPIDAPI_KEY", "").strip()

    def esta_configurado(self) -> bool:
        return bool(self.api_key and self.api_key != "tu_rapidapi_key_aqui")

    def _detectar_modalidad(self, item: dict) -> str:
        if item.get("job_is_remote") is True:
            return "remoto"
        texto = f"{item.get('job_title', '')} {item.get('job_description', '')[:600]}".lower()
        if any(w in texto for w in ["100% remoto", "remoto", "teletrabajo", "fully remote", "work from home"]):
            return "remoto"
        if any(w in texto for w in ["híbrido", "hibrido", "hybrid", "alternancia", "semi-presencial"]):
            return "hibrido"
        return "presencial"

    def _parsear_item(self, item: dict) -> Optional[Vacante]:
        job_id = str(item.get("job_id") or "").strip()
        titulo = (item.get("job_title") or "").strip()
        if not job_id or not titulo:
            return None

        empresa = (item.get("employer_name") or "Empresa").strip()
        publisher = (item.get("job_publisher") or "JSearch").strip()
        url = (item.get("job_apply_link") or item.get("job_google_link") or "").strip()
        if not url:
            return None

        modalidad = self._detectar_modalidad(item)
        partes_ubic = [p for p in [item.get("job_city"), item.get("job_state"), item.get("job_country")] if p]
        if partes_ubic:
            ubicacion = ", ".join(partes_ubic)
        elif item.get("job_location"):
            ubicacion = str(item.get("job_location")).split("•")[0].strip()
        else:
            ubicacion = "Remoto" if modalidad == "remoto" else "Colombia"

        fecha_pub = datetime.now()
        fecha_raw = item.get("job_posted_at_datetime_utc")
        if fecha_raw:
            try:
                fecha_pub = datetime.fromisoformat(fecha_raw.replace("Z", "+00:00"))
            except Exception:
                pass

        descripcion = (item.get("job_description") or "").strip()

        return Vacante(
            id_origen=f"js_{job_id[:24]}",
            fuente=f"{publisher} (JSearch)",
            titulo=titulo,
            empresa=empresa,
            url=url,
            descripcion=descripcion,
            modalidad=modalidad,
            ubicacion=ubicacion,
            fecha_publicacion=fecha_pub,
        )

    def recolectar(self, queries: List[str], date_posted: str = "week") -> List[Vacante]:
        if not self.esta_configurado():
            print("[i] JSearch (RapidAPI) no configurado todavía: agrega RAPIDAPI_KEY en .env o GitHub Secrets.")
            return []

        headers = {
            "X-RapidAPI-Key": self.api_key,
            "X-RapidAPI-Host": self.API_HOST,
        }

        vacantes: List[Vacante] = []
        vistos_ids = set()

        for query in queries:
            params = {
                "query": query,
                "num_pages": "1",
                "country": "co",
                "language": "es",
                "date_posted": date_posted,
            }
            try:
                res = requests.get(self.BASE_URL, headers=headers, params=params, timeout=15)
                if res.status_code == 429:
                    print("[!] Cuota mensual de JSearch (RapidAPI) alcanzada. Se detienen más consultas.")
                    break
                if res.status_code in (401, 403):
                    print(f"[!] Error de autenticación en JSearch ({res.status_code}): verifica RAPIDAPI_KEY y que estés suscrito al plan Basic (Free).")
                    break
                if res.status_code != 200:
                    print(f"[!] JSearch respondió {res.status_code} para '{query}'.")
                    continue

                raw_data = res.json().get("data")
                if isinstance(raw_data, dict):
                    datos = raw_data.get("jobs") or []
                elif isinstance(raw_data, list):
                    datos = raw_data
                else:
                    datos = []
                for item in datos:
                    vacante = self._parsear_item(item)
                    if vacante and vacante.id_origen not in vistos_ids:
                        vistos_ids.add(vacante.id_origen)
                        vacantes.append(vacante)
            except Exception as e:
                print(f"[!] Error consultando JSearch con '{query}': {e}")

        return vacantes
