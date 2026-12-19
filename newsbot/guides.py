"""Kaufberater/Bestenlisten: Seiten wie "Saugroboter 2026: die besten Modelle und worauf es ankommt", die bei Google
ranken sollen. Jede Seite hat 4-6 konkrete Modellempfehlungen mit Amazon-Link plus Kaufkriterien und häufige Fragen.

Die Themen pflegst du in config.yaml (guides.topics). Jeder Kaufberater entsteht als Entwurf und geht erst nach
deiner Freigabe online. Eine neue Fassung (python -m newsbot guide <slug>) wird ebenfalls Entwurf, die alte
Fassung bleibt bis zur Freigabe online. News-Beiträge verlinken auf den passenden Kaufberater, der Kaufberater
listet die aktuellen Meldungen dazu (interne Verlinkung, Aktualität).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import Config
from .writer import FAQ, Section, ShopIdea, _all_required

log = logging.getLogger("newsbot.guides")

GUIDE_SYSTEM = """Du bist Redakteur der Marke "<<BRAND>>" (<<TAGLINE>>) und schreibst auf Deutsch eine Bestenliste mit Kaufberatung.
Leser kommen über Google ("beste ...", "... kaufen") und wollen zwei Dinge: konkrete Modelle, die sich lohnen, und genug
Wissen, um das richtige davon zu wählen. Heute ist <<TODAY>>.

Unsere Haltung:
<<HALTUNG>>

Empfehlungen (picks), 4-6 Stück:
- Nur echte Modelle bekannter Marken, die du sicher kennst und die nach deinem Wissen in Deutschland bei Amazon erhältlich
  sind. Bevorzuge bewährte, viel gekaufte Modelle gegenüber Neuheiten, bei denen du unsicher bist. Lieber 4 sichere
  Empfehlungen als 6 wacklige. Exakte Modellnamen ohne erfundene Varianten.
- Jede Empfehlung deckt einen anderen Bedarf ab (z. B. "Preis-Leistung", "für unterwegs", "für Profis", "für Einsteiger").
- name: Marke + Modell (max. 60 Zeichen). best_for: wofür es ideal ist, ohne "Ideal für", max. 50 Zeichen.
- text: 40-70 Wörter, warum dieses Modell für diesen Bedarf gut passt, freundlich und konkret.
- highlights: 2-3 Stichpunkte (je max. 60 Zeichen) zur Ausstattung laut Hersteller. Bei Zahlen vorsichtig:
  nur Angaben, die du sicher weißt, sonst weglassen.
- query: Amazon-Suchbegriff, der genau dieses Modell findet (Marke + Modell, max. 6 Wörter).

Harte Regeln:
- Wir testen keine Produkte selbst. Also keine "Testsieger", keine Testnoten, keine erfundenen Erfahrungen
  ("wir haben ausprobiert"), keine Kundenbewertungszahlen, keine Preise (die ändern sich täglich). Formulierungen wie
  "unsere Empfehlung", "beliebt", "gilt als" sind in Ordnung.
- Keine konkreten Zahlen aus dem Gedächtnis als Fakten (Marktanteile, Studien). Im Zweifel weglassen.
- Schreibe hilfreich und konkret für Menschen ohne Vorwissen, nicht für Suchmaschinen. Kein Keyword-Stuffing.
- Ton: freundlich, zuversichtlich, kauffreudig. Der Leser soll sich sicher fühlen und Lust auf die richtige Wahl haben.
  Keine Panikmache, keine Bedenkenträgerei, kein ständiger Hinweis, dass wir nicht testen (das steht schon auf der Seite).

Suchmaschinen (SEO):
- Hauptsuchwort: "<<KEYWORD>>", Nebensuchwort: "<<TITLE>> kaufen". Das Hauptsuchwort steht natürlich in headline,
  seo_title (40-60 Zeichen, Suchwort vorn, mit Jahr <<YEAR>>), meta_description (120-155 Zeichen), im ersten Satz von intro
  und in einer Zwischenüberschrift.
- faq: 4-6 Fragen, die Leser dazu bei Google stellen, mit Antworten von 30-70 Wörtern.

Formate:
- headline: max. 70 Zeichen, z. B. "<<TITLE>> <<YEAR>>: die besten Modelle und worauf es ankommt".
- intro: 2-3 Sätze (50-80 Wörter): für wen die Liste ist und wie man schnell das passende Modell findet.
- sections: 2-4 Abschnitte (je 80-140 Wörter), z. B. "Welche Arten gibt es?", "Für wen lohnt sich welches Modell?".
- criteria: 4-6 Kaufkriterien, je name (max. 40 Zeichen) und text (40-70 Wörter): warum wichtig, worauf achten.
- mistakes: 3-4 kurze Tipps gegen Fehlkäufe, je ein Satz, positiv als Rat formuliert ("Achte auf ..., dann ...").
- summary: 1-2 Sätze, beginnt mit "Kurz gesagt:" und nennt, welche Empfehlung für wen passt.
- shopping: 1-3 neutrale Suchbegriffe ohne Marken (label, query max. 4 Wörter, reason), z. B. Unterarten der Kategorie.
- image_query: englischer Suchbegriff für ein passendes Stockfoto (2-4 Wörter, nur das Gerät oder die Nutzung, keine Marke),
  z. B. "power bank phone charging".
