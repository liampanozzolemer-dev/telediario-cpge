import urllib.request
import urllib.error
import base64
import json
import re
import html
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

# Clé API Gemini (récupérée de manière sécurisée depuis les variables d'environnement / GitHub Secrets)
API_KEY = os.environ.get("GEMINI_API_KEY", "")

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MONTHS_DIR = os.path.join(DATA_DIR, "months")
OUTPUT_FILE = os.path.join(DATA_DIR, "telediarios.json")
OUTPUT_JS_FILE = os.path.join(DATA_DIR, "telediarios.js")
RECENT_FILE = os.path.join(DATA_DIR, "recent.json")
INDEX_FILE = os.path.join(DATA_DIR, "index.json")
CLASS_STATE_FILE = os.path.join(DATA_DIR, "class_state.json")
CLASS_STATE_JS_FILE = os.path.join(DATA_DIR, "class_state.js")
MONTHLY_PACK_LATEST_FILE = os.path.join(DATA_DIR, "monthly_pack_latest.json")
MONTHLY_PACK_LATEST_JS_FILE = os.path.join(DATA_DIR, "monthly_pack_latest.js")
MONTHLY_PACKS_ARCHIVE_FILE = os.path.join(DATA_DIR, "monthly_packs.json")

PARIS_TZ = ZoneInfo("Europe/Paris")
FIRST_AUTO_MONTHLY_PACK = "2026-12"  # 1er bilan auto généré dès le 1er janvier 2027 (bilan décembre 2026)
MAX_STREAK_FREEZES = 3
FREEZE_SYSTEM_START_DATE = "2026-12-15"  # Les gels ne consomment jamais de jours antérieurs à la mise en place
INITIAL_FREEZE_GIFT_TS = 1797330000      # Repère 15/12/2026 pour le gel offert à toute la classe

FRENCH_MONTH_NAMES = {
    1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
    5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre",
}

# Éléments déjà offerts dans le Cadeau de Noël (exclus automatiquement du bilan de décembre 2026 pour éviter toute redite)
CHRISTMAS_PACK_EXCLUDED_TEXTS = {
    "Carles Puigdemont regresa a Cataluña tras nueve años de estancia en Waterloo, Bélgica, acogiéndose a la ley de amnistía. Su retorno marca un hito en la política nacional, culminando con un recibimiento institucional en el Parlament tras haber huido para evitar el juicio por el 'procés'.",
    "La Junta Electoral Central ha ratificado los resultados de las elecciones en Melilla, rechazando las peticiones de repetición de los comicios presentadas por el PP y Vox. El organismo arbitral asegura que no existen indicios de irregularidades que alteren la victoria del PSOE en la ciudad autónoma, aunque la oposición ya ha anunciado que recurrirá a los tribunales.",
    "En España, el Partido Popular y Vox avanzan en sus negociaciones para alcanzar un acuerdo de gobierno, centrando sus prioridades en la derogación de la Ley de Memoria Democrática y la Ley de Amnistía. Mientras tanto, la Junta Electoral Central analiza las impugnaciones presentadas por el voto exterior y los resultados en Melilla.",
    "Pedro Sánchez y Alberto Núñez Feijóo iniciarán el próximo lunes las reuniones para el traspaso de poderes, en un contexto donde el líder del PP busca conformar una mayoría suficiente para la investidura.",
    "El líder del PP, Alberto Núñez Feijóo, ha remitido al Gobierno en funciones un pliego de 93 exigencias para la transición de poderes, una iniciativa que Moncloa ha desestimado apelando al marco legal vigente.",
    "El PSOE ha culminado su Comité Federal con la elección unánime de una gestora presidida por Francina Armengol, marcando una nueva etapa de reorganización interna tras la reciente crisis política.",
    "La Audiencia Nacional ha dictado medidas cautelares que suspenden temporalmente la extinción de la Fundación Francisco Franco y la retirada de una estatua del dictador en Tenerife, frenando de momento la aplicación de la Ley de Memoria Democrática.",
    "La Real Academia Española vive un hito histórico con la elección de Inés Fernández-Ordóñez como su primera directora tras tres siglos de existencia, superando en la votación a Juan Luis Cebrián.",
    "En el ámbito europeo, Bruselas ha aplazado el Consejo Europeo para la aprobación de los presupuestos comunitarios a petición de Pedro Sánchez, permitiendo que el próximo presidente del Gobierno represente a España en dicha reunión.",
    "La Unión Europea acelera los trámites para la creación del euro digital, buscando reducir la dependencia financiera de las infraestructuras de pago estadounidenses.",
    "La ultraderecha alemana (AfD) ha logrado un hito histórico al alcanzar el gobierno en la región de Sajonia-Anhalt, marcando un precedente inédito desde la Segunda Guerra Mundial.",
    "En el ámbito internacional, destaca el anuncio de Donald Trump sobre un alto el fuego navideño en Ucrania acordado con Vladímir Putin.",
    "Gadi Eisenkot asume la jefatura del Gobierno en Israel, poniendo fin a casi dos décadas de mandato de Benjamín Netanyahu al frente de una coalición heterogénea de seis partidos.",
    "El Gobierno español ha solicitado a Bruselas un aplazamiento en la decisión sobre las sanciones a dirigentes venezolanos para esperar a la formación del nuevo ejecutivo, provocando duras críticas de la oposición.",
}

CHRISTMAS_PACK_EXCLUDED_TERMS = {
    "tumbar una ley", "impugnar", "la hoja de ruta", "una gestora",
    "el traspaso de poderes", "medidas cautelares", "el voto exterior",
    "al frente de", "velar por", "actuar con contundencia",
    "pasar a disposición judicial", "poner en evidencia", "a la deriva",
    "los aranceles", "salir adelante",
}

RECENT_EPISODES_LIMIT = 15
CLASS_SYNC_TOPIC = "telediario_cpge_2026_class_tracker_v1"
MAX_APPLIED_OP_IDS = 2500

DEFAULT_CLASS_ROSTER = [
    "Ambre",
    "Cédric",
    "Gabriel",
    "Ines",
    "Liam",
    "Marylou",
    "Mme Madrid",
    "Nicolas",
    "Paul",
    "Valentin",
]

# Modèles Gemini officiels validés en conditions réelles (audio natif + texte/JSON)
GEMINI_MODELS = [
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
]

# Timeouts et tentatives de retry
RTVE_TIMEOUT = 20
GEMINI_TIMEOUT = 45
GEMINI_AUDIO_TIMEOUT = 120
MAX_RETRIES_PER_MODEL = 2
MIN_FALLBACK_VTT_CHARS = 1200

INVALID_SUMMARY_MARKERS = (
    "Résumé en cours de traitement",
    "Journal très récent",
    "transcription en attente",
    "Résumé non disponible"
)

# Éditions clés connues : "major" (rouge, très rare) ou "important" (bleu, modéré)
# Chaque intitulé est strictement unique.
KNOWN_IMPORTANCE = {
    "17287313": ("major", "Collision ferroviaire à Urda"),
    "17288730": ("important", "Bilan de 69 morts à Urda"),
    "17297902": ("important", "Plan de sécurité ferroviaire"),
    "17299811": ("major", "Démission d'Óscar Puente"),
    "17300630": ("important", "Carlos Cuerpo aux Transports"),
    "17301584": ("important", "Perquisitions UCO (affaire Koldo)"),
}


def http_get_text(url, timeout=RTVE_TIMEOUT, retries=3):
    """Requête HTTP GET robuste avec tentatives de relance (retry) automatiques."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/json,text/vtt,*/*"
    }
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.5 * attempt)
    raise last_err


def clean_asr_typos(text):
    """Corrige les coquilles récurrentes du sous-titrage automatique RTVE."""
    if not text:
        return ""
    replacements = {
        "crédito moneda": "criptomoneda",
        "ráipida": "rápida",
        "abatido ya récord": "ha batido ya récord",
        "bajo ceo": "bajo cero",
        "La Guarda Civil": "La Guardia Civil",
        "le confianza": "la confianza",
        "con su bajo que pueden": "con chubascos que pueden",
    }
    for wrong, right in replacements.items():
        text = text.replace(wrong, right)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_rtve_catalog(limit=40):
    """Récupère les éditions du Telediario en 4' depuis la page thématique RTVE."""
    url = "https://www.rtve.es/temas/telediario-en-4/10650/"
    try:
        page_html = http_get_text(url, timeout=RTVE_TIMEOUT, retries=3)
    except Exception as e:
        print(f"[!] Erreur de connexion à RTVE : {e}")
        return []

    configs = re.findall(r"data-config='([^']+)'", page_html)
    episodes = []
    seen_ids = set()

    for c in configs:
        try:
            raw = c.replace('&quot;', '"').replace('&#39;', "'")
            data = json.loads(raw)
            vid_id = str(data.get("id"))
            if vid_id and vid_id not in seen_ids:
                seen_ids.add(vid_id)
                title = html.unescape(data.get("title", "")).strip()
                date_str = data.get("date", {}).get("key", "")
                date_label = data.get("date", {}).get("label", "")
                duration = data.get("duration", "4 min")
                page_url = data.get("url", "")
                img_url = data.get("img", {}).get("normal", {}).get("url", "")

                hls_url = f"https://ztnr.rtve.es/ztnr/{vid_id}.m3u8"
                embed_url = f"https://www.rtve.es/drmn/embed/video/{vid_id}"

                episodes.append({
                    "id": vid_id,
                    "title": title,
                    "date": date_str,
                    "date_label": date_label,
                    "duration": duration,
                    "url": page_url,
                    "image": img_url,
                    "hls_url": hls_url,
                    "embed_url": embed_url
                })
        except Exception:
            continue

    return episodes[:limit] if limit else episodes


def extract_vtt_text(vtt_content):
    """
    Extrait fidèlement la transcription mot-à-mot depuis le contenu WebVTT de RTVE,
    en nettoyant les métadonnées de sous-titrage et en éliminant les répétitions
    de blocs consécutifs sans jamais tronquer ni paraphraser le texte parlé.
    """
    if not vtt_content:
        return ""
    normalized = vtt_content.replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    blocks = re.split(r"\n\s*\n", normalized)
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        text_lines = []
        for line in lines:
            if "-->" in line or line.startswith("WEBVTT") or line.startswith("NOTE") or line.startswith("STYLE") or line.startswith("REGION") or line.isdigit():
                continue
            cleaned = re.sub(r"<[^>]+>", "", line).strip()
            if cleaned:
                text_lines.append(cleaned)
        if text_lines:
            cue_text = " ".join(text_lines)
            if not cues or cues[-1] != cue_text:
                cues.append(cue_text)
    transcript = " ".join(cues)
    return clean_asr_typos(transcript)


