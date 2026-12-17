import os
import re
import sys
import json
import random
import unicodedata
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from update_telediario import (
    sync_permanent_class_state,
    save_class_state,
    is_valid_iso_date,
    MONTHLY_PACK_LATEST_FILE,
)

PARIS_TZ = ZoneInfo("Europe/Paris")
DEFAULT_SITE_URL = "https://liampanozzolemer-dev.github.io/telediario-cpge/"
SITE_URL = (os.environ.get("SITE_URL", "").strip() or DEFAULT_SITE_URL)
if SITE_URL.endswith("//"):
    SITE_URL = DEFAULT_SITE_URL
REMINDER_TOPIC_PREFIX = "telediario_cpge_rappel_"

# 5 créneaux quotidiens (heure de Paris, gère automatiquement été/hiver)
# (slot_id, target_h, target_m, win_start_min, win_end_min, priority, tone)
REMINDER_SLOTS = [
    ("07h30", 7, 30, 7 * 60 + 0,  7 * 60 + 43, 4, "morning_1"),
    ("07h55", 7, 55, 7 * 60 + 44, 8 * 60 + 40, 4, "morning_2"),
    ("19h15", 19, 15, 18 * 60 + 45, 20 * 60 + 59, 4, "evening"),
    ("22h00", 22, 0,  21 * 60 + 30, 22 * 60 + 17, 4, "late"),
    ("22h30", 22, 30, 22 * 60 + 18, 23 * 60 + 50, 5, "final"),
]

MORNING_1_ACTIVE = [
    "☀️ Bonjour {name} ! 4 minutes de Telediario au petit-déj et ta série de {streak} {jour} passe à {next_streak} dès le matin !",
    "☕ Un café, 4 minutes d'actu espagnole, et ta flamme de {streak} {jour} est sécurisée pour toute la journée !",
    "🌅 Bien démarrer la journée, {name} : valide déjà ton {next_streak}e jour de série avant d'arriver en cours !",
    "🎧 7h30 : le Telediario matinal est prêt ! Garde tes {streak} {jour} d'affilée sans stress ce soir.",
    "🇪🇸 ¡Buenos días, {name}! 4 minutes d'espagnol ce matin pour prolonger ta série de {streak} {jour}.",
]

MORNING_2_ACTIVE = [
    "🎒 7h55 ! Juste le temps d'un Telediario en 4' avant la sonnerie pour sécuriser tes {streak} {jour} de série !",
    "🚶‍♂️ Sur le chemin de la prépa, {name} ? Enfile tes écouteurs 4 minutes et passe à {next_streak} jours de série !",
    "⏰ Petit rappel avant les cours : 4 minutes d'audio maintenant = zéro stress ce soir pour ta série de {streak} {jour} !",
    "🔥 {name}, sécurise ta flamme de {streak} {jour} dès ce matin — Mme Madrid approuve à 100 % !",
]

