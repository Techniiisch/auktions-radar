"use strict";
// Auktions-Radar – Anzeige. Rechnet Max-Gebot mit den lokalen Einstellungen neu
// (gleiche Formel wie scanner/auswertung.py). VK nur aus eigenen Richtpreisen.

const SEITE = 60;
const MAX_ALTER_STD = 6;
const SPEICHER = "auktions-radar.einstellungen";
const ZUSTAND = "auktions-radar.ansicht";

const $ = (s) => document.querySelector(s);
const eur = (n) => (n == null || isNaN(n)) ? "–" : n.toLocaleString("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

let daten = null, regeln = null, angezeigt = SEITE;
let ohnePreis = null;          // Auktionen ohne Richtpreis – werden erst bei Bedarf geladen
let ohnePreisLaedt = false;
let ansicht = { tab: "versand", ampel: ["gruen", "gelb"], suche: "", sort: "ende" };
try { Object.assign(ansicht, JSON.parse(localStorage.getItem(ZUSTAND) || "{}")); } catch (_) {}
if (!["ende", "luft"].includes(ansicht.sort)) ansicht.sort = "ende";  // alte Sortierung "gewinn" entfernt

// ---------- Einstellungen ----------
function standard() {
  const k = regeln?.kalkulation || {};
  return {
    modus: k.modus_standard || "privat",
    mindestgewinn_eur: k.mindestgewinn_eur ?? 40,
    risiko_prozent: k.risiko_prozent ?? 5,
    bastler_risiko_prozent: regeln?.bastlerware?.risiko_prozent ?? 20,
    verpackung_eur: k.verpackung_eur ?? 3,
  };
}
function einstellungen() {
  let e = {};
  try { e = JSON.parse(localStorage.getItem(SPEICHER) || "{}"); } catch (_) {}
  return { ...standard(), ...e };
}

// ---------- Kalkulation (Spiegel von auswertung.kalkuliere) ----------
function kalkuliere(a, e, abholung) {
  const k0 = a.kalkulation;
  if (!k0) return null;
  const k = regeln.kalkulation;
  const vk = k0.vk, reparatur = k0.reparatur || 0;
  const versand = abholung ? 0 : k0.versand;
  const gebuehrP = e.modus === "privat" ? k.gebuehr_privat_prozent : k.gebuehr_gewerblich_prozent;
  const risikoP = a.bastler ? e.bastler_risiko_prozent : e.risiko_prozent;
  const gebuehr = vk * gebuehrP / 100 + k.gebuehr_fix_eur;
  const erloes = vk - gebuehr - e.verpackung_eur - vk * risikoP / 100 - reparatur;
  const mindest = e.mindestgewinn_eur;
  let maxEinkauf, ust = () => 0;
  if (e.modus === "regel_25a") {
    const p = k.ust_25a_prozent ?? 19, s = p / (100 + p);
    maxEinkauf = (erloes - s * vk - mindest) / (1 - s);
    ust = (ek) => Math.max(0, (vk - ek) * s);
  } else {
    maxEinkauf = erloes - mindest;
  }
  const maxGebot = Math.max(0, Math.floor(maxEinkauf - versand));
  const ekMax = maxGebot + versand;
  return { vk, versand, maxGebot, gewinnBeiMax: erloes - ekMax - ust(ekMax) };
}
function ampel(gebot, maxGebot) {
  if (maxGebot <= 0) return "rot";
  const g = regeln?.ampel?.gruen_bis_prozent ?? 85;
  if (gebot <= maxGebot * g / 100) return "gruen";
  return gebot <= maxGebot ? "gelb" : "rot";
}

// ---------- Hilfen ----------
function restzeit(ende) {
  const ms = new Date(ende) - Date.now();
  if (ms <= 0) return { text: "beendet", knapp: true };
  const m = Math.floor(ms / 60000), h = Math.floor(m / 60);
  const text = h >= 1 ? `${h} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`;
  return { text, knapp: ms < 2 * 3600 * 1000 };
}
function vor(iso) {
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  if (m < 1) return "gerade eben";
  if (m < 60) return `vor ${m} min`;
  return `vor ${Math.floor(m / 60)} h ${m % 60} min`;
}
function el(tag, attrs = {}, ...kinder) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const c of kinder.flat()) if (c != null) n.append(c);
  return n;
}
// eBay liefert Bilder in vielen Größen (s-l140 … s-l1600). Für 72-px-Vorschaubilder reicht s-l140.
const kleinesBild = (u) => u ? u.replace(/\/s-l\d+(\.\w+)(\?.*)?$/, "/s-l140$1") : u;
const sichereUrl = (u) => (typeof u === "string" && /^https:\/\/([a-z0-9-]+\.)*(ebay\.de|ebay\.com|ebayimg\.com)\//i.test(u)) ? u : null;
// Link zur Auktion: kurze Form aus der Artikelnummer ("v1|123456|0" -> /itm/123456).
// Die Original-URL mit "?hash=…" öffnet die eBay-App am iPhone teils nicht. Sie dient nur als Notlösung.
function ebayLink(a) {
  const nr = String(a.id || "").split("|")[1] || String(a.id || "");
  if (/^\d+$/.test(nr)) return `https://www.ebay.de/itm/${nr}`;
  const u = sichereUrl(a.url);
  return u ? u.split("?")[0] : null;
}

// ---------- Aufbereitung ----------
function aufbereiten() {
  const e = einstellungen();
  const abholung = ansicht.tab === "abholung";
  return [...(daten?.auktionen || []), ...(ohnePreis || [])]
    .filter((a) => abholung ? a.abholung_moeglich : a.versand_moeglich)
    .filter((a) => new Date(a.ende) > Date.now())
    .map((a) => {
      const k = kalkuliere(a, e, abholung);
      return { a, k, farbe: k ? ampel(a.gebot, k.maxGebot) : "grau" };
    });
}

function render() {
  const alle = aufbereiten();
  const zaehler = { gruen: 0, gelb: 0, rot: 0, grau: 0 };
  alle.forEach((x) => zaehler[x.farbe]++);
  document.querySelectorAll(".chip[data-ampel]").forEach((c) => {
    c.classList.toggle("an", ansicht.ampel.includes(c.dataset.ampel));
    const f = c.dataset.ampel;
    // Ohne-Preis-Zahl kommt aus den Kopfdaten, solange die Datei nicht geladen ist
    c.querySelector("b").textContent = (f === "grau" && !ohnePreis) ? (daten?.ohne_preis?.[ansicht.tab] ?? "") : zaehler[f];
  });
  document.querySelectorAll(".ansicht button").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.ansicht === ansicht.tab)));

  const q = ansicht.suche.trim().toLowerCase();
  let liste = alle.filter((x) => ansicht.ampel.includes(x.farbe))
    .filter((x) => !q || x.a.titel.toLowerCase().includes(q) || (x.a.geraet || "").toLowerCase().includes(q));
  const sortierer = {
    ende: (x, y) => new Date(x.a.ende) - new Date(y.a.ende),
    luft: (x, y) => ((y.k?.maxGebot ?? -1e9) - y.a.gebot) - ((x.k?.maxGebot ?? -1e9) - x.a.gebot),
  };
  liste.sort(sortierer[ansicht.sort] || sortierer.ende);

  const main = $("#liste");
  main.replaceChildren();
  if (!daten) { main.append(el("p", { class: "leer" }, "Lade Daten …")); return; }
  if (!liste.length) { main.append(el("p", { class: "leer" }, "Keine passenden Auktionen.")); }
  liste.slice(0, angezeigt).forEach((x) => main.append(karte(x)));
  $("#mehr").hidden = liste.length <= angezeigt;
  $("#mehr").textContent = `Mehr anzeigen (${liste.length - angezeigt} weitere)`;
}

