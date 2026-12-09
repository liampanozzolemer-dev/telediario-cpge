const SW_VERSION = "telediario-cpge-v2";
const ARCHIVE_CACHE = "telediario-months-v2";
const IDB_NAME = "TelediarioPermanentDB";
const IDB_STORE = "kv";

const SW_STREAK_MESSAGES_ACTIVE = [
  "😱 Tu n'es quand même pas en train de laisser tomber Mme Madrid… Si ? Sauve ta série de {streak} {jour} en 4 minutes !",
  "👻 N'oublie pas l'espagnol ou le fantôme de Mme Madrid viendra te hanter… Ta série de {streak} {jour} est en jeu !",
  "🕵️‍♀️ Mme Madrid a un sixième sens pour savoir qui a raté son Telediario… Ne brise pas ta série de {streak} {jour}{nameSuffix} !",
  "💀 « ¿No viste el Telediario ayer? » — Ne laisse pas Mme Madrid te poser cette question en khôlle ! Sauve tes {streak} {jour}.",
  "🥶 Sans ton Telediario aujourd'hui, ta flamme de {streak} {jour} va geler et Mme Madrid sera très déçue… 4 minutes chrono !",
  "🔥 Série de {streak} {jour} ! Ne laisse pas ta flamme s'éteindre — 4 petites minutes d'actu espagnole et c'est validé !",
  "🦉 Le hibou du Telediario te surveille{nameSuffix}… Tu es sur une série de {streak} {jour} ! Reviens vite sécuriser ta flamme.",
  "⏳ Plus que quelques heures avant minuit ! Ta série de {streak} {jour} compte sur toi. ¡Ánimo!",
  "🇪🇸 {streak} {jour} d'affilée au top{nameSuffix} ! Un petit Telediario en 4' aujourd'hui pour continuer sur ta lancée ?",
  "🚨 Alerte flamme ! {streak} {jour} d'efforts risquent de disparaître ce soir. 4 minutes d'audio et tu sauves tout !",
  "🎓 {namePrefix}les concours se gagnent sur la régularité : déjà {streak} {jour} de suite ! Encore 4 minutes aujourd'hui.",
  "👀 Tu n'as pas oublié ton Telediario{nameSuffix}, si ? Ta série de {streak} {jour} t'attend bien sagement… pour l'instant.",
  "🔥 {streak} {jour} sans faute ! C'est déjà solide, mais {next} jours ça sonne encore mieux, non ?",
  "🎧 {namePrefix}enfile tes écouteurs 4 minutes : ta série de {streak} {jour} et ta prochaine khôlle d'espagnol te remercieront !",
  "💪 {streak} {jour} de discipline CPGE ! Ne casse pas le rythme maintenant, le journal du jour est prêt.",
  "🗣️ 4 minutes d'espagnol par jour = déjà {streak} {jour} de progrès{nameSuffix} ! Viens prolonger ta série.",
  "🕯️ Ta flamme de {streak} {jour} commence à vaciller… Un seul Telediario pour la raviver !",
  "📰 Pendant que tu scrolles{nameSuffix}, l'actu espagnole tourne ! Viens valider ton {next}e jour consécutif.",
  "🏆 Série de {streak} {jour} en cours ! La classe va être jalouse si tu passes à {next} aujourd'hui.",
  "⚡ {namePrefix}4 minutes chrono pour sauver {streak} {jour} de série. C'est plus court qu'une pause café !",
  "📚 Le jour du concours, tu te remercieras d'avoir tenu ta série de {streak} {jour}. ¡Vamos!",
  "🌟 {streak} {jour} de suite{nameSuffix} ! Les meilleurs en espagnol ne ratent jamais leurs 4 minutes quotidiennes.",
  "😎 Déjà {streak} {jour} d'affilée ! Un dernier petit effort aujourd'hui pour garder la flamme allumée.",
  "⏰ Tic-tac{nameSuffix} ! Ta série de {streak} {jour} attend son Telediario quotidien. ¡No te rindas!",
  "🔥 Pas question de tout perdre à {streak} {jour}{nameSuffix} ! Reviens 4 minutes sur le Telediario CPGE."
];

const SW_STREAK_MESSAGES_ZERO = [
  "🔥 Prêt(e) à lancer une nouvelle série{nameSuffix} ? 4 minutes de Telediario suffisent pour allumer la flamme !",
  "🇪🇸 L'actualité espagnole du jour t'attend ! Lance ton Jour 1 dès maintenant.",
  "🎧 {namePrefix}4 minutes d'espagnol aujourd'hui = des points en plus en khôlle demain. On démarre une série ?",
  "🦉 On reprend les bonnes habitudes{nameSuffix} ? Le Telediario en 4' du jour est prêt avec son lexique CPGE !",
  "🚀 Le meilleur moment pour commencer une série, c'était hier. Le deuxième meilleur, c'est maintenant !",
  "📰 Les titres du jour en Espagne sont en ligne{nameSuffix} ! Viens allumer ta première flamme 🔥",
  "💡 Un seul journal de 4 minutes pour relancer la machine. ¡Vamos a por ello!",
  "🎯 Objectif du jour : 1 Telediario, 5 mots de vocabulaire, 1 flamme allumée !"
];

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== ARCHIVE_CACHE)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Ne jamais intercepter les flux tiers (RTVE, HLS, ntfy, CDN)
  if (url.origin !== self.location.origin) return;

  // Archives mensuelles : cache-first puis mise à jour en arrière-plan
  if (url.pathname.includes("/data/months/")) {
    event.respondWith(
      caches.open(ARCHIVE_CACHE).then(async (cache) => {
        const cached = await cache.match(req);
        const netPromise = fetch(req).then((res) => {
          if (res && res.ok) cache.put(req, res.clone());
          return res;
        }).catch(() => cached);
        return cached || netPromise;
      })
    );
    return;
  }

  // Icônes : cache-first
  if (url.pathname.endsWith("icon-192.png") || url.pathname.endsWith("icon-512.png") || url.pathname.endsWith("icon.svg")) {
    event.respondWith(
      caches.open(ARCHIVE_CACHE).then((cache) =>
        cache.match(req).then((cached) => cached || fetch(req).then((res) => {
          if (res && res.ok) cache.put(req, res.clone());
          return res;
        }))
      )
    );
  }
});