STREAK_MESSAGES_ACTIVE = [
    "😱 Tu n'es quand même pas en train de laisser tomber Mme Madrid… Si ? Sauve ta série de {streak} {jour} en 4 minutes !",
    "👻 N'oublie pas l'espagnol ou le fantôme de Mme Madrid viendra te hanter… Ta série de {streak} {jour} est en jeu !",
    "🕵️‍♀️ Mme Madrid a un sixième sens pour savoir qui a raté son Telediario… Ne brise pas ta série de {streak} {jour}, {name} !",
    "💀 « ¿No viste el Telediario ayer? » — Ne laisse pas Mme Madrid te poser cette question en khôlle ! Sauve tes {streak} {jour}.",
    "🥶 Sans ton Telediario aujourd'hui, ta flamme de {streak} {jour} va geler et Mme Madrid sera très déçue… 4 minutes chrono !",
    "🔥 Série de {streak} {jour} ! Ne laisse pas ta flamme s'éteindre — 4 petites minutes d'actu espagnole et c'est validé !",
    "🦉 Le hibou du Telediario te surveille, {name}… Tu es sur une série de {streak} {jour} ! Reviens vite sécuriser ta flamme.",
    "⏳ Plus que quelques heures avant minuit ! Ta série de {streak} {jour} compte sur toi. ¡Ánimo!",
    "🇪🇸 {streak} {jour} d'affilée au top, {name} ! Un petit Telediario en 4' aujourd'hui pour continuer sur ta lancée ?",
    "🚨 Alerte flamme ! {streak} {jour} d'efforts risquent de disparaître ce soir. 4 minutes d'audio et tu sauves tout !",
    "🎓 {name}, les concours se gagnent sur la régularité : déjà {streak} {jour} de suite ! Encore 4 minutes aujourd'hui.",
    "👀 Tu n'as pas oublié ton Telediario, {name}, si ? Ta série de {streak} {jour} t'attend bien sagement… pour l'instant.",
    "🔥 {streak} {jour} sans faute ! C'est déjà solide, mais {next_streak} jours ça sonne encore mieux, non ?",
    "🎧 {name}, enfile tes écouteurs 4 minutes : ta série de {streak} {jour} et ta prochaine khôlle d'espagnol te remercieront !",
    "💪 {streak} {jour} de discipline CPGE ! Ne casse pas le rythme maintenant, le journal du jour est prêt.",
    "🗣️ 4 minutes d'espagnol par jour = déjà {streak} {jour} de progrès, {name} ! Viens prolonger ta série.",
    "🕯️ Ta flamme de {streak} {jour} commence à vaciller… Un seul Telediario pour la raviver !",
    "📰 Pendant que tu scrolles, {name}, l'actu espagnole tourne ! Viens valider ton {next_streak}e jour consécutif.",
    "🏆 Série de {streak} {jour} en cours ! La classe va être jalouse si tu passes à {next_streak} aujourd'hui.",
    "⚡ {name}, 4 minutes chrono pour sauver {streak} {jour} de série. C'est plus court qu'une pause café !",
    "📚 Le jour du concours, tu te remercieras d'avoir tenu ta série de {streak} {jour}. ¡Vamos!",
    "🌟 {streak} {jour} de suite, {name} ! Les meilleurs en espagnol ne ratent jamais leurs 4 minutes quotidiennes.",
    "😎 Déjà {streak} {jour} d'affilée ! Un dernier petit effort aujourd'hui pour garder la flamme allumée.",
    "⏰ Tic-tac, {name} ! Ta série de {streak} {jour} attend son Telediario quotidien. ¡No te rindas!",
    "🔥 Pas question de tout perdre à {streak} {jour}, {name} ! Reviens 4 minutes sur le Telediario CPGE.",
    "❄️ Astuce du jour, {name} : regarde 2 Telediarios aujourd'hui pour prolonger tes {streak} {jour} ET gagner un gel de série en réserve !",
    "🎙️ 4 minutes d'espagnol authentique = 1 point de plus à l'oral ! Protège tes {streak} {jour} dès maintenant.",
    "🇪🇸 ¡No dejes para mañana el Telediario de hoy! Ta série de {streak} {jour} compte sur toi, {name}.",
]

# Messages spéciaux « grand froid » lorsqu'un élève a une série actuellement GELÉE ❄️
STREAK_MESSAGES_FROZEN = [
    "🥶 Brrr… Ta série de {streak} {jour} grelotte sous la glace, {name} ! 4 minutes de Telediario pour la dégivrer et rallumer ta flamme 🔥 !",
    "❄️ Ton gel de série t'a sauvé la mise hier, {name}, mais la banquise fond à minuit ! Viens réchauffer tes {streak} {jour} aujourd'hui.",
    "🧊 Alerte grand froid ! Ta flamme de {streak} {jour} est enfermée dans un glaçon — un seul Telediario en 4' pour briser la glace !",
    "⛄ Il fait -15°C sur ton profil CPGE, {name} ! Ne laisse pas Mme Madrid te retrouver congelé(e) en khôlle : dégivre tes {streak} {jour} 🔥",
    "🌬️ Vent glacial sur ta série de {streak} {jour} ! Un gel t'a protégé hier (il t'en reste {freezes}/3), rallume vite le feu aujourd'hui !",
    "🔥❄️ Opération dégivrage, {name} ! Transforme ton glaçon ❄️ en vraie flamme 🔥 et passe à {next_streak} jours de série !",
    "🏔️ Ta série de {streak} {jour} survit en haute montagne grâce au gel ❄️… Un petit Telediario chaud de 4 minutes pour redescendre au soleil d'Espagne 🇪🇸 !",
    "👻❄️ Même le fantôme de Mme Madrid a sorti son écharpe ! Dégivre vite ta série de {streak} {jour} avant minuit, {name} !",
    "☕ Un chocolat chaud + 4 minutes de Telediario = ta série gelée de {streak} {jour} repart à toute allure vers {next_streak} jours !",
    "🧤 Sors les moufles, {name} ! Ton gel ❄️ a bloqué ta série à {streak} {jour} — regarde un Telediario aujourd'hui pour la faire repartir !",
]