def fetch_transcription_and_editorial(video_id):
    """
    Extrait la transcription officielle mot-à-mot depuis les sous-titres VTT espagnols de RTVE,
    avec le synopsis éditorial officiel en repli si le VTT n'est pas encore disponible.
    """
    vtt_text = ""
    editorial_text = ""

    sub_url = f"https://www.rtve.es/api/videos/{video_id}/subtitulos.json"
    try:
        sub_raw = http_get_text(sub_url, timeout=RTVE_TIMEOUT, retries=3)
        data = json.loads(sub_raw)
        items = data.get("page", {}).get("items", [])
        vtt_url = None
        for it in items:
            if it.get("lang") == "es":
                vtt_url = it.get("src")
                break
        if not vtt_url and items:
            vtt_url = items[0].get("src")

        if vtt_url:
            vtt_content = http_get_text(vtt_url, timeout=RTVE_TIMEOUT, retries=3)
            vtt_text = extract_vtt_text(vtt_content)
    except Exception as e:
        print(f"    [!] Avertissement VTT ({video_id}) : {e}")

    try:
        info_url = f"https://api.rtve.es/api/videos/{video_id}.json"
        info_raw = http_get_text(info_url, timeout=RTVE_TIMEOUT, retries=3)
        info_data = json.loads(info_raw)
        items = info_data.get("page", {}).get("items", [])
        if items:
            desc = items[0].get("description") or items[0].get("shortDescription") or ""
            desc = re.sub(r'</p>\s*<p[^>]*>', '\n\n', desc)
            desc = desc.replace(" -- ", ". ")
            editorial_text = re.sub(r'<[^>]+>', ' ', html.unescape(desc))
            editorial_text = re.sub(r'[ \t]+', ' ', editorial_text).strip()
    except Exception as e:
        print(f"    [!] Avertissement Synopsis RTVE ({video_id}) : {e}")

    # Priorité absolue aux sous-titres VTT (jamais le synopsis court seul comme transcription définitive)
    transcript = vtt_text if len(vtt_text) >= MIN_FALLBACK_VTT_CHARS else ""
    return transcript, vtt_text, editorial_text


def download_episode_audio_mp3(hls_url):
    """
    Extrait l'intégralité de la piste audio d'un Telediario en 4' depuis son flux HLS RTVE
    au format MP3 mono 16 kHz / 32 kbps (~900 Ko pour 4 min) via ffmpeg.
    """
    if not hls_url or not shutil.which("ffmpeg"):
        return None

    tmp_fd, tmp_path = tempfile.mkstemp(prefix="telediario_", suffix=".mp3")
    os.close(tmp_fd)
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-nostdin",
            "-loglevel", "error",
            "-user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "-i", hls_url,
            "-vn",
            "-ac", "1",
            "-ar", "16000",
            "-b:a", "32k",
            "-t", "420",
            "-f", "mp3",
            tmp_path,
        ]
        res = subprocess.run(cmd, timeout=90, capture_output=True)
        if res.returncode != 0 or not os.path.exists(tmp_path):
            err_msg = (res.stderr or b"").decode("utf-8", errors="ignore").strip()
            print(f"    [!] Avertissement extraction audio ffmpeg : {err_msg[:180]}")
            return None

        with open(tmp_path, "rb") as f:
            audio_bytes = f.read()

        # Vérification taille cohérente (entre 40 Ko et 14 Mo pour l'API inline Gemini)
        if len(audio_bytes) < 40_000 or len(audio_bytes) > 14_000_000:
            print(f"    [!] Taille audio inattendue ({len(audio_bytes)} octets), ignorée.")
            return None
        return audio_bytes
    except Exception as e:
        print(f"    [!] Avertissement téléchargement audio HLS : {e}")
        return None
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def clean_audio_transcript_output(raw_text):
    """Nettoie la sortie texte brut de Gemini sans jamais tronquer le contenu parlé."""
    if not raw_text:
        return ""
    text = raw_text.strip()
    text = re.sub(r"^```(?:text|txt|markdown)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    # Supprimer une éventuelle phrase d'introduction méta ajoutée par le modèle
    lines = text.splitlines()
    if lines and re.match(
        r"^(?:aquí tienes|esta es la transcripción|transcripción(?: completa| literal)?|voici la transcription)\b",
        lines[0].strip(),
        flags=re.IGNORECASE,
    ):
        lines = lines[1:]
    text = "\n".join(lines).strip()
    # Normaliser les sauts de paragraphes tout en gardant une lecture aérée
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def extract_gemini_response_text(data):
    """Extrait le texte utile de la réponse Gemini en ignorant les blocs internes de réflexion (thought)."""
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    visible = [p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought") and p.get("text")]
    return "".join(visible)


def transcribe_audio_with_gemini(audio_bytes, title, date, vtt_hint="", editorial_hint=""):
    """
    Transcrit mot-à-mot l'INTÉGRALITÉ de l'audio du Telediario (de 0:00 à la fin) via Gemini Audio,
    afin de combler tous les trous et coupures des sous-titres automatiques RTVE.
    """
    if not API_KEY or not audio_bytes:
        return ""

    hints_block = ""
    if editorial_hint:
        hints_block += f"\nSynopsis RTVE (UNIQUEMENT pour vérifier l'orthographe des noms propres) :\n\"\"\"{editorial_hint}\"\"\"\n"
    if vtt_hint:
        hints_block += f"\nSous-titres partiels RTVE (incomplets, UNIQUEMENT pour les noms propres) :\n\"\"\"{vtt_hint[:2500]}\"\"\"\n"

    prompt = f"""Eres un transcriptor profesional de televisión española (RTVE).
Tu ÚNICA misión es transcribir PALABRA POR PALABRA, de principio a fin (desde el segundo 0:00 hasta la última palabra pronunciada), el audio completo de este « Telediario en 4 minutos » ({title}, {date}).

REGLAS ESTRICTAS E INNEGOCIABLES :
1. Transcribe ABSOLUTAMENTE TODO lo que dicen los presentadores, reporteros y personas entrevistadas, de principio a fin.
2. NO resumas NUNCA. NO omitas ninguna noticia, ninguna declaración, ni la parte final (cultura, deportes, tiempo o despedida).
3. NO copies los huecos de los subtítulos parciales ni resumas como el synopsis: el audio es tu fuente principal y completa. Usa las referencias de abajo SOLO para escribir correctamente los nombres propios (políticos, ciudades, instituciones).
4. Pon una puntuación impecable en español (tildes, comas, puntos, ¿?, ¡!) y separa con un salto de línea en blanco cuando se cambie de noticia.
5. Devuelve ÚNICAMENTE el texto de la transcripción en español (sin comentarios introductorios, sin marcas de tiempo, sin asteriscos ni listas).
{hints_block}"""

    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    payload = {
        "contents": [{
            "parts": [
                {"inlineData": {"mimeType": "audio/mp3", "data": b64_audio}},
                {"text": prompt},
            ]
        }],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 16384,
            "responseMimeType": "text/plain",
        },
    }
    encoded_payload = json.dumps(payload).encode("utf-8")

    for model_name in GEMINI_MODELS:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={API_KEY}"
        for attempt in range(1, MAX_RETRIES_PER_MODEL + 1):
            try:
                req = urllib.request.Request(
                    endpoint,
                    data=encoded_payload,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=GEMINI_AUDIO_TIMEOUT) as res:
                    data = json.loads(res.read().decode("utf-8"))
                raw_text = extract_gemini_response_text(data)
                cleaned = clean_audio_transcript_output(raw_text)
                min_expected = max(800, int(len(vtt_hint or "") * 0.9))
                if len(cleaned) >= min_expected:
                    print(f"    - Transcription AUDIO intégrale réussie via {model_name} ({len(cleaned)} car., VTT RTVE n'avait que {len(vtt_hint or '')} car.).")
                    return cleaned
                print(f"    [!] Transcription audio trop courte via {model_name} ({len(cleaned)} car. < {min_expected}), nouvelle tentative...")
            except urllib.error.HTTPError as e:
                err_body = ""
                try:
                    err_body = e.read().decode("utf-8", errors="ignore")[:260].replace("\n", " ")
                except Exception:
                    pass
                print(f"    [!] Avertissement transcription audio [{model_name} HTTP {e.code}] : {err_body or e}")
                if e.code in (400, 404):
                    break
                time.sleep(2 * attempt)
                continue
            except Exception as e:
                print(f"    [!] Avertissement transcription audio [{model_name} tentative {attempt}/{MAX_RETRIES_PER_MODEL}] : {e}")
                time.sleep(2 * attempt)
                continue

    return ""


def parse_gemini_json(raw_text):
    """Extrait proprement le JSON même si le modèle ajoute des balises markdown."""
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)


FRENCH_ONLY_CHARS_RE = re.compile(r"[àâçèêëîïôùûüœæÀÂÇÈÊËÎÏÔÙÛŒÆ]")
FRENCH_STOPWORDS_RE = re.compile(
    r"\b(?:le|les|des|une|dans|avec|pour|est|sont|ont|qui|sur|par|aux|cette|cet|ces|chez|dont|"
    r"très|après|être|fait|mais|ainsi|afin|lors|tandis|selon|depuis|contre|entre|vers|sous|sans|"
    r"notamment|marquée|marqué|visant|envers|également|cependant|toutefois|auprès|devant)\b",
    re.IGNORECASE,
)
SPANISH_STOPWORDS_RE = re.compile(
    r"\b(?:el|los|las|del|una|unos|unas|por|para|con|como|sobre|ante|tras|según|hacia|desde|"
    r"pero|también|además|está|están|han|sido|gobierno|españa|español|española|país|mientras|"
    r"aunque|mediante|durante|hasta|donde|quien|quienes|cuya|cuyo|nuevo|nueva|nuevos|nuevas)\b",
    re.IGNORECASE,
)


def is_summary_in_spanish(summary_list):
    """
    Vérifie que chaque point clé de 'summary' est bien rédigé en ESPAGNOL (et non en français).
    Empêche définitivement les résumés en français de passer.
    """
    if not isinstance(summary_list, list) or not summary_list:
        return False

    full_text = " ".join(str(s or "") for s in summary_list)
    if len(full_text.strip()) < 30:
        return False

    # 1. Diacritiques exclusivement français (absents de l'espagnol ; 'ü' est rare en espagnol donc exclu du test strict)
    strict_fr_chars = re.findall(r"[àâçèêëîïôùûœæÀÂÇÈÊËÎÏÔÙÛŒÆ]", full_text)
    fr_words = FRENCH_STOPWORDS_RE.findall(full_text)
    es_words = SPANISH_STOPWORDS_RE.findall(full_text)

    # Si plusieurs accents exclusivement français ou plus de mots français que d'espagnols -> rejet !
    if len(strict_fr_chars) >= 3:
        return False
    if len(fr_words) >= 4 and len(fr_words) >= len(es_words):
        return False

    # Vérifier aussi point par point qu'aucun tiret individuel n'est en français
    for item in summary_list:
        txt = str(item or "")
        item_fr_chars = re.findall(r"[àâçèêëîïôùûœæÀÂÇÈÊËÎÏÔÙÛŒÆ]", txt)
        item_fr_words = FRENCH_STOPWORDS_RE.findall(txt)
        item_es_words = SPANISH_STOPWORDS_RE.findall(txt)
        if len(item_fr_chars) >= 2 and len(item_fr_words) > len(item_es_words):
            return False
        if len(item_fr_words) >= 4 and len(item_fr_words) > len(item_es_words):
            return False

    return len(es_words) >= 2