function openIdb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(IDB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(IDB_STORE)) {
        db.createObjectStore(IDB_STORE);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function idbGet(key) {
  try {
    const db = await openIdb();
    return await new Promise((resolve) => {
      const tx = db.transaction(IDB_STORE, "readonly");
      const req = tx.objectStore(IDB_STORE).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    });
  } catch (e) {
    return null;
  }
}

async function idbSet(key, val) {
  try {
    const db = await openIdb();
    await new Promise((resolve) => {
      const tx = db.transaction(IDB_STORE, "readwrite");
      tx.objectStore(IDB_STORE).put(val, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
  } catch (e) {}
}

function localIsoDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function computeStreakFromDates(dates) {
  const set = new Set((dates || []).filter((x) => /^\d{4}-\d{2}-\d{2}$/.test(x)));
  const now = new Date();
  const today = localIsoDate(now);
  const yestDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const yesterday = localIsoDate(yestDate);

  const doneToday = set.has(today);
  let cursor = doneToday ? new Date(now.getFullYear(), now.getMonth(), now.getDate()) : (set.has(yesterday) ? yestDate : null);
  if (!cursor) return { streak: 0, doneToday: false };

  let streak = 0;
  while (set.has(localIsoDate(cursor))) {
    streak++;
    cursor = new Date(cursor.getFullYear(), cursor.getMonth(), cursor.getDate() - 1);
  }
  return { streak, doneToday };
}

async function checkAndNotifyBackground() {
  const meta = await idbGet("reminder_meta");
  if (!meta || !meta.enabled) return;

  const now = new Date();
  const today = localIsoDate(now);
  if (meta.lastNotifiedDate === today) return;

  const [remH, remM] = String(meta.hour || "19:00").split(":").map(Number);
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const remMin = (isNaN(remH) ? 19 : remH) * 60 + (isNaN(remM) ? 0 : remM);
  if (nowMin < remMin) return;

  const { streak, doneToday } = computeStreakFromDates(meta.streakDates || []);
  if (doneToday) return;

  const pool = streak > 0 ? SW_STREAK_MESSAGES_ACTIVE : SW_STREAK_MESSAGES_ZERO;
  const lastIdx = typeof meta.lastMsgIdx === "number" ? meta.lastMsgIdx : -1;
  let idx = Math.floor(Math.random() * pool.length);
  if (pool.length > 1 && idx === lastIdx) idx = (idx + 1) % pool.length;

  const cleanName = String(meta.student || "").trim();
  const jour = streak > 1 ? "jours" : "jour";
  let body = pool[idx]
    .replace(/\{streak\}/g, String(streak))
    .replace(/\{next\}/g, String(streak + 1))
    .replace(/\{jour\}/g, jour)
    .replace(/\{nameSuffix\}/g, cleanName ? `, ${cleanName}` : "");
  body = cleanName
    ? body.replace(/\{namePrefix\}/g, `${cleanName}, `)
    : body.replace(/\{namePrefix\}(.)/g, (_, ch) => ch.toUpperCase());

  const title = streak > 0
    ? (cleanName ? `🔥 ${cleanName} — Série de ${streak} ${jour} !` : `🔥 Série de ${streak} ${jour} — Telediario CPGE`)
    : (cleanName ? `🔥 ${cleanName} — Allume ta flamme Telediario !` : "🔥 Allume ta flamme — Telediario CPGE");

  await self.registration.showNotification(title, {
    body,
    icon: "./icon-192.png",
    badge: "./icon-192.png",
    tag: "telediario-daily-streak",
    renotify: true,
    vibrate: [120, 60, 120],
    data: { url: "./index.html" }
  });

  meta.lastNotifiedDate = today;
  meta.lastMsgIdx = idx;
  await idbSet("reminder_meta", meta);
}

self.addEventListener("periodicsync", (event) => {
  if (event.tag === "telediario-daily-reminder") {
    event.waitUntil(checkAndNotifyBackground());
  }
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "SHOW_STREAK_NOTIFICATION") {
    event.waitUntil(
      self.registration.showNotification(data.title || "🔥 Telediario CPGE", {
        body: data.body || "4 minutes d'actualité espagnole pour garder ta série !",
        icon: "./icon-192.png",
        badge: "./icon-192.png",
        tag: data.tag || "telediario-daily-streak",
        renotify: true,
        vibrate: [120, 60, 120],
        data: { url: "./index.html" }
      })
    );
  }
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ("focus" in client) return client.focus();
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow("./index.html");
      }
    })
  );
});