function karte({ a, k, farbe }) {
  const rest = restzeit(a.ende);
  const bild = kleinesBild(sichereUrl(a.bild));
  const url = ebayLink(a);
  const marken = [];
  if (a.geraet) marken.push(el("span", { class: "marke" }, a.geraet + varianteText(a.variante)));
  if (a.variante_unklar?.length) marken.push(el("span", { class: "marke warn" }, "Variante unklar"));
  if (a.bastler) marken.push(el("span", { class: "marke bastler" }, a.schaden_unklar ? "Bastler · Schaden unklar" : "Bastler"));
  if (a.nur_abholung) marken.push(el("span", { class: "marke" }, "Nur Abholung"));
  if (a.im_letzten_scan === false) marken.push(el("span", { class: "marke warn" }, "nicht im letzten Scan"));

  const zahlen = k ? el("div", { class: "zahlen" },
    el("div", { class: "zahl" }, el("small", {}, `Gebot · ${a.gebote}`), el("strong", {}, eur(a.gebot))),
    el("div", { class: "zahl max" }, el("small", {}, "Max-Gebot"), el("strong", {}, eur(k.maxGebot))),
    el("div", { class: "zahl" + (k.gewinnBeiMax < 0 ? " minus" : "") }, el("small", {}, "Gewinn bei Max"), el("strong", {}, eur(k.gewinnBeiMax))),
  ) : el("div", { class: "zahlen" },
    el("div", { class: "zahl" }, el("small", {}, `Gebot · ${a.gebote}`), el("strong", {}, eur(a.gebot))),
    el("div", { class: "zahl" }, el("small", {}, "Versand"), el("strong", {}, a.versand == null ? "–" : eur(a.versand))),
    el("div", { class: "zahl" }, el("small", {}, "Richtpreis"), el("strong", {}, "fehlt")),
  );

  const unterzeile = [];
  if (k) unterzeile.push(`VK-Schätzung ${eur(k.vk)} (${a.sicherheit || "?"})`, `Versand ${eur(k.versand)}`);
  if (a.ort || a.plz) unterzeile.push([a.plz, a.ort].filter(Boolean).join(" "));

  return el("article", { class: `karte ${farbe}` },
    bild ? el("img", { src: bild, alt: "", loading: "lazy", referrerpolicy: "no-referrer" }) : el("div", { class: "ohne-bild" }),
    el("div", {},
      el("p", { class: "titel" }, url ? el("a", { href: url, target: "_blank", rel: "noopener" }, a.titel) : a.titel),
      el("div", { class: "meta" }, ...marken),
      zahlen),
    el("div", { class: "unten" },
      el("span", {}, el("span", { class: "rest" + (rest.knapp ? " knapp" : ""), "data-ende": a.ende }, rest.text), " · ", unterzeile.join(" · ")),
      url ? el("a", { class: "ebay-knopf", href: url, target: "_blank", rel: "noopener" }, "Zur Auktion ↗") : null),
  );
}
function varianteText(v) {
  if (!v) return "";
  const t = [];
  if (v.ram_gb) t.push(`${v.ram_gb} GB RAM`);
  if (v.speicher_gb) t.push(v.speicher_gb >= 1024 ? `${v.speicher_gb / 1024} TB` : `${v.speicher_gb} GB`);
  if (v.groesse_mm) t.push(`${v.groesse_mm} mm`);
  if (v.mobilfunk === "ja") t.push("Mobilfunk");
  return t.length ? " · " + t.join(" / ") : "";
}