def generate_ai_analysis(transcript, editorial_text, title, date, existing_labels):
    """Génère le résumé (100 % en espagnol) et le lexique CPGE ainsi que le niveau d'importance via Gemini."""
    if not API_KEY:
        raise RuntimeError("GEMINI_API_KEY non définie dans l'environnement.")

    forbidden_labels = ", ".join(f'"{lbl}"' for lbl in sorted(existing_labels) if lbl)

    context_editorial = f"\nSynopsis éditorial RTVE (contexte complémentaire) :\n\"\"\"{editorial_text}\"\"\"\n" if editorial_text else ""

    base_prompt = f"""Eres un profesor agrégé de español en CPGE (classes préparatoires aux grandes écoles).
Analizas la transcripción íntegra palabra por palabra de esta edición del telediario de RTVE « Telediario en 4 minutos »:
- Título: {title}
- Fecha: {date}
{context_editorial}
Transcripción íntegra del telediario:
\"\"\"{transcript}\"\"\"

Tu misión es producir un recurso pedagógico de actualidad de alta calidad para estudiantes franceses de CPGE.
Genera ESTRICTAMENTE un objeto JSON válido (sin comentarios ni bloques markdown) con exactamente esta estructura:
{{
  "importance": "normal",
  "importance_label": "",
  "summary": [
    "El Gobierno español impulsa una nueva medida clave en el Congreso, generando un intenso debate político sobre sus consecuencias institucionales y económicas.",
    "En el ámbito internacional, los líderes europeos analizan las tensiones geopolíticas actuales y coordinan una respuesta común ante la crisis.",
    "En el plano social y económico, los últimos indicadores muestran una evolución significativa que impacta directamente en los ciudadanos."
  ],
  "vocabulary": [
    {{
      "term": "mot ou expression idiomatique EN ESPAGNOL présent dans le journal",
      "translation": "traduction précise EN FRANÇAIS adaptée aux concours CPGE",
      "context": "frase corta de ilustración EN ESPAÑOL extraída del telediario"
    }}
  ]
}}

REGLAS ESTRICTAS DE IDIOMA (OBLIGATORIO):
- 'summary': 3 a 4 puntos sintéticos (2 a 3 frases cada uno) REDACTADOS 100 % EN ESPAÑOL PERIODÍSTICO FORMAL. PROHIBIDO ESCRIBIR 'summary' EN FRANCÉS.
- 'vocabulary[].term' y 'vocabulary[].context': 100 % EN ESPAÑOL.
- 'vocabulary[].translation': EN FRANCÉS.
- 'importance_label': EN FRANCÉS (solo si 'importance' es "important" o "major").

Consignes de fond :
1. 'importance' :
   - Mets "normal" pour la majorité des éditions quotidiennes (environ 75% des journaux).
   - Mets "important" (affiché en bleu) uniquement si l'édition annonce pour la première fois un fait politique, économique ou géopolitique notable.
   - Mets "major" (affiché en rouge, très rare) uniquement pour un choc historique exceptionnel (catastrophe nationale, démission d'un ministre de premier plan, bascule électorale historique).
2. 'importance_label' :
   - Si 'importance' vaut "normal", laisse "".
   - Si 'importance' vaut "important" ou "major", donne un intitulé très court et sobre EN FRANÇAIS (3 à 5 mots, SANS AUCUN EMOJI, ex: "Démission d'Óscar Puente", "Collision ferroviaire à Urda").
   - Cet intitulé doit être STRICTEMENT UNIQUE et ne JAMAIS reprendre un sujet déjà étiqueté dans cette liste : [{forbidden_labels}]. Si l'événement principal a déjà été étiqueté dans une édition précédente, mets 'importance': "normal" et 'importance_label': "".
3. 'summary' : 3 à 4 tirets synthétiques STRICTEMENT EN ESPAGNOL (ESPAÑOL).
4. 'vocabulary' : 5 à 7 termes ou tournures de niveau concours.
"""

    last_error = None
    force_spanish_reminder = ""
    for model_name in GEMINI_MODELS:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={API_KEY}"
        for attempt in range(1, MAX_RETRIES_PER_MODEL + 1):
            try:
                prompt_text = base_prompt + force_spanish_reminder
                payload = {
                    "contents": [{"parts": [{"text": prompt_text}]}],
                    "generationConfig": {
                        "temperature": 0.2,
                        "responseMimeType": "application/json"
                    }
                }
                req = urllib.request.Request(
                    endpoint,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT) as res:
                    data = json.loads(res.read().decode("utf-8"))
                text_response = extract_gemini_response_text(data)
                parsed = parse_gemini_json(text_response)
                if (
                    isinstance(parsed.get("summary"), list)
                    and len(parsed["summary"]) > 0
                    and isinstance(parsed.get("vocabulary"), list)
                    and len(parsed["vocabulary"]) > 0
                ):
                    if not is_summary_in_spanish(parsed["summary"]):
                        last_error = f"[{model_name} tentative {attempt}] Résumé généré en français au lieu de l'espagnol, rejeté."
                        print(f"    [!] {last_error}")
                        force_spanish_reminder = (
                            "\n\n¡ATENCIÓN CRÍTICA! Tu respuesta anterior tenía 'summary' en francés. "
                            "ESCRIBE TODOS LOS ELEMENTOS DE 'summary' EXCLUSIVAMENTE EN ESPAÑOL (ni una sola frase en francés)."
                        )
                        time.sleep(1.5)
                        continue
                    return parsed
            except Exception as e:
                last_error = f"[{model_name} tentative {attempt}/{MAX_RETRIES_PER_MODEL}] {e}"
                print(f"    [!] Avertissement Gemini {last_error}")
                time.sleep(2 * attempt)
                continue

    raise RuntimeError(f"Échec de l'appel Gemini sur tous les modèles : {last_error}")


def is_valid_cached_episode(ep):
    """Vérifie qu'une édition en cache possède un vrai résumé complet et du vocabulaire."""
    if not ep:
        return False
    summary = ep.get("summary")
    vocab = ep.get("vocabulary")
    transcript = ep.get("transcript", "")
    if not isinstance(summary, list) or len(summary) == 0:
        return False
    first_line = str(summary[0])
    for marker in INVALID_SUMMARY_MARKERS:
        if marker.lower() in first_line.lower():
            return False
    if not isinstance(vocab, list) or len(vocab) == 0:
        return False
    if not transcript or len(transcript) < 60:
        return False
    return True


def load_existing_data():
    """Charge toutes les éditions existantes pour conserver tout l'historique depuis le début de l'année."""
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {str(item["id"]): item for item in data if "id" in item}
        except Exception as e:
            print(f"[!] Erreur lecture cache existant : {e}")
            return {}
    return {}


def sort_episodes_chronologically(episodes_dict):
    """Trie toutes les éditions de la plus récente à la plus ancienne sans jamais en supprimer."""
    def sort_key(ep):
        date_str = ep.get("date") or ""
        try:
            vid_int = int(ep.get("id", 0))
        except Exception:
            vid_int = 0
        return (date_str, vid_int)

    return sorted(episodes_dict.values(), key=sort_key, reverse=True)


def enforce_unique_importance_labels(episodes_sorted):
    """
    Garantit qu'il n'y a jamais deux fois le même intitulé d'importance (du plus ancien au plus récent,
    seule la première édition qui couvre un événement garde son badge) et supprime tout emoji.
    """
    seen_labels = set()
    # Parcourir du plus ancien au plus récent pour attribuer la primeur à la 1re édition
    for ep in reversed(episodes_sorted):
        vid = str(ep.get("id", ""))
        if vid in KNOWN_IMPORTANCE:
            lvl, lbl = KNOWN_IMPORTANCE[vid]
            ep["importance"] = lvl
            ep["importance_label"] = lbl
        else:
            lvl = ep.get("importance", "normal")
            lbl = (ep.get("importance_label") or "").replace("⚡", "").strip()
            if lvl not in ("important", "major") or not lbl:
                ep["importance"] = "normal"
                ep["importance_label"] = ""
            else:
                ep["importance"] = lvl
                ep["importance_label"] = lbl

        # Nettoyer les anciens champs éventuels
        ep.pop("is_major", None)
        ep.pop("major_label", None)

        norm_lbl = ep["importance_label"].lower().strip()
        if norm_lbl:
            if norm_lbl in seen_labels:
                ep["importance"] = "normal"
                ep["importance_label"] = ""
            else:
                seen_labels.add(norm_lbl)


def get_episode_month(ep):
    """Retourne le mois YYYY-MM d'une édition pour le découpage rapide."""
    date_str = str(ep.get("date") or "").strip()
    if re.match(r"^\d{4}-\d{2}", date_str):
        return date_str[:7]
    return "other"


