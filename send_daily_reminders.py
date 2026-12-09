import os
import re
import json
import random
import unicodedata
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from update_telediario import sync_permanent_class_state, save_class_state

PARIS_TZ = ZoneInfo("Europe/Paris")
SITE_URL = os.environ.get("SITE_URL", "").strip()
REMINDER_TOPIC_PREFIX = "telediario_cpge_rappel_"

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
]


def slugify_student_name(name):
    normalized = unicodedata.normalize("NFD", str(name or "").strip().lower())
    without_accents = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", without_accents).strip("-")
    return slug or "eleve"


def compute_streak(dates_list, today_dt):
    valid = sorted({d for d in (dates_list or []) if re.match(r"^\d{4}-\d{2}-\d{2}$", str(d))})
    dates_set = set(valid)
    today_str = today_dt.strftime("%Y-%m-%d")
    yesterday_str = (today_dt - timedelta(days=1)).strftime("%Y-%m-%d")

    done_today = today_str in dates_set
    if done_today:
        cursor = today_dt
    elif yesterday_str in dates_set:
        cursor = today_dt - timedelta(days=1)
    else:
        return 0, False

    streak = 0
    while cursor.strftime("%Y-%m-%d") in dates_set:
        streak += 1
        cursor -= timedelta(days=1)
    return streak, done_today


def send_ntfy_push(topic, title, body, tags=None):
    payload = {
        "topic": topic,
        "title": title,
        "message": body,
        "tags": tags or ["es"],
        "priority": 4,
    }
    if SITE_URL:
        base_url = SITE_URL.rstrip("/") + "/"
        payload["click"] = base_url
        payload["icon"] = base_url + "icon-192.png"
    req = urllib.request.Request(
        "https://ntfy.sh/",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status


def main():
    state = sync_permanent_class_state()
    now_paris = datetime.now(PARIS_TZ)
    today_str = now_paris.strftime("%Y-%m-%d")
    students = state.get("students", {})
    sent_count = 0

    for student_name, bucket in students.items():
        if not isinstance(bucket, dict):
            continue
        if not bucket.get("push_reminders"):
            continue
        if bucket.get("last_push_date") == today_str:
            print(f"[SKIP] {student_name} déjà notifié aujourd'hui.")
            continue

        streak, done_today = compute_streak(bucket.get("streak_dates", []), now_paris)
        if done_today:
            print(f"[OK] {student_name} a déjà validé son Telediario aujourd'hui (série : {streak} j).")
            continue

        pool = STREAK_MESSAGES_ACTIVE if streak > 0 else STREAK_MESSAGES_ZERO
        last_idx = bucket.get("last_push_msg_idx", -1)
        candidates = [i for i in range(len(pool)) if i != last_idx] or [0]
        chosen_idx = random.choice(candidates)
        jour = "jours" if streak > 1 else "jour"
        msg = pool[chosen_idx].format(
            name=student_name,
            streak=streak,
            next_streak=streak + 1,
            jour=jour,
        )

        title = (
            f"🔥 {student_name} — Série de {streak} {jour} !"
            if streak > 0
            else f"🔥 {student_name} — Allume ta flamme Telediario !"
        )
        topic = f"{REMINDER_TOPIC_PREFIX}{slugify_student_name(student_name)}"
        try:
            send_ntfy_push(topic, title, msg, tags=["es"])
            bucket["last_push_date"] = today_str
            bucket["last_push_msg_idx"] = chosen_idx
            sent_count += 1
            print(f"[SENT] Rappel envoyé à {student_name} (topic={topic}, série={streak} j).")
        except Exception as err:
            print(f"[!] Erreur envoi rappel pour {student_name} : {err}")

    save_class_state(state)
    print(f"[DONE] {sent_count} rappel(s) quotidien(s) envoyé(s).")


if __name__ == "__main__":
    main()