function stand() {
  const s = $("#stand");
  if (!daten?.stand) { s.textContent = "Keine Daten."; return; }
  const alt = (Date.now() - new Date(daten.stand)) / 3600000 > MAX_ALTER_STD;
  s.classList.toggle("alt", alt);
  s.textContent = `Zuletzt aktualisiert ${vor(daten.stand)}` +
    (alt ? " – Daten älter als 6 h, Preise können veraltet sein" : "");
}

// ---------- Laden ----------
const holeJson = (pfad) => fetch(pfad, { cache: "no-store" }).then((x) => { if (!x.ok) throw new Error(x.status); return x.json(); });

async function ohnePreisLaden() {
  if (ohnePreisLaedt) return;
  ohnePreisLaedt = true;
  try { ohnePreis = (await holeJson("daten/ohne_preis.json")).auktionen || []; }
  catch (_) { ohnePreis = null; }
  finally { ohnePreisLaedt = false; render(); }
}

async function laden() {
  const knopf = $("#neu-laden");
  knopf.classList.add("dreht");
  try {
    const [d, r] = await Promise.all([holeJson("daten/auktionen.json"), holeJson("regeln.json")]);
    daten = d; regeln = r;
    ohnePreis = null;                                   // alter Stand passt nicht mehr
    if (ansicht.ampel.includes("grau")) ohnePreisLaden();
  } catch (err) {
    if (!daten) $("#liste").replaceChildren(el("p", { class: "leer" }, "Daten konnten nicht geladen werden."));
  } finally {
    knopf.classList.remove("dreht");
    stand(); render();
  }
}