def write_episode_outputs(all_episodes_sorted):
    """
    Génère :
      - data/telediarios.json (archive intégrale complète, jamais tronquée)
      - data/telediarios.js (repli hors-ligne file://, minifié)
      - data/recent.json (15 éditions les plus récentes complètes pour démarrage ultra-rapide)
      - data/index.json (index léger de TOUTES les éditions pour carrousel & filtres instantanés)
      - data/months/YYYY-MM.json (archives mensuelles chargées à la demande)
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(MONTHS_DIR, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(all_episodes_sorted, f, indent=2, ensure_ascii=False)

    # Minifié pour réduire la taille du fallback local file://
    with open(OUTPUT_JS_FILE, "w", encoding="utf-8") as f:
        f.write("window.TELEDIARIO_DATA=" + json.dumps(all_episodes_sorted, separators=(",", ":"), ensure_ascii=False) + ";\n")

    # Groupement par mois + index léger complet
    months_map = {}
    index_entries = []
    for ep in all_episodes_sorted:
        month = get_episode_month(ep)
        months_map.setdefault(month, []).append(ep)
        index_entries.append({
            "id": str(ep.get("id", "")),
            "title": ep.get("title", ""),
            "date": ep.get("date", ""),
            "date_label": ep.get("date_label", ""),
            "duration": ep.get("duration", "4 min"),
            "importance": ep.get("importance", "normal"),
            "importance_label": ep.get("importance_label", ""),
            "month": month,
        })

    months_sorted = sorted(months_map.keys(), reverse=True)
    for month, eps in months_map.items():
        month_path = os.path.join(MONTHS_DIR, f"{month}.json")
        with open(month_path, "w", encoding="utf-8") as f:
            json.dump(eps, f, separators=(",", ":"), ensure_ascii=False)

    recent_payload = {
        "generated_at": int(time.time()),
        "total_episodes": len(all_episodes_sorted),
        "recent_count": min(RECENT_EPISODES_LIMIT, len(all_episodes_sorted)),
        "months": months_sorted,
        "episodes": all_episodes_sorted[:RECENT_EPISODES_LIMIT],
    }
    with open(RECENT_FILE, "w", encoding="utf-8") as f:
        json.dump(recent_payload, f, separators=(",", ":"), ensure_ascii=False)

    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index_entries, f, separators=(",", ":"), ensure_ascii=False)

    return months_sorted


# ==============================================================================
# ARCHIVE PERMANENTE INFINIE DE LA CLASSE (VISIONNAGES, DOSSIERS, LEXIQUE, SÉRIES)
# ==============================================================================
def is_valid_iso_date(val):
    if not isinstance(val, str):
        return False
    s = val.strip()
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", s)) and s >= "2025-01-01"


def default_class_state():
    return {
        "version": 2,
        "last_archived_ts": 0,
        "roster": sorted(DEFAULT_CLASS_ROSTER, key=lambda s: s.lower()),
        "roster_ts": 0,
        "views": {},
        "students": {},
        "notes": {},
        "notes_deleted": {},
        "applied_op_ids": [],
        "notified_monthly_packs": [],
        "migrations_applied": [],
    }


def load_class_state():
    state = default_class_state()
    if os.path.exists(CLASS_STATE_FILE):
        try:
            with open(CLASS_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                state["version"] = 2
                state["last_archived_ts"] = int(raw.get("last_archived_ts", 0) or 0)
                if isinstance(raw.get("roster"), list) and raw["roster"]:
                    state["roster"] = list(dict.fromkeys(str(n).strip() for n in raw["roster"] if str(n).strip()))
                state["roster_ts"] = int(raw.get("roster_ts", 0) or 0)
                if isinstance(raw.get("views"), dict):
                    state["views"] = raw["views"]
                if isinstance(raw.get("students"), dict):
                    state["students"] = raw["students"]
                if isinstance(raw.get("notes"), dict):
                    state["notes"] = raw["notes"]
                if isinstance(raw.get("notes_deleted"), dict):
                    state["notes_deleted"] = raw["notes_deleted"]
                if isinstance(raw.get("applied_op_ids"), list):
                    state["applied_op_ids"] = [str(x) for x in raw["applied_op_ids"]][-MAX_APPLIED_OP_IDS:]
                if isinstance(raw.get("notified_monthly_packs"), list):
                    state["notified_monthly_packs"] = list(dict.fromkeys(
                        str(x).strip() for x in raw["notified_monthly_packs"] if str(x).strip()
                    ))
                if isinstance(raw.get("migrations_applied"), list):
                    state["migrations_applied"] = list(dict.fromkeys(
                        str(x).strip() for x in raw["migrations_applied"] if str(x).strip()
                    ))
        except Exception as e:
            print(f"[!] Erreur lecture {CLASS_STATE_FILE} : {e}")
    return state


def ensure_student_bucket(state, student_name):
    name = str(student_name or "").strip()
    if not name:
        return None
    students = state.setdefault("students", {})
    bucket = students.get(name)
    is_new = False
    if not isinstance(bucket, dict):
        bucket = {}
        students[name] = bucket
        is_new = True
    bucket.setdefault("favorites", [])
    bucket.setdefault("favorites_deleted", {})
    bucket.setdefault("favorites_cleared_ts", 0)
    bucket.setdefault("dossiers", {})
    bucket.setdefault("dossiers_deleted", {})
    bucket.setdefault("dossier_items_deleted", {})
    bucket.setdefault("streak_dates", [])
    bucket.setdefault("frozen_dates", [])
    if is_new:
        bucket.setdefault("freezes", 1)
        bucket.setdefault("freeze_initialized", True)
        bucket.setdefault("freezes_ts", INITIAL_FREEZE_GIFT_TS)
    else:
        bucket.setdefault("freezes", 1 if not bucket.get("freeze_initialized") else 0)
        bucket.setdefault("freeze_initialized", False)
        bucket.setdefault("freezes_ts", 0)
    bucket.setdefault("freeze_earned_eps", [])
    bucket.setdefault("freeze_gifts_received", [])
    bucket.setdefault("freeze_gift_weeks", {})
    bucket.setdefault("seen_packs", [])
    bucket.setdefault("push_reminders", False)
    bucket.setdefault("reminder_hour", "19:00")
    bucket.setdefault("prefs_ts", 0)
    bucket.setdefault("updated_at", 0)
    return bucket


def record_op_id(state, op_id):
    if not op_id:
        return
    op_id_str = str(op_id).strip()
    if not op_id_str:
        return
    applied = state.setdefault("applied_op_ids", [])
    if op_id_str not in applied:
        applied.append(op_id_str)
        if len(applied) > MAX_APPLIED_OP_IDS:
            del applied[:-MAX_APPLIED_OP_IDS]


def normalize_view_entry(entry):
    if isinstance(entry, dict):
        return {
            "seen": bool(entry.get("seen", False)),
            "ts": int(entry.get("ts", 0) or 0),
            "date": entry.get("date", "") if is_valid_iso_date(entry.get("date", "")) else "",
        }
    return {"seen": bool(entry), "ts": 0, "date": ""}


def apply_single_op(state, payload, fallback_student="", msg_time=0):
    """Applique de façon idempotente et commutative (CRDT/LWW) une opération de synchronisation."""
    if not isinstance(payload, dict):
        return False

    changed = False
    ts = int(payload.get("ts") or msg_time or int(time.time()))
    op = payload.get("op")
    student = str(payload.get("s") or fallback_student or "").strip()
    op_id = payload.get("opId")

    if op == "batch" and isinstance(payload.get("ops"), list):
        for inner in payload["ops"]:
            if apply_single_op(state, inner, fallback_student=student, msg_time=ts):
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : view ---
    if op == "view":
        ep_id = str(payload.get("ep") or "").strip()
        if ep_id and student:
            views = state.setdefault("views", {})
            ep_map = views.setdefault(ep_id, {})
            cur = normalize_view_entry(ep_map.get(student))
            watch_date = payload.get("d", "")
            if not is_valid_iso_date(watch_date) and ts > 1700000000 and msg_time > 1700000000:
                watch_date = datetime.fromtimestamp(msg_time, tz=PARIS_TZ).strftime("%Y-%m-%d")
            elif not is_valid_iso_date(watch_date):
                watch_date = ""
            new_seen = bool(payload.get("v", True))
            if ts >= cur["ts"]:
                ep_map[student] = {
                    "seen": new_seen,
                    "ts": ts,
                    "date": watch_date or cur["date"],
                }
                changed = True
            if new_seen and is_valid_iso_date(watch_date):
                bucket = ensure_student_bucket(state, student)
                if watch_date not in bucket["streak_dates"]:
                    bucket["streak_dates"].append(watch_date)
                    bucket["streak_dates"].sort()
                    bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                    changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : fav_add ---
    if op == "fav_add" and student:
        item = payload.get("item")
        if isinstance(item, dict) and item.get("term"):
            term = str(item.get("term", "")).strip()
            term_key = term.lower()
            bucket = ensure_student_bucket(state, student)
            cleared_ts = int(bucket.get("favorites_cleared_ts", 0) or 0)
            del_ts = int(bucket["favorites_deleted"].get(term_key, 0) or 0)
            if ts >= cleared_ts and ts >= del_ts:
                existing_idx = next(
                    (i for i, f in enumerate(bucket["favorites"]) if str(f.get("term", "")).strip().lower() == term_key),
                    None,
                )
                new_entry = {
                    "term": term,
                    "translation": str(item.get("translation", "")).strip(),
                    "context": str(item.get("context", "")).strip(),
                    "date": str(item.get("date", "")).strip(),
                    "ts": ts,
                }
                if existing_idx is None:
                    bucket["favorites"].insert(0, new_entry)
                    bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                    changed = True
                else:
                    old_ts = int(bucket["favorites"][existing_idx].get("ts", 0) or 0)
                    if ts > old_ts:
                        bucket["favorites"][existing_idx] = new_entry
                        bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                        changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : fav_del ---
    if op == "fav_del" and student:
        term_key = str(payload.get("term", "")).strip().lower()
        if term_key:
            bucket = ensure_student_bucket(state, student)
            prev_del = int(bucket["favorites_deleted"].get(term_key, 0) or 0)
            if ts >= prev_del:
                bucket["favorites_deleted"][term_key] = ts
                before = len(bucket["favorites"])
                bucket["favorites"] = [
                    f for f in bucket["favorites"]
                    if not (str(f.get("term", "")).strip().lower() == term_key and int(f.get("ts", 0) or 0) <= ts)
                ]
                if len(bucket["favorites"]) != before or ts > prev_del:
                    bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                    changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : fav_clear ---
    if op == "fav_clear" and student:
        bucket = ensure_student_bucket(state, student)
        prev_clear = int(bucket.get("favorites_cleared_ts", 0) or 0)
        if ts >= prev_clear:
            bucket["favorites_cleared_ts"] = ts
            before = len(bucket["favorites"])
            bucket["favorites"] = [f for f in bucket["favorites"] if int(f.get("ts", 0) or 0) > ts]
            if len(bucket["favorites"]) != before or ts > prev_clear:
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : dos_add ---
    if op == "dos_add" and student:
        name = str(payload.get("name", "")).strip()
        item = payload.get("item")
        if name and isinstance(item, dict) and item.get("text"):
            text = str(item.get("text", "")).strip()
            item_key = f"{name}::{text}"
            bucket = ensure_student_bucket(state, student)
            dos_del_ts = int(bucket["dossiers_deleted"].get(name, 0) or 0)
            item_del_ts = int(bucket["dossier_items_deleted"].get(item_key, 0) or 0)
            if ts >= dos_del_ts and ts >= item_del_ts:
                items = bucket["dossiers"].setdefault(name, [])
                existing_idx = next(
                    (i for i, it in enumerate(items) if str(it.get("text", "")).strip() == text),
                    None,
                )
                new_entry = {
                    "text": text,
                    "source": str(item.get("source", "")).strip(),
                    "date": str(item.get("date", "")).strip(),
                    "ts": ts,
                }
                if existing_idx is None:
                    items.insert(0, new_entry)
                    bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                    changed = True
                else:
                    old_ts = int(items[existing_idx].get("ts", 0) or 0)
                    if ts > old_ts:
                        items[existing_idx] = new_entry
                        bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                        changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : dos_del ---
    if op == "dos_del" and student:
        name = str(payload.get("name", "")).strip()
        text = str(payload.get("text", "")).strip()
        if name and text:
            item_key = f"{name}::{text}"
            bucket = ensure_student_bucket(state, student)
            prev_del = int(bucket["dossier_items_deleted"].get(item_key, 0) or 0)
            if ts >= prev_del:
                bucket["dossier_items_deleted"][item_key] = ts
                if name in bucket["dossiers"]:
                    before = len(bucket["dossiers"][name])
                    bucket["dossiers"][name] = [
                        it for it in bucket["dossiers"][name]
                        if not (str(it.get("text", "")).strip() == text and int(it.get("ts", 0) or 0) <= ts)
                    ]
                    if len(bucket["dossiers"][name]) != before or ts > prev_del:
                        bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                        changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : dos_rm ---
    if op == "dos_rm" and student:
        name = str(payload.get("name", "")).strip()
        if name:
            bucket = ensure_student_bucket(state, student)
            prev_del = int(bucket["dossiers_deleted"].get(name, 0) or 0)
            if ts >= prev_del:
                bucket["dossiers_deleted"][name] = ts
                if name in bucket["dossiers"]:
                    kept = [it for it in bucket["dossiers"][name] if int(it.get("ts", 0) or 0) > ts]
                    if kept:
                        bucket["dossiers"][name] = kept
                    else:
                        del bucket["dossiers"][name]
                    bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                    changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : dos_rename (renommage ou fusion de dossier existant) ---
    if op == "dos_rename" and student:
        old_name = str(payload.get("old_name", "")).strip()
        new_name = str(payload.get("new_name", "")).strip()
        if old_name and new_name and old_name != new_name:
            bucket = ensure_student_bucket(state, student)
            prev_old_del = int(bucket["dossiers_deleted"].get(old_name, 0) or 0)
            if ts >= prev_old_del and old_name in bucket["dossiers"]:
                old_items = bucket["dossiers"].get(old_name) or []
                moving = [it for it in old_items if int(it.get("ts", 0) or 0) <= ts]
                kept_newer = [it for it in old_items if int(it.get("ts", 0) or 0) > ts]
                if moving:
                    target_list = bucket["dossiers"].setdefault(new_name, [])
                    existing_texts = {str(x.get("text", "")).strip() for x in target_list}
                    for it in moving:
                        txt = str(it.get("text", "")).strip()
                        if not txt or txt in existing_texts:
                            continue
                        new_entry = dict(it)
                        new_entry["text"] = txt
                        new_entry["ts"] = max(int(it.get("ts", 0) or 0), ts)
                        target_list.append(new_entry)
                        existing_texts.add(txt)
                    target_list.sort(key=lambda x: int(x.get("ts", 0) or 0), reverse=True)
                bucket["dossiers_deleted"][old_name] = max(prev_old_del, ts)
                if kept_newer:
                    bucket["dossiers"][old_name] = kept_newer
                else:
                    bucket["dossiers"].pop(old_name, None)
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : streak_add ---
    if op == "streak_add" and student:
        dates = payload.get("dates")
        if isinstance(dates, list):
            bucket = ensure_student_bucket(state, student)
            for d in dates:
                if is_valid_iso_date(d) and d not in bucket["streak_dates"]:
                    bucket["streak_dates"].append(d)
                    changed = True
            if changed:
                bucket["streak_dates"].sort()
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : pack_seen (proposition unique multi-appareils) ---
    if op == "pack_seen" and student:
        pack_id = str(payload.get("pack_id") or "").strip()
        if pack_id:
            bucket = ensure_student_bucket(state, student)
            seen_packs = bucket.setdefault("seen_packs", [])
            if pack_id not in seen_packs:
                seen_packs.append(pack_id)
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : freeze_earn (+1 gel de série en regardant un Telediario supplémentaire, max 3) ---
    if op == "freeze_earn" and student:
        ep_id = str(payload.get("ep") or "").strip()
        if ep_id:
            bucket = ensure_student_bucket(state, student)
            earned = bucket.setdefault("freeze_earned_eps", [])
            if ep_id not in earned:
                earned.append(ep_id)
                cur_f = int(bucket.get("freezes", 0) or 0)
                if not bucket.get("freeze_initialized"):
                    cur_f = max(1, cur_f)
                bucket["freezes"] = min(MAX_STREAK_FREEZES, max(0, cur_f) + 1)
                bucket["freeze_initialized"] = True
                bucket["freezes_ts"] = max(int(bucket.get("freezes_ts", 0) or 0), ts)
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : freeze_consume (gel consommé automatiquement sur un jour manqué) ---
    if op == "freeze_consume" and student:
        f_date = str(payload.get("date") or "").strip()
        if is_valid_iso_date(f_date):
            bucket = ensure_student_bucket(state, student)
            frozen = bucket.setdefault("frozen_dates", [])
            active = set(bucket.get("streak_dates") or [])
            if f_date not in frozen and f_date not in active:
                frozen.append(f_date)
                frozen.sort()
                cur_f = int(bucket.get("freezes", 0) or 0)
                if not bucket.get("freeze_initialized"):
                    cur_f = max(1, cur_f)
                bucket["freezes"] = max(0, cur_f - 1)
                bucket["freeze_initialized"] = True
                bucket["freezes_ts"] = max(int(bucket.get("freezes_ts", 0) or 0), ts)
                bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : freeze_gift (don hebdomadaire d'un gel de série à un camarade) ---
    if op == "freeze_gift" and student:
        recipient = str(payload.get("to") or "").strip()
        week_key = str(payload.get("week") or "").strip()
        if recipient and week_key and recipient != student:
            sender_b = ensure_student_bucket(state, student)
            gift_weeks = sender_b.setdefault("freeze_gift_weeks", {})
            if week_key not in gift_weeks:
                gift_weeks[week_key] = recipient
                sender_b["updated_at"] = max(int(sender_b.get("updated_at", 0)), ts)
                changed = True
            recip_b = ensure_student_bucket(state, recipient)
            received = recip_b.setdefault("freeze_gifts_received", [])
            gift_id = f"{week_key}::{student}"
            if gift_id not in received:
                received.append(gift_id)
                cur_f = int(recip_b.get("freezes", 0) or 0)
                if not recip_b.get("freeze_initialized"):
                    cur_f = max(1, cur_f)
                recip_b["freezes"] = min(MAX_STREAK_FREEZES, max(0, cur_f) + 1)
                recip_b["freeze_initialized"] = True
                recip_b["freezes_ts"] = max(int(recip_b.get("freezes_ts", 0) or 0), ts)
                recip_b["updated_at"] = max(int(recip_b.get("updated_at", 0)), ts)
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : note_add / note_edit / note_del (notes communes en espagnol par édition) ---
    if op == "note_add":
        ep_id = str(payload.get("ep") or "").strip()
        note = payload.get("note")
        if ep_id and isinstance(note, dict):
            note_id = str(note.get("id") or "").strip()
            text = str(note.get("text") or "").strip()
            author = str(note.get("author") or student or "").strip()
            if note_id and text and author:
                notes_del = state.setdefault("notes_deleted", {})
                if ts >= int(notes_del.get(note_id, 0) or 0):
                    ep_notes = state.setdefault("notes", {}).setdefault(ep_id, [])
                    idx = next((i for i, x in enumerate(ep_notes) if str(x.get("id", "")) == note_id), -1)
                    entry = {
                        "id": note_id,
                        "author": author,
                        "text": text,
                        "date": str(note.get("date") or "").strip(),
                        "ts": ts,
                    }
                    if idx == -1:
                        ep_notes.insert(0, entry)
                        changed = True
                    elif ts > int(ep_notes[idx].get("ts", 0) or 0):
                        ep_notes[idx] = entry
                        changed = True
        record_op_id(state, op_id)
        return changed

    if op == "note_edit":
        ep_id = str(payload.get("ep") or "").strip()
        note_id = str(payload.get("id") or "").strip()
        new_text = str(payload.get("text") or "").strip()
        if ep_id and note_id and new_text:
            notes_del = state.setdefault("notes_deleted", {})
            if ts >= int(notes_del.get(note_id, 0) or 0):
                ep_notes = state.setdefault("notes", {}).get(ep_id) or []
                for entry in ep_notes:
                    if str(entry.get("id", "")) == note_id and ts >= int(entry.get("ts", 0) or 0):
                        entry["text"] = new_text
                        entry["ts"] = ts
                        changed = True
                        break
        record_op_id(state, op_id)
        return changed

    if op == "note_del":
        ep_id = str(payload.get("ep") or "").strip()
        note_id = str(payload.get("id") or "").strip()
        if note_id:
            notes_del = state.setdefault("notes_deleted", {})
            prev_del = int(notes_del.get(note_id, 0) or 0)
            if ts >= prev_del:
                notes_del[note_id] = ts
                notes_map = state.setdefault("notes", {})
                target_eps = [ep_id] if ep_id and ep_id in notes_map else list(notes_map.keys())
                for eid in target_eps:
                    arr = notes_map.get(eid) or []
                    before = len(arr)
                    notes_map[eid] = [
                        n for n in arr
                        if not (str(n.get("id", "")) == note_id and int(n.get("ts", 0) or 0) <= ts)
                    ]
                    if len(notes_map[eid]) != before or ts > prev_del:
                        changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : prefs ---
    if op == "prefs" and student:
        bucket = ensure_student_bucket(state, student)
        if ts >= int(bucket.get("prefs_ts", 0) or 0):
            if "push_reminders" in payload:
                bucket["push_reminders"] = bool(payload["push_reminders"])
            if isinstance(payload.get("reminder_hour"), str) and re.match(r"^\d{2}:\d{2}$", payload["reminder_hour"]):
                bucket["reminder_hour"] = payload["reminder_hour"]
            bucket["prefs_ts"] = ts
            bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
            changed = True
        record_op_id(state, op_id)
        return changed

    # --- Format v2 : roster ---
    if op == "roster" and isinstance(payload.get("roster"), list):
        if ts >= int(state.get("roster_ts", 0) or 0):
            cleaned = sorted(
                list(dict.fromkeys(str(n).strip() for n in payload["roster"] if str(n).strip())),
                key=lambda s: s.lower(),
            )
            if cleaned:
                state["roster"] = cleaned
                state["roster_ts"] = ts
                changed = True
        record_op_id(state, op_id)
        return changed

    # --- Compatibilité ascendante : ancien format v1 (replaceRoster / roster / views) ---
    if payload.get("replaceRoster") and isinstance(payload.get("roster"), list):
        if ts >= int(state.get("roster_ts", 0) or 0):
            cleaned = sorted(
                list(dict.fromkeys(str(n).strip() for n in payload["roster"] if str(n).strip())),
                key=lambda s: s.lower(),
            )
            if cleaned:
                state["roster"] = cleaned
                state["roster_ts"] = ts
                changed = True
    elif isinstance(payload.get("roster"), list) and not op:
        for name in payload["roster"]:
            clean_n = str(name or "").strip()
            if clean_n and clean_n not in state["roster"]:
                state["roster"].append(clean_n)
                changed = True
        state["roster"].sort(key=lambda s: s.lower())

    if isinstance(payload.get("views"), dict) and not op:
        views = state.setdefault("views", {})
        fallback_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d") if ts else ""
        for ep_id, viewers_obj in payload["views"].items():
            if not isinstance(viewers_obj, dict):
                continue
            ep_key = str(ep_id).strip()
            ep_map = views.setdefault(ep_key, {})
            for s_name, val in viewers_obj.items():
                clean_s = str(s_name or "").strip()
                if not clean_s:
                    continue
                cur = normalize_view_entry(ep_map.get(clean_s))
                new_seen = bool(val)
                if ts >= cur["ts"]:
                    ep_map[clean_s] = {
                        "seen": new_seen,
                        "ts": ts,
                        "date": fallback_date or cur["date"],
                    }
                    changed = True
                if new_seen and is_valid_iso_date(fallback_date):
                    bucket = ensure_student_bucket(state, clean_s)
                    if fallback_date not in bucket["streak_dates"]:
                        bucket["streak_dates"].append(fallback_date)
                        bucket["streak_dates"].sort()
                        bucket["updated_at"] = max(int(bucket.get("updated_at", 0)), ts)
                        changed = True

    record_op_id(state, op_id)
    return changed


def apply_one_time_migrations(state):
    """
    Migrations idempotentes appliquées une seule fois sur l'état de la classe :
      1. Cadeau de lancement : 1 gel de série offert à toute la classe
      2. Restauration de la série de 5 jours d'Ambre (10..14 décembre 2026)
    """
    changed = False
    applied = state.setdefault("migrations_applied", [])
    all_names = list(dict.fromkeys(
        list(state.get("roster") or []) + list((state.get("students") or {}).keys())
    ))

    # 1. Garantir à tous les élèves de la classe au moins 1 gel de série au démarrage
    for s_name in all_names:
        b = ensure_student_bucket(state, s_name)
        if b is not None and not b.get("freeze_initialized"):
            b["freezes"] = min(MAX_STREAK_FREEZES, max(1, int(b.get("freezes", 0) or 0)))
            b["freeze_initialized"] = True
            b["freezes_ts"] = max(int(b.get("freezes_ts", 0) or 0), INITIAL_FREEZE_GIFT_TS)
            changed = True
    if "initial_freeze_gift_v1" not in applied:
        applied.append("initial_freeze_gift_v1")
        changed = True

    # 2. Remettre la série de 5 jours d'Ambre (10, 11, 12 + 13, 14 déc. 2026 = 5j actifs au 15/12/2026)
    if "ambre_5d_restore_2026_12_15" not in applied:
        ambre_b = ensure_student_bucket(state, "Ambre")
        if ambre_b is not None:
            for d in ("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14"):
                if d not in ambre_b["streak_dates"]:
                    ambre_b["streak_dates"].append(d)
            ambre_b["streak_dates"].sort()
            ambre_b["updated_at"] = max(int(ambre_b.get("updated_at", 0) or 0), INITIAL_FREEZE_GIFT_TS)
        applied.append("ambre_5d_restore_2026_12_15")
        changed = True

    # 3. Restaurer la flamme du 19/12/2026 d'Ambre (non comptée suite au bug de durée/synchro iOS)
    if "ambre_flame_fix_2026_12_19" not in applied:
        ambre_b = ensure_student_bucket(state, "Ambre")
        if ambre_b is not None:
            if "2026-12-19" not in ambre_b["streak_dates"]:
                ambre_b["streak_dates"].append("2026-12-19")
                ambre_b["streak_dates"].sort()
            ambre_b["updated_at"] = max(int(ambre_b.get("updated_at", 0) or 0), 1797710400)
        applied.append("ambre_flame_fix_2026_12_19")
        changed = True

    return changed


def collect_student_active_dates(state, student_name, bucket):
    dates = {d for d in (bucket.get("streak_dates") or []) if is_valid_iso_date(d)}
    for viewers in (state.get("views") or {}).values():
        if not isinstance(viewers, dict):
            continue
        entry = viewers.get(student_name)
        if isinstance(entry, dict) and entry.get("seen") and is_valid_iso_date(entry.get("date", "")):
            dates.add(entry["date"].strip())
    return sorted(dates)


def resolve_auto_freezes_all_students(state, now_paris=None):
    """
    Consomme automatiquement 1 gel de série par jour passé manqué (>= FREEZE_SYSTEM_START_DATE)
    pour protéger la série des élèves disposant d'un gel en réserve.
    """
    dt = now_paris or datetime.now(PARIS_TZ)
    today_date = dt.date()
    yesterday_date = today_date - timedelta(days=1)
    today_str = today_date.strftime("%Y-%m-%d")
    yesterday_str = yesterday_date.strftime("%Y-%m-%d")
    now_ts = int(dt.timestamp())
    changed = False

    for student_name, bucket in list((state.get("students") or {}).items()):
        if not isinstance(bucket, dict):
            continue
        bucket = ensure_student_bucket(state, student_name)
        freezes = int(bucket.get("freezes", 0) or 0)
        if freezes <= 0:
            continue

        active_set = set(collect_student_active_dates(state, student_name, bucket))
        frozen_set = {d for d in (bucket.get("frozen_dates") or []) if is_valid_iso_date(d) and d not in active_set}
        protected_set = active_set | frozen_set

        if not active_set or today_str in protected_set or yesterday_str in protected_set:
            continue

        past_protected = [d for d in protected_set if d < yesterday_str]
        if not past_protected:
            continue
        last_prot_str = max(past_protected)

        # Vérifier qu'une vraie série (> 0 jour actif) était en cours à last_prot_str
        cursor = datetime.strptime(last_prot_str, "%Y-%m-%d").date()
        active_chain = 0
        while cursor.strftime("%Y-%m-%d") in protected_set:
            if cursor.strftime("%Y-%m-%d") in active_set:
                active_chain += 1
            cursor -= timedelta(days=1)
        if active_chain <= 0:
            continue

        # Lister les jours manqués entre last_prot + 1 et yesterday inclus
        gap_days = []
        d_cur = datetime.strptime(last_prot_str, "%Y-%m-%d").date() + timedelta(days=1)
        while d_cur <= yesterday_date:
            gap_days.append(d_cur.strftime("%Y-%m-%d"))
            d_cur += timedelta(days=1)

        # Ne jamais consommer de gel pour un trou antérieur à la mise en place du système de gel
        if not gap_days or any(d < FREEZE_SYSTEM_START_DATE for d in gap_days):
            continue

        for d_freeze in gap_days[:freezes]:
            if apply_single_op(
                state,
                {"op": "freeze_consume", "s": student_name, "date": d_freeze, "ts": now_ts},
                msg_time=now_ts,
            ):
                changed = True
                print(f"  [FREEZE AUTO] Gel utilisé pour {student_name} le {d_freeze} (reste {bucket['freezes']}/{MAX_STREAK_FREEZES}).")

    return changed


def save_class_state(state):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CLASS_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    with open(CLASS_STATE_JS_FILE, "w", encoding="utf-8") as f:
        f.write("window.TELEDIARIO_CLASS_STATE=" + json.dumps(state, separators=(",", ":"), ensure_ascii=False) + ";\n")


def sync_permanent_class_state():
    """
    Récupère les événements récents sur ntfy.sh (< 12h) et les ancre définitivement
    dans data/class_state.json (conservé à l'infini dans Git).
    """
    state = load_class_state()
    if apply_one_time_migrations(state):
        pass
    url = f"https://ntfy.sh/{CLASS_SYNC_TOPIC}/json?poll=1&since=all"
    msg_count = 0
    applied_changes = 0
    ntfy_fetch_ok = False

    try:
        raw_ndjson = http_get_text(url, timeout=RTVE_TIMEOUT, retries=3)
        ntfy_fetch_ok = True
        lines = [ln.strip() for ln in raw_ndjson.splitlines() if ln.strip()]
        for ln in lines:
            try:
                envelope = json.loads(ln)
            except Exception:
                continue
            if envelope.get("event") != "message" or not envelope.get("message"):
                continue
            msg_count += 1
            msg_time = int(envelope.get("time") or int(time.time()))
            try:
                payload = json.loads(envelope["message"])
            except Exception:
                continue
            if apply_single_op(state, payload, msg_time=msg_time):
                applied_changes += 1
    except Exception as e:
        print(f"[!] Avertissement synchro ntfy.sh : {e}")

    if apply_one_time_migrations(state):
        applied_changes += 1
    if resolve_auto_freezes_all_students(state):
        applied_changes += 1

    if ntfy_fetch_ok:
        state["last_archived_ts"] = int(time.time())
    save_class_state(state)
    print(f"[OK] Archive permanente classe synchronisée : {msg_count} événement(s) lu(s), {applied_changes} mise(s) à jour ancrée(s) dans {CLASS_STATE_FILE}.")
    return state


# =============================================================================
# BILAN MENSUEL AUTOMATIQUE « AU CAS OÙ VOUS L'AURIEZ MANQUÉ… » (1ER DU MOIS)
# =============================================================================

def format_month_label_fr(month_key):
    """Transforme '2026-12' en 'Décembre 2026'."""
    m = re.match(r"^(\d{4})-(\d{2})$", str(month_key or "").strip())
    if not m:
        return str(month_key or "")
    year, month_num = int(m.group(1)), int(m.group(2))
    return f"{FRENCH_MONTH_NAMES.get(month_num, str(month_num))} {year}"


def previous_month_key(now_dt=None):
    """Retourne 'YYYY-MM' du mois précédent (heure de Paris)."""
    dt = now_dt or datetime.now(PARIS_TZ)
    if dt.month == 1:
        return f"{dt.year - 1:04d}-12"
    return f"{dt.year:04d}-{dt.month - 1:02d}"


def load_monthly_packs_archive():
    if os.path.exists(MONTHLY_PACKS_ARCHIVE_FILE):
        try:
            with open(MONTHLY_PACKS_ARCHIVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"[!] Erreur lecture {MONTHLY_PACKS_ARCHIVE_FILE} : {e}")
    return {}


def write_monthly_pack_outputs(pack, archive=None):
    """Écrit data/monthly_pack_latest.json, data/monthly_pack_latest.js et l'archive data/monthly_packs.json."""
    os.makedirs(DATA_DIR, exist_ok=True)
    packs_map = dict(archive if isinstance(archive, dict) else load_monthly_packs_archive())
    month_key = pack.get("month")
    if month_key:
        packs_map[month_key] = pack

    with open(MONTHLY_PACKS_ARCHIVE_FILE, "w", encoding="utf-8") as f:
        json.dump(packs_map, f, ensure_ascii=False, indent=2)

    with open(MONTHLY_PACK_LATEST_FILE, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)

    with open(MONTHLY_PACK_LATEST_JS_FILE, "w", encoding="utf-8") as f:
        f.write("window.TELEDIARIO_MONTHLY_PACK = ")
        json.dump(pack, f, ensure_ascii=False)
        f.write(";\n")


def build_month_candidate_catalog(all_episodes_sorted, month_key):
    """
    Construit le catalogue numéroté des vraies actualités (summary) et mots de vocabulaire
    du mois month_key (triés du plus récent au plus ancien), en excluant les doublons
    et, pour 2026-12, les éléments déjà offerts dans le Cadeau de Noël.
    """
    exclude_christmas = (month_key == "2026-12")
    news_items = []
    seen_texts = set()
    vocab_items = []
    seen_terms = set()

    month_eps = [
        ep for ep in all_episodes_sorted
        if str(ep.get("date") or "").startswith(f"{month_key}-")
    ]

    for ep in month_eps:
        ep_id = str(ep.get("id") or "")
        date_iso = str(ep.get("date") or "")
        date_label = str(ep.get("date_label") or date_iso)
        ep_title = str(ep.get("title") or "").strip()

        summary_list = ep.get("summary") or []
        if isinstance(summary_list, list):
            for raw_txt in summary_list:
                txt = str(raw_txt or "").strip()
                if len(txt) < 35:
                    continue
                if exclude_christmas and txt in CHRISTMAS_PACK_EXCLUDED_TEXTS:
                    continue
                # Éviter d'inclure un éventuel ancien résumé en français
                if not is_summary_in_spanish([txt]):
                    continue
                if txt in seen_texts:
                    continue
                seen_texts.add(txt)
                news_items.append({
                    "ref": len(news_items) + 1,
                    "ep_id": ep_id,
                    "date_iso": date_iso,
                    "date": date_label,
                    "source": ep_title,
                    "text": txt,
                })

        vocab_list = ep.get("vocabulary") or []
        if isinstance(vocab_list, list):
            for v in vocab_list:
                if not isinstance(v, dict):
                    continue
                term = str(v.get("term") or "").strip()
                translation = str(v.get("translation") or "").strip()
                context = str(v.get("context") or "").strip()
                tkey = term.lower()
                if not term or not translation:
                    continue
                if exclude_christmas and tkey in CHRISTMAS_PACK_EXCLUDED_TERMS:
                    continue
                if tkey in seen_terms:
                    continue
                seen_terms.add(tkey)
                vocab_items.append({
                    "vref": len(vocab_items) + 1,
                    "term": term,
                    "translation": translation,
                    "context": context,
                })

    return month_eps, news_items, vocab_items


def generate_monthly_recap_pack(all_episodes_sorted, month_key):
    """
    Génère via Gemini le pack mensuel « Au cas où vous l'auriez manqué… » :
      - Exactement 3 dossiers thématiques (titres EN ESPAGNOL, mots-clés bilingues ES+FR)
      - 2 à 8 vraies actualités EN ESPAGNOL tirées mot pour mot des Telediarios du mois,
        triées par ordre chronologique décroissant (dernière actu en premier)
      - 8 à 10 mots clés incontournables du mois
    """
    if not API_KEY:
        raise RuntimeError("GEMINI_API_KEY non définie pour la génération du bilan mensuel.")

    month_eps, news_items, vocab_items = build_month_candidate_catalog(all_episodes_sorted, month_key)
    if len(month_eps) < 3 or len(news_items) < 6:
        print(f"[SKIP] Pas assez d'éditions/infos espagnoles pour {month_key} ({len(month_eps)} éditions, {len(news_items)} infos).")
        return None

    news_by_ref = {it["ref"]: it for it in news_items}
    vocab_by_ref = {v["vref"]: v for v in vocab_items}

    # Limiter proprement la taille du catalogue si un mois dépasse 450 items
    capped_news = news_items[:420]
    capped_vocab = vocab_items[:280]

    news_lines = "\n".join(
        f"[#{it['ref']} | {it['date']} | {it['source']}] {it['text']}"
        for it in capped_news
    )
    vocab_lines = "\n".join(
        f"[V{v['vref']}] {v['term']} -> {v['translation']} ({v['context']})"
        for v in capped_vocab
    )
    month_label_fr = format_month_label_fr(month_key)

    prompt = f"""Eres un profesor agrégé de español en CPGE (classes préparatoires aux grandes écoles).
Debes crear el resumen mensual de actualidad « Au cas où vous l'auriez manqué… » del mes de {month_label_fr} ({month_key}) a partir EXCLUSIVAMENTE de las noticias reales y el léxico real extraídos de los Telediarios de RTVE de ese mes.

NOTICIAS REALES DEL MES (ordenadas de la más reciente a la más antigua):
{news_lines}

LÉXICO REAL DEL MES:
{vocab_lines}

Genera ESTRICTAMENTE un objeto JSON válido (sin markdown ni comentarios) con exactamente esta estructura:
{{
  "dossiers": [
    {{
      "id": "slug_snake_case",
      "name": "Título temático claro EN ESPAÑOL (3 a 7 palabras, sin emojis)",
      "keywords": ["palabra_es", "mot_fr", "otra_palabra_es", "autre_mot_fr"],
      "item_refs": [12, 24, 58, 91]
    }}
  ],
  "word_refs": [2, 7, 15, 29, 41, 56, 63, 78, 92]
}}

REGLAS OBLIGATORIAS:
1. 'dossiers': EXACTAMENTE 3 dossiers temáticos que cubran los 3 grandes ejes/temas que había que seguir este mes (España, mundo hispánico, Europa o geopolítica de nivel concurso CPGE).
2. 'dossiers[].name': OBLIGATORIAMENTE EN ESPAÑOL, conciso y periodístico (ej.: "Transición política y pactos en España", "Crisis migratoria en Canarias", "Tensiones geopolíticas y economía europea"). Sin emojis.
3. 'dossiers[].keywords': entre 12 y 20 palabras clave en minúsculas SIN acentos que mezclen términos EN ESPAÑOL Y EN FRANCÉS sobre ese tema (sirven para detectar automáticamente si el alumno ya tiene un dossier similar, tanto en francés como en español).
4. 'dossiers[].item_refs': entre 2 y 8 números enteros (#ref) de la lista de noticias reales por dossier, según la importancia real del tema durante el mes (más noticias para el gran tema del mes, menos para temas más puntuales). PROHIBIDO inventar números o repetir un mismo #ref en dos dossiers distintos.
5. 'word_refs': entre 8 y 10 números enteros (Vref) del léxico real del mes que correspondan a las expresiones periodísticas más útiles para una khôlle o un concurso CPGE.
"""

    last_error = None
    for model_name in GEMINI_MODELS:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={API_KEY}"
        for attempt in range(1, MAX_RETRIES_PER_MODEL + 1):
            try:
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.25,
                        "responseMimeType": "application/json",
                    },
                }
                req = urllib.request.Request(
                    endpoint,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=60) as res:
                    data = json.loads(res.read().decode("utf-8"))
                text_response = extract_gemini_response_text(data)
                parsed = parse_gemini_json(text_response)

                raw_dossiers = parsed.get("dossiers")
                raw_word_refs = parsed.get("word_refs") or []
                if not isinstance(raw_dossiers, list) or len(raw_dossiers) < 3:
                    raise ValueError(f"Nombre de dossiers invalide ({len(raw_dossiers) if isinstance(raw_dossiers, list) else 0})")

                used_news_refs = set()
                cleaned_dossiers = []
                for idx_d, d in enumerate(raw_dossiers[:3], start=1):
                    if not isinstance(d, dict):
                        continue
                    d_name = str(d.get("name") or "").strip()
                    if not d_name:
                        continue
                    raw_refs = d.get("item_refs") or []
                    resolved = []
                    for r in raw_refs:
                        try:
                            r_int = int(str(r).lstrip("#"))
                        except Exception:
                            continue
                        if r_int in news_by_ref and r_int not in used_news_refs:
                            used_news_refs.add(r_int)
                            resolved.append(news_by_ref[r_int])

                    # Tri chronologique strict : dernière actu en premier (date_iso DESC, ep_id DESC)
                    resolved.sort(
                        key=lambda x: (x["date_iso"], int(x["ep_id"]) if x["ep_id"].isdigit() else 0),
                        reverse=True,
                    )
                    resolved = resolved[:8]
                    if len(resolved) < 2:
                        raise ValueError(f"Dossier '{d_name}' a seulement {len(resolved)} info(s) valide(s) (min 2)")

                    raw_kws = d.get("keywords") or []
                    clean_kws = []
                    seen_kw = set()
                    for kw in raw_kws:
                        s_kw = str(kw or "").strip().lower()
                        if s_kw and s_kw not in seen_kw:
                            seen_kw.add(s_kw)
                            clean_kws.append(s_kw)

                    cleaned_dossiers.append({
                        "id": f"monthly_{month_key.replace('-', '_')}_d{idx_d}",
                        "name": d_name,
                        "keywords": clean_kws[:24],
                        "items": [
                            {
                                "date": it["date"],
                                "date_iso": it["date_iso"],
                                "source": it["source"],
                                "text": it["text"],
                            }
                            for it in resolved
                        ],
                    })

                if len(cleaned_dossiers) != 3:
                    raise ValueError(f"Seulement {len(cleaned_dossiers)} dossiers valides sur 3")

                # Résoudre les 8 à 10 mots clés du mois
                cleaned_words = []
                used_vrefs = set()
                for vr in raw_word_refs:
                    try:
                        v_int = int(str(vr).lstrip("Vv#"))
                    except Exception:
                        continue
                    if v_int in vocab_by_ref and v_int not in used_vrefs:
                        used_vrefs.add(v_int)
                        v = vocab_by_ref[v_int]
                        cleaned_words.append({
                            "term": v["term"],
                            "translation": v["translation"],
                            "context": v["context"],
                        })
                        if len(cleaned_words) >= 10:
                            break

                # Compléter proprement jusqu'à 8 mots minimum si Gemini en a renvoyé 6-7
                if len(cleaned_words) < 8:
                    for v in capped_vocab:
                        if v["vref"] not in used_vrefs:
                            used_vrefs.add(v["vref"])
                            cleaned_words.append({
                                "term": v["term"],
                                "translation": v["translation"],
                                "context": v["context"],
                            })
                            if len(cleaned_words) >= 8:
                                break

                pack = {
                    "id": f"monthly_pack_{month_key}",
                    "kind": "monthly",
                    "month": month_key,
                    "month_label": month_label_fr,
                    "title": "Au cas où vous l'auriez manqué…",
                    "subtitle": f"Les 3 dossiers à retenir & {len(cleaned_words)} mots clés de {month_label_fr.lower()} — coche ce que tu veux garder ou compléter.",
                    "generated_at": int(time.time()),
                    "dossiers": cleaned_dossiers,
                    "words": cleaned_words,
                }
                return pack
            except Exception as e:
                last_error = f"[{model_name} tentative {attempt}/{MAX_RETRIES_PER_MODEL}] {e}"
                print(f"    [!] Avertissement bilan mensuel {last_error}")
                time.sleep(2 * attempt)
                continue

    raise RuntimeError(f"Échec génération bilan mensuel {month_key} : {last_error}")