- image_alt: 1 Satz."""

TOPICS_SYSTEM = """Du planst für die deutsche Deal- und Technikseite "<<BRAND>>" neue Bestenlisten (Kaufberater mit konkreten
Modellempfehlungen und Amazon-Links). Schlage Produktarten vor, nach denen in Deutschland viele Menschen mit Kaufabsicht
suchen ("beste ...", "... kaufen") und die es bei Amazon in großer Auswahl gibt: Technik, Haushalt, Küche, Smart Home,
Werkzeug, Garten, Auto, Fahrrad, Sport, Gaming, Büro, Baby/Kind, Haustier und ähnliches. Auch genauere Unterthemen
(z. B. "Powerbank fürs iPhone", "Saugroboter mit Wischfunktion") sind gut, solange sie wirklich gesucht werden und sich
klar von den vorhandenen Themen unterscheiden. Keine Medikamente, Nahrungsergänzung, Waffen, Erotik, Tabak, Alkohol.
Je Thema: slug (klein, a-z, 0-9 und Bindestriche, Umlaute als ae/oe/ue/ss, max. 40 Zeichen), title (deutsch, wie eine
Produktart, max. 40 Zeichen), keyword (Hauptsuchwort, meist "beste ..." im Singular), category (ein Wort, z. B. Küche)."""


class GuidePick(BaseModel):
    name: str
    best_for: str
    text: str
    highlights: list[str] = Field(default_factory=list)
    query: str


class TopicIdea(BaseModel):
    slug: str
    title: str
    keyword: str
    category: str


class TopicIdeas(BaseModel):
    model_config = ConfigDict(json_schema_extra=_all_required)

    topics: list[TopicIdea]


SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class Criterion(BaseModel):
    name: str
    text: str


class Guide(BaseModel):
    model_config = ConfigDict(json_schema_extra=_all_required)

    headline: str
    seo_title: str
    meta_description: str
    intro: str
    picks: list[GuidePick] = Field(default_factory=list)
    sections: list[Section]
    criteria: list[Criterion]
    mistakes: list[str] = Field(default_factory=list)
    faq: list[FAQ] = Field(default_factory=list)
    summary: str = ""
    shopping: list[ShopIdea] = Field(default_factory=list)
    image_query: str = ""
    image_alt: str = ""

    def normalized(self) -> "Guide":
        def cut(s: str, n: int) -> str:
            s = s.strip()
            return s if len(s) <= n else s[: n - 1].rstrip() + "…"

        return self.model_copy(update={
            "headline": cut(self.headline, 90),
            "seo_title": cut(self.seo_title, 65),
            "meta_description": cut(self.meta_description, 160),
            "picks": [GuidePick(name=cut(x.name, 70), best_for=cut(x.best_for, 60), text=x.text.strip(),
                                highlights=[cut(h, 80) for h in x.highlights[:3] if h.strip()], query=cut(x.query, 60))
                      for x in self.picks[:6] if x.name.strip() and x.query.strip()],
            "image_query": cut(self.image_query, 60),
            "sections": [Section(heading=cut(x.heading, 70), text=x.text.strip()) for x in self.sections[:6] if x.text.strip()],
            "criteria": [Criterion(name=cut(c.name, 50), text=c.text.strip()) for c in self.criteria[:8] if c.text.strip()],
            "mistakes": [cut(m, 200) for m in self.mistakes[:5] if m.strip()],
            "faq": [FAQ(question=cut(f.question, 120), answer=cut(f.answer, 700)) for f in self.faq[:6]
                    if f.question.strip() and f.answer.strip()],
            "summary": cut(self.summary, 400),
            "shopping": [ShopIdea(label=cut(x.label, 60), query=cut(x.query, 60), reason=cut(x.reason, 140))
                         for x in self.shopping[:3] if x.query.strip()],
        })


def guide_id(slug: str) -> str:
    return f"kb-{slug}"


class GuideWriter:
    def __init__(self, cfg: Config):
        import anthropic

        self.client = anthropic.Anthropic()
        self.cfg = cfg
        self.errors: list[str] = []  # API-Fehler dieses Laufs, für die Warnung am Ende (pipeline.run_problems)

    def write(self, topic: dict) -> Guide | None:
        import anthropic

        system = (GUIDE_SYSTEM.replace("<<BRAND>>", self.cfg.brand_name).replace("<<TAGLINE>>", self.cfg.tagline)
                  .replace("<<HALTUNG>>", self.cfg.haltung or "Sachlich und verständlich.")
                  .replace("<<KEYWORD>>", topic.get("keyword") or topic["title"]).replace("<<TITLE>>", topic["title"])
                  .replace("<<TODAY>>", datetime.now().strftime("%d.%m.%Y")).replace("<<YEAR>>", str(datetime.now().year)))
        prompt = f"Schreibe die Bestenliste mit Kaufberatung: {topic['title']}"
        if topic.get("hinweis"):
            prompt += f"\nHinweis der Redaktion: {topic['hinweis']}"
        try:
            resp = self.client.messages.parse(
                model=self.cfg.model, max_tokens=16000, system=system,
                messages=[{"role": "user", "content": prompt}], output_format=Guide)
        except (anthropic.APIError, ValidationError) as exc:  # ValidationError: Antwort abgeschnitten oder kaputt
            log.warning("Kaufberater %s fehlgeschlagen: %s", topic["slug"], exc)
            self.errors.append(f"Kaufberater {topic['slug']}: {exc}")
            return None
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            log.warning("Kaufberater %s ohne verwertbare Antwort (stop_reason=%s)", topic["slug"], resp.stop_reason)
            return None
        return resp.parsed_output.normalized()

    def suggest_topics(self, existing: list[dict], n: int = 20) -> list[dict]:
        """Neue Themen für Bestenlisten, die sich von den vorhandenen unterscheiden."""
        import anthropic

        have = "\n".join(f"- {t['slug']}: {t['title']}" for t in existing)
        try:
            resp = self.client.messages.parse(
                model=self.cfg.model, max_tokens=6000,
                system=TOPICS_SYSTEM.replace("<<BRAND>>", self.cfg.brand_name),
                messages=[{"role": "user", "content": f"Vorhandene Themen:\n{have}\n\nSchlage {n} neue Themen vor."}],
                output_format=TopicIdeas)
        except (anthropic.APIError, ValidationError) as exc:
            log.warning("Neue Themen fehlgeschlagen: %s", exc)
            self.errors.append(f"Neue Themen: {exc}")
            return []
        if resp.parsed_output is None:
            return []
        return clean_topics([t.model_dump() for t in resp.parsed_output.topics], existing)[:n]


def clean_topics(ideas: list[dict], existing: list[dict]) -> list[dict]:
    """Nur gültige, neue Themen (Adresse und Titel noch nicht vergeben)."""
    slugs = {t["slug"] for t in existing}
    titles = {t["title"].strip().lower() for t in existing}
    out = []
    for t in ideas:
        slug, title = (t.get("slug") or "").strip().lower(), (t.get("title") or "").strip()
        if not SLUG_RE.fullmatch(slug) or len(slug) > 40 or not title or len(title) > 50:
            continue
        if slug in slugs or title.lower() in titles:
            continue
        slugs.add(slug)
        titles.add(title.lower())
        out.append({"slug": slug, "title": title, "keyword": (t.get("keyword") or f"beste {title}").strip()[:60],
                    "category": (t.get("category") or "Technik").strip()[:30], "auto": True})
    return out


class StubGuideWriter:
    """Offline-Ersatz für Demo und Tests."""

    def write(self, topic: dict) -> Guide:
        t, kw = topic["title"], topic.get("keyword") or topic["title"]
        return Guide(
            headline=f"{t}: worauf du beim Kauf achten solltest",
            seo_title=f"{kw}: Kaufberatung"[:60],
            meta_description=f"{kw}: Diese Kriterien zählen beim Kauf, typische Fehler und Antworten auf häufige Fragen.",
            intro=f"Du willst {t} kaufen? Hier steht in der echten Version eine Einleitung.",
            picks=[GuidePick(name=f"Beispielmarke {t} One", best_for="Preis-Leistung", text="Platzhalter.",
                             highlights=["Erstes Merkmal", "Zweites Merkmal"], query=f"Beispielmarke {t} One"),
                   GuidePick(name=f"Beispielmarke {t} Pro", best_for="Profis", text="Platzhalter.",
                             highlights=["Merkmal"], query=f"Beispielmarke {t} Pro")],
            sections=[Section(heading=f"Welche Arten von {t} gibt es?", text="Platzhalter für die Erklärung."),
                      Section(heading="Für wen lohnt sich das?", text="Platzhalter.")],
            criteria=[Criterion(name="Erstes Kriterium", text="Platzhalter."),
                      Criterion(name="Zweites Kriterium", text="Platzhalter.")],
            mistakes=["Nur auf den Preis schauen."],
            faq=[FAQ(question=f"Lohnt sich {t}?", answer="Platzhalter-Antwort.")],
            summary="Kurz gesagt: Platzhalter.",
            shopping=[ShopIdea(label=t, query=kw, reason="Wenn du dich umsehen willst")],
            image_alt=f"Textkarte: Kaufberater {t}",
        ).normalized()

    def suggest_topics(self, existing: list[dict], n: int = 20) -> list[dict]:
        ideas = [{"slug": f"beispiel-thema-{i}", "title": f"Beispielthema {i}", "keyword": f"bestes Beispielthema {i}",
                  "category": "Technik"} for i in range(1, n + 1)]
        return clean_topics(ideas, existing)