LATE_2200_ACTIVE = [
    "🌙 22h, {name} ! Plus que 2 heures avant minuit pour sauver ta série de {streak} {jour} !",
    "👻 Il est 22h et le fantôme de Mme Madrid commence à rôder… 4 minutes de Telediario pour sauver tes {streak} {jour} !",
    "🕯️ Alerte 22h ! Ta flamme de {streak} {jour} vacille dangereusement — 4 minutes avant d'aller dormir et c'est gagné !",
    "😱 Tu n'es quand même pas en train de laisser tomber Mme Madrid à 22h… Si ? Sauve ta série de {streak} {jour} !",
    "🛌 Avant de poser ton téléphone, {name} : 4 minutes de Telediario pour garder tes {streak} {jour} (et garder tes gels ❄️ intactes) !",
]

FINAL_2230_ACTIVE = [
    "🚨 DERNIER RAPPEL (22h30) ! Dans 1h30 ta série de {streak} {jour} disparaît à jamais, {name} ! 4 minutes chrono !",
    "👻 DERNIÈRE CHANCE ! À minuit ta flamme de {streak} {jour} s'éteint et le fantôme de Mme Madrid débarque !",
    "🔥 URGENCE FLAMME (22h30) : {streak} {jour} d'efforts en jeu ! Écoute 4 petites minutes avant de dormir, ¡vamos!",
    "⏰ 22h30 — Ultime rappel, {name} ! Ne gâche pas tes {streak} {jour} d'affilée maintenant !",
    "🧊 22h30 : ne gaspille pas un gel de série ❄️ alors qu'il te suffit de 4 minutes pour sauver tes {streak} {jour}, {name} !",
]

STREAK_MESSAGES_ZERO = [
    "🔥 Prêt(e) à lancer une nouvelle série, {name} ? 4 minutes de Telediario suffisent pour allumer la flamme !",
    "🇪🇸 L'actualité espagnole du jour t'attend ! Lance ton Jour 1 dès maintenant.",
    "🎧 {name}, 4 minutes d'espagnol aujourd'hui = des points en plus en khôlle demain. On démarre une série ?",
    "🦉 On reprend les bonnes habitudes, {name} ? Le Telediario en 4' du jour est prêt avec son lexique CPGE !",
    "🚀 Le meilleur moment pour commencer une série, c'était hier. Le deuxième meilleur, c'est maintenant !",
    "📰 Les titres du jour en Espagne sont en ligne, {name} ! Viens allumer ta première flamme 🔥",
    "💡 Un seul journal de 4 minutes pour relancer la machine. ¡Vamos a por ello!",
    "🎯 Objectif du jour : 1 Telediario, 5 mots de vocabulaire, 1 flamme allumée !",
    "👻 N'oublie pas l'espagnol ou le fantôme de Mme Madrid viendra te hanter… Lance ta série dès aujourd'hui !",
    "❄️ Bonus : tu as déjà {freezes} gel(s) de série en réserve ! Allume ton Jour 1 dès aujourd'hui, {name} !",
]


def slugify_student_name(name):
    normalized = unicodedata.normalize("NFD", str(name or "").strip().lower())
    without_accents = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", without_accents).strip("-")
    return slug or "eleve"


def collect_student_streak_dates(state, student_name, bucket):
    dates = set(d for d in (bucket.get("streak_dates") or []) if is_valid_iso_date(d))
    for viewers in (state.get("views") or {}).values():
        if not isinstance(viewers, dict):
            continue
        entry = viewers.get(student_name)
        if isinstance(entry, dict) and entry.get("seen") and is_valid_iso_date(entry.get("date", "")):
            dates.add(entry["date"].strip())
    return sorted(dates)