// ---------- Bedienung ----------
function merken() { localStorage.setItem(ZUSTAND, JSON.stringify(ansicht)); }

document.querySelectorAll(".ansicht button").forEach((b) => b.addEventListener("click", () => {
  ansicht.tab = b.dataset.ansicht; angezeigt = SEITE; merken(); render();
}));
document.querySelectorAll(".chip[data-ampel]").forEach((c) => c.addEventListener("click", () => {
  const f = c.dataset.ampel;
  ansicht.ampel = ansicht.ampel.includes(f) ? ansicht.ampel.filter((x) => x !== f) : [...ansicht.ampel, f];
  angezeigt = SEITE; merken(); render();
  if (f === "grau" && ansicht.ampel.includes("grau") && !ohnePreis) ohnePreisLaden();
}));
$("#suche").value = ansicht.suche;
let sucheTimer;
$("#suche").addEventListener("input", (e) => {
  ansicht.suche = e.target.value; angezeigt = SEITE;
  clearTimeout(sucheTimer);
  sucheTimer = setTimeout(() => { merken(); render(); }, 150);  // bei 3.800 Auktionen nicht bei jedem Tastendruck neu zeichnen
});
$("#sortierung").value = ansicht.sort;
$("#sortierung").addEventListener("change", (e) => { ansicht.sort = e.target.value; merken(); render(); });
$("#mehr").addEventListener("click", () => { angezeigt += SEITE; render(); });
$("#neu-laden").addEventListener("click", laden);

const dlg = $("#einstellungen");
const fehler = $("#eingabe-fehler");
const zahlAnzeigen = (v) => String(v).replace(".", ",");
// Deutsche Eingabe erlauben: "3,5" und "3.5". Leer oder ungültig -> null.
const zahlLesen = (t) => {
  const s = String(t).trim().replace(/\s|€|%/g, "").replace(",", ".");
  if (!s || !/^\d+(\.\d+)?$/.test(s)) return null;
  return Number(s);
};
function felderFuellen(e) {
  dlg.querySelectorAll("[name]").forEach((f) => {
    f.value = f.hasAttribute("data-zahl") ? zahlAnzeigen(e[f.name]) : e[f.name];
  });
  fehler.hidden = true;
}
$("#einstellungen-auf").addEventListener("click", () => { felderFuellen(einstellungen()); dlg.showModal(); });
$("#standard").addEventListener("click", () => felderFuellen(standard()));
$("#abbrechen").addEventListener("click", () => dlg.close("abbrechen"));
dlg.querySelector("form").addEventListener("submit", (ev) => {
  const e = {}, falsch = [];
  dlg.querySelectorAll("[name]").forEach((f) => {
    if (!f.hasAttribute("data-zahl")) { e[f.name] = f.value; return; }
    const n = zahlLesen(f.value);
    if (n == null || (f.name.includes("prozent") && n > 100)) falsch.push(f.closest("label").firstChild.textContent.trim());
    else e[f.name] = n;
  });
  if (falsch.length) {
    ev.preventDefault();
    fehler.textContent = "Bitte prüfen: " + falsch.join(", ");
    fehler.hidden = false;
    return;
  }
  localStorage.setItem(SPEICHER, JSON.stringify(e));
});
dlg.addEventListener("close", () => render());

document.addEventListener("visibilitychange", () => { if (!document.hidden) laden(); });
// Jede Minute nur Restzeiten und Stand aktualisieren – die Liste bleibt stehen (kein Springen beim Scrollen)
function countdown() {
  document.querySelectorAll(".rest[data-ende]").forEach((n) => {
    const r = restzeit(n.dataset.ende);
    n.textContent = r.text;
    n.classList.toggle("knapp", r.knapp);
  });
  stand();
}
setInterval(() => { if (!document.hidden) countdown(); }, 60000);

// Updates: neue App-Version wird erkannt und die Seite einmal neu geladen.
if ("serviceWorker" in navigator) {
  const hatteSteuerung = !!navigator.serviceWorker.controller;
  let neuGeladen = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (hatteSteuerung && !neuGeladen) { neuGeladen = true; location.reload(); }
  });
  navigator.serviceWorker.register("sw.js").then((reg) => {
    document.addEventListener("visibilitychange", () => { if (!document.hidden) reg.update().catch(() => {}); });
  }).catch(() => {});
}
laden();