def ensure_monthly_pack_up_to_date(all_episodes_sorted, now_paris=None):
    """
    Le 1er de chaque mois (à partir du 1er janvier 2027 pour décembre 2026),
    génère automatiquement le pack « Au cas où vous l'auriez manqué… » du mois écoulé
    s'il n'existe pas encore dans data/monthly_packs.json.
    """
    dt = now_paris or datetime.now(PARIS_TZ)
    target_month = previous_month_key(dt)
    if target_month < FIRST_AUTO_MONTHLY_PACK:
        return None

    archive = load_monthly_packs_archive()
    if target_month in archive and os.path.exists(MONTHLY_PACK_LATEST_FILE):
        return archive[target_month]

    print(f"\n[*] Génération automatique du bilan mensuel « Au cas où vous l'auriez manqué… » ({target_month})...")
    pack = generate_monthly_recap_pack(all_episodes_sorted, target_month)
    if pack:
        write_monthly_pack_outputs(pack, archive=archive)
        print(
            f"[OK] Bilan mensuel {pack['month_label']} généré : 3 dossiers "
            f"({', '.join(d['name'] + ' [' + str(len(d['items'])) + ']' for d in pack['dossiers'])}) "
            f"+ {len(pack['words'])} mots clés."
        )
    return pack


def main():
    args = set(sys.argv[1:])

    if "--test-monthly-pack" in sys.argv:
        idx_arg = sys.argv.index("--test-monthly-pack")
        target_m = sys.argv[idx_arg + 1] if idx_arg + 1 < len(sys.argv) else "2026-11"
        print("=" * 68)
        print(f"   TEST À BLANC BILAN MENSUEL ({target_m}, SANS MODIFIER L'ARCHIVE)")
        print("=" * 68)
        existing_db = load_existing_data()
        all_eps = sort_episodes_chronologically(existing_db)
        pack = generate_monthly_recap_pack(all_eps, target_m)
        if not pack:
            print("[!] Impossible de générer un pack pour ce mois.")
            sys.exit(1)
        print(json.dumps(pack, ensure_ascii=False, indent=2))
        return

    if "--test-audio" in sys.argv:
        idx_arg = sys.argv.index("--test-audio")
        vid = sys.argv[idx_arg + 1] if idx_arg + 1 < len(sys.argv) else "17347712"
        print("=" * 68)
        print(f"   TEST À BLANC TRANSCRIPTION AUDIO GEMINI (ID {vid}, SANS MODIFIER L'ARCHIVE)")
        print("=" * 68)
        _, vtt_text, editorial_text = fetch_transcription_and_editorial(vid)
        print(f"[*] VTT RTVE actuel : {len(vtt_text)} caractères | Synopsis : {len(editorial_text)} caractères")
        audio_bytes = download_episode_audio_mp3(f"https://ztnr.rtve.es/ztnr/{vid}.m3u8")
        if not audio_bytes:
            print("[!] Échec extraction audio HLS.")
            sys.exit(1)
        print(f"[*] Audio MP3 extrait : {len(audio_bytes) // 1024} Ko")
        transcript = transcribe_audio_with_gemini(audio_bytes, f"Telediario Test {vid}", "test", vtt_text, editorial_text)
        if not transcript:
            print("[!] Échec transcription Gemini Audio.")
            sys.exit(1)
        print(f"\n[OK] Longueur transcription Gemini Audio : {len(transcript)} caractères (vs {len(vtt_text)} car. en VTT RTVE)")
        print("\n--- DÉBUT ---\n" + transcript[:600])
        print("\n--- FIN ---\n" + transcript[-600:])
        return

    if "--sync-only" in args:
        print("=" * 68)
        print("   SYNCHRONISATION PERMANENTE DE L'ÉTAT DE CLASSE (NTFY -> GIT)")
        print("=" * 68)
        sync_permanent_class_state()
        return

    if "--rebuild-split" in args:
        print("=" * 68)
        print("   RECONSTRUCTION DES ARCHIVES RAPIDES + SYNCHRO PERMANENTE")
        print("=" * 68)
        os.makedirs(DATA_DIR, exist_ok=True)
        existing_db = load_existing_data()
        all_episodes_sorted = sort_episodes_chronologically(existing_db)
        enforce_unique_importance_labels(all_episodes_sorted)
        months = write_episode_outputs(all_episodes_sorted)
        print(f"[OK] {len(all_episodes_sorted)} éditions découpées sur {len(months)} mois ({', '.join(months)}).")
        sync_permanent_class_state()
        return

    print("=" * 68)
    print("   MISE À JOUR AUTOMATIQUE DU TELEDIARIO EXPRESS CPGE (HISTORIQUE COMPLET)")
    print("=" * 68)

    os.makedirs(DATA_DIR, exist_ok=True)
    existing_db = load_existing_data()
    print(f"[*] {len(existing_db)} éditions déjà présentes dans l'archive historique.")

    catalog_episodes = fetch_rtve_catalog(limit=50)
    if not catalog_episodes:
        print("[!] Aucun épisode récupéré depuis RTVE lors de cet appel.")
        if not existing_db:
            sync_permanent_class_state()
            return
    else:
        print(f"[*] {len(catalog_episodes)} éditions trouvées sur le catalogue RTVE.")

    merged_db = dict(existing_db)
    existing_labels = {
        (ep.get("importance_label") or "").strip()
        for ep in merged_db.values()
        if ep.get("importance_label")
    }
    new_count = 0

    for ep in catalog_episodes:
        ep_id = str(ep["id"])
        cached = merged_db.get(ep_id)

        if is_valid_cached_episode(cached):
            merged_db[ep_id] = cached
            print(f"  [CACHE OK] {cached.get('title', ep['title'])} ({cached.get('date', ep['date'])}) - déjà complet.")
            continue

        print(f"\n[+] ANALYSE DE L'ÉDITION : {ep['title']} ({ep['date']}) [ID {ep_id}]")
        vtt_fallback, vtt_text, editorial_text = fetch_transcription_and_editorial(ep_id)

        # Priorité absolue à la transcription intégrale mot-à-mot depuis l'audio complet (zéro trou VTT, zéro résumé)
        transcript = ""
        audio_bytes = download_episode_audio_mp3(ep.get("hls_url", ""))
        if audio_bytes:
            print(f"    - Audio HLS extrait ({len(audio_bytes) // 1024} Ko) -> transcription mot-à-mot intégrale via Gemini...")
            transcript = transcribe_audio_with_gemini(audio_bytes, ep["title"], ep["date"], vtt_text, editorial_text)

        if not transcript:
            transcript = vtt_fallback
            if transcript:
                print(f"    - Repli sur sous-titres VTT RTVE ({len(transcript)} car.).")

        probe_start = (transcript[:140] or vtt_text[:140] or "").lower()
        if "Telediario 1" in ep["title"] and (
            "/telediario-2/" in ep.get("url", "") or "buenas noches" in probe_start
        ):
            ep["title"] = ep["title"].replace("Telediario 1", "Telediario 2")

        if transcript:
            ep["transcript"] = transcript
            print(f"    - Transcription retenue ({len(transcript)} car. | VTT RTVE: {len(vtt_text)} car. | Synopsis: {len(editorial_text)} car.).")
            try:
                ai_data = generate_ai_analysis(transcript, editorial_text, ep["title"], ep["date"], existing_labels)
                ep["summary"] = ai_data.get("summary", [])
                ep["vocabulary"] = ai_data.get("vocabulary", [])

                imp = ai_data.get("importance", "normal")
                lbl = (ai_data.get("importance_label") or "").replace("⚡", "").strip()
                if imp in ("important", "major") and lbl and lbl not in existing_labels:
                    ep["importance"] = imp
                    ep["importance_label"] = lbl
                    existing_labels.add(lbl)
                else:
                    ep["importance"] = "normal"
                    ep["importance_label"] = ""

                print(f"    - Succès IA : {len(ep['summary'])} points clés, {len(ep['vocabulary'])} termes CPGE.")
                new_count += 1
                merged_db[ep_id] = ep
            except Exception as err:
                print(f"    - Erreur Gemini : {err}")
                if cached and is_valid_cached_episode(cached):
                    merged_db[ep_id] = cached
                    print(f"    [i] Conservation de la version complète précédente en cache.")
                else:
                    print(f"    [!] Édition non publiée en l'état (pas de résumé/lexique). Elle sera retraitée au prochain passage.")
                continue
        else:
            print("    - Aucune transcription disponible pour l'instant (journal trop récent).")
            if cached and is_valid_cached_episode(cached):
                merged_db[ep_id] = cached
            else:
                print(f"    [!] Édition non publiée en l'état : en attente des sous-titres RTVE au prochain passage.")
            continue

        time.sleep(1.5)

    all_episodes_sorted = sort_episodes_chronologically(merged_db)
    enforce_unique_importance_labels(all_episodes_sorted)

    months = write_episode_outputs(all_episodes_sorted)
    sync_permanent_class_state()

    try:
        ensure_monthly_pack_up_to_date(all_episodes_sorted)
    except Exception as monthly_err:
        print(f"[!] Avertissement bilan mensuel (sera retenté au prochain passage) : {monthly_err}")

    print("\n" + "=" * 68)
    print(f"[OK] Total d'éditions conservées (sans suppression) : {len(all_episodes_sorted)}")
    print(f"[OK] Archives rapides générées : recent.json, index.json, {len(months)} mois")
    print(f"[OK] Fichier JSON actualisé : {OUTPUT_FILE}")
    print(f"[OK] Fichier JS local actualisé : {OUTPUT_JS_FILE}")
    print(f"[OK] {new_count} nouvelle(s) édition(s) enrichie(s).")
    print("=" * 68)


if __name__ == "__main__":
    main()