def compute_streak(dates_list, today_dt, frozen_dates=None):
    active_set = {d for d in (dates_list or []) if is_valid_iso_date(d)}
    frozen_set = {d for d in (frozen_dates or []) if is_valid_iso_date(d) and d not in active_set}
    protected_set = active_set | frozen_set

    today_str = today_dt.strftime("%Y-%m-%d")
    yesterday_str = (today_dt - timedelta(days=1)).strftime("%Y-%m-%d")

    done_today = today_str in active_set
    if done_today:
        cursor = today_dt
    elif yesterday_str in protected_set:
        cursor = today_dt - timedelta(days=1)
    else:
        return 0, False, False

    streak = 0
    while cursor.strftime("%Y-%m-%d") in protected_set:
        c_str = cursor.strftime("%Y-%m-%d")
        # Un jour gelé bloque et protège la série SANS incrémenter le compteur !
        if c_str in active_set:
            streak += 1
        cursor -= timedelta(days=1)

    is_frozen = (not done_today) and (streak > 0) and (yesterday_str in frozen_set)
    return streak, done_today, is_frozen


def detect_active_slot(now_paris, force_manual=False):
    now_min = now_paris.hour * 60 + now_paris.minute
    for slot_id, target_h, target_m, start_min, end_min, prio, tone in REMINDER_SLOTS:
        if start_min <= now_min <= end_min:
            target_dt = now_paris.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
            return {
                "id": slot_id,
                "target_dt": target_dt,
                "priority": prio,
                "tone": tone,
            }
    if force_manual:
        return {
            "id": f"manual-{now_paris.strftime('%H%M')}",
            "target_dt": now_paris,
            "priority": 4,
            "tone": "evening",
        }
    return None


def choose_message_pool(streak, tone, is_frozen=False):
    if is_frozen and streak > 0:
        return STREAK_MESSAGES_FROZEN
    if streak <= 0:
        return STREAK_MESSAGES_ZERO
    if tone == "morning_1":
        return MORNING_1_ACTIVE + STREAK_MESSAGES_ACTIVE[:5]
    if tone == "morning_2":
        return MORNING_2_ACTIVE + STREAK_MESSAGES_ACTIVE[:5]
    if tone == "late":
        return LATE_2200_ACTIVE + STREAK_MESSAGES_ACTIVE[:6]
    if tone == "final":
        return FINAL_2230_ACTIVE
    return STREAK_MESSAGES_ACTIVE


def send_ntfy_push(topic, title, body, priority=4, tags=None, delay_unix=None):
    base_url = SITE_URL.rstrip("/") + "/"
    payload = {
        "topic": topic,
        "title": title,
        "message": body,
        "tags": tags or ["es"],
        "priority": int(priority),
        "click": base_url,
        "icon": base_url + "icon-192.png",
        "actions": [
            {
                "action": "view",
                "label": "🎧 Ouvrir Telediario",
                "url": base_url,
                "clear": True,
            }
        ],
    }
    if delay_unix:
        payload["delay"] = str(int(delay_unix))

    def _post(data_dict):
        req = urllib.request.Request(
            "https://ntfy.sh/",
            data=json.dumps(data_dict, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status

    try:
        return _post(payload)
    except urllib.error.HTTPError as e:
        # Si jamais delay est refusé par ntfy, retenter immédiatement sans delay
        if "delay" in payload:
            print(f"    [!] ntfy delay refusé (HTTP {e.code}), envoi immédiat en repli...")
            payload.pop("delay", None)
            return _post(payload)
        raise


def load_latest_monthly_pack():
    if not os.path.exists(MONTHLY_PACK_LATEST_FILE):
        return None
    try:
        with open(MONTHLY_PACK_LATEST_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("id") and isinstance(data.get("dossiers"), list):
            return data
    except Exception as e:
        print(f"[!] Erreur lecture {MONTHLY_PACK_LATEST_FILE} : {e}")
    return None


def send_monthly_pack_notification_if_due(state, now_paris, force_monthly=False):
    """
    Le 1er du mois à 19h30 (heure de Paris), notifie TOUTE la classe (même sans l'option Push cochée)
    qu'un nouveau bilan « Au cas où vous l'auriez manqué… » est disponible.
    Protégé par state['notified_monthly_packs'] pour ne partir strictement qu'une seule fois par mois.
    """
    pack = load_latest_monthly_pack()
    if not pack:
        return 0

    pack_id = str(pack.get("id") or "").strip()
    if not pack_id:
        return 0

    notified_list = state.setdefault("notified_monthly_packs", [])
    if not force_monthly and pack_id in notified_list:
        return 0

    now_min = now_paris.hour * 60 + now_paris.minute
    # Fenêtre d'envoi soir : dès 18h20 Paris (planifié exactement à 19h30 via ntfy delay) jusqu'à 22h59
    if not force_monthly and not (18 * 60 + 20 <= now_min <= 22 * 60 + 59):
        print(f"[INFO] Bilan mensuel {pack_id} prêt — en attente du créneau 19h30 (Paris) pour notifier la classe.")
        return 0

    target_dt = now_paris.replace(hour=19, minute=30, second=0, microsecond=0)
    delta_sec = int(target_dt.timestamp()) - int(now_paris.timestamp())
    delay_unix = int(target_dt.timestamp()) if (not force_monthly and 15 <= delta_sec <= 4500) else None

    # Envoyer à TOUTE la classe (roster + étudiants connus), même sans push_reminders coché
    roster_names = []
    seen_lower = set()
    for n in list(state.get("roster") or []) + list((state.get("students") or {}).keys()):
        clean = str(n or "").strip()
        if clean and clean.lower() not in seen_lower:
            seen_lower.add(clean.lower())
            roster_names.append(clean)

    month_label = str(pack.get("month_label") or pack.get("month") or "du mois").strip()
    dossiers = pack.get("dossiers") or []
    words = pack.get("words") or []
    dossier_names = [str(d.get("name") or "").strip() for d in dossiers if isinstance(d, dict) and d.get("name")]
    preview = " • ".join(dossier_names[:3])

    title = f"📰 Au cas où vous l'auriez manqué — {month_label} !"
    sent_count = 0

    print(
        f"[*] Envoi du bilan mensuel {pack_id} à toute la classe ({len(roster_names)} élèves, "
        f"{'planifié à 19h30 Paris' if delay_unix else 'envoi immédiat'})..."
    )

    for student_name in roster_names:
        topic = f"{REMINDER_TOPIC_PREFIX}{slugify_student_name(student_name)}"
        body = (
            f"Coucou {student_name} ! Le bilan de {month_label.lower()} est prêt : "
            f"{len(dossiers)} dossiers incontournables"
            + (f" ({preview})" if preview else "")
            + f" + {len(words)} mots clés à ajouter en 1 clic !"
        )
        try:
            send_ntfy_push(
                topic=topic,
                title=title,
                body=body,
                priority=4,
                tags=["es"],
                delay_unix=delay_unix,
            )
            sent_count += 1
            print(f"  [MONTHLY SENT] {student_name} -> {topic} (delay={delay_unix})")
        except Exception as err:
            print(f"  [!] Erreur envoi bilan mensuel pour {student_name} : {err}")

    if sent_count > 0 or not roster_names:
        if pack_id not in notified_list:
            notified_list.append(pack_id)
        save_class_state(state)
        print(f"[OK] Notification mensuelle {pack_id} envoyée à {sent_count} élève(s) et marquée comme traitée.")
    return sent_count


def main():
    args = set(sys.argv[1:])
    event_name = os.environ.get("GITHUB_EVENT_NAME", "").strip()
    scheduled_only = "--scheduled-only" in args
    force_manual = (not scheduled_only) and (("--force" in args) or (event_name == "workflow_dispatch"))
    force_monthly = "--force-monthly" in args

    now_paris = datetime.now(PARIS_TZ)
    today_str = now_paris.strftime("%Y-%m-%d")
    slot = detect_active_slot(now_paris, force_manual=force_manual)

    print(f"[*] Heure Paris actuelle : {now_paris.strftime('%Y-%m-%d %H:%M:%S')} (event={event_name or 'local'})")

    # Vérifier d'abord si une notification mensuelle (19h30 Paris) est due, même hors créneau de série
    pending_pack = load_latest_monthly_pack()
    if not slot:
        if pending_pack:
            state = sync_permanent_class_state()
            send_monthly_pack_notification_if_due(state, now_paris, force_monthly=force_monthly)
        else:
            print("[SKIP] Hors fenêtre de rappel (créneaux : 07h30, 07h55, 19h15, 22h00, 22h30). Aucun envoi.")
        return

    state = sync_permanent_class_state()
    send_monthly_pack_notification_if_due(state, now_paris, force_monthly=force_monthly)
    students = state.get("students", {})
    sent_count = 0

    now_ts = int(now_paris.timestamp())
    target_ts = int(slot["target_dt"].timestamp())
    # Planification exacte à la seconde près via ntfy delay si on est entre 15s et 45min avant l'heure cible
    delay_unix = target_ts if (not force_manual and 15 <= (target_ts - now_ts) <= 2700) else None
    slot_key = f"{today_str}:{slot['id']}"

    print(
        f"[*] Créneau actif : {slot['id']} (priorité {slot['priority']}, "
        f"{'planifié à ' + slot['target_dt'].strftime('%H:%M') if delay_unix else 'envoi immédiat'})"
    )

    for student_name, bucket in students.items():
        if not isinstance(bucket, dict):
            continue
        if not bucket.get("push_reminders"):
            continue

        # Garder uniquement les créneaux envoyés aujourd'hui
        raw_slots = bucket.get("sent_push_slots")
        if not isinstance(raw_slots, list):
            raw_slots = []
        today_slots = [s for s in raw_slots if isinstance(s, str) and s.startswith(f"{today_str}:")]

        if not force_manual and slot_key in today_slots:
            print(f"[SKIP] {student_name} déjà notifié pour le créneau {slot['id']} aujourd'hui.")
            continue

        all_dates = collect_student_streak_dates(state, student_name, bucket)
        frozen_dates = [d for d in (bucket.get("frozen_dates") or []) if is_valid_iso_date(d)]
        freezes_left = int(bucket.get("freezes", 0) or 0)
        streak, done_today, is_frozen = compute_streak(all_dates, now_paris, frozen_dates=frozen_dates)
        if done_today and not force_manual:
            print(f"[OK] {student_name} a déjà validé son Telediario aujourd'hui (série : {streak} j).")
            continue

        pool = choose_message_pool(streak, slot["tone"], is_frozen=is_frozen)
        last_msg = bucket.get("last_push_msg_text", "")
        candidates = [m for m in pool if m != last_msg] or pool
        chosen_template = random.choice(candidates)

        jour = "jours" if streak > 1 else "jour"
        msg = chosen_template.format(
            name=student_name,
            streak=streak,
            next_streak=streak + 1,
            jour=jour,
            freezes=freezes_left,
        )

        if is_frozen and streak > 0:
            if slot["tone"] == "final":
                title = f"🥶 {student_name} — La glace fond à minuit ({streak} {jour}) !"
            else:
                title = f"❄️ {student_name} — Dégivre ta série de {streak} {jour} !"
        elif slot["tone"] == "final" and streak > 0:
            title = f"🚨 {student_name} — Dernier rappel ({streak} {jour}) !"
        elif streak > 0:
            title = f"🔥 {student_name} — Série de {streak} {jour} !"
        else:
            title = f"🔥 {student_name} — Allume ta flamme Telediario !"

        topic = f"{REMINDER_TOPIC_PREFIX}{slugify_student_name(student_name)}"
        try:
            send_ntfy_push(
                topic=topic,
                title=title,
                body=msg,
                priority=slot["priority"],
                tags=["es", "snowflake"] if (is_frozen and streak > 0) else ["es"],
                delay_unix=delay_unix,
            )
            if slot_key not in today_slots:
                today_slots.append(slot_key)
            bucket["sent_push_slots"] = today_slots
            bucket["last_push_date"] = today_str
            bucket["last_push_msg_text"] = chosen_template
            sent_count += 1
            print(
                f"[SENT] Rappel {slot['id']} envoyé à {student_name} "
                f"(topic={topic}, prio={slot['priority']}, série={streak} j, delay={delay_unix})."
            )
        except Exception as err:
            print(f"[!] Erreur envoi rappel pour {student_name} : {err}")

    save_class_state(state)
    print(f"[DONE] {sent_count} rappel(s) envoyé(s) pour le créneau {slot['id']}.")


if __name__ == "__main__":
    main()
