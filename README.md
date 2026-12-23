# Persönliche Website — Benedikt Meier

Schlanke, statische Website ohne externe Abhängigkeiten oder Datenbank. Alle Inhalte liegen strukturiert als JSON und Markdown im Ordner `content/`.

## Build & lokale Vorschau

```bash
cd website
python3 generate_cv_pdf.py   # Optional: erzeugt eine vorläufige CV-PDF ohne Wohnort/E-Mail
python3 build.py
python3 -m http.server --directory site 8000
```

## Wo du spätere Ergänzungen einbindest

1. **Offizielle Logos verwalten:**
   - Die offiziellen Stellen-, Universitäts- und Stiftungslogos (SVG/PNG/JPG) liegen lokal unter `assets/images/logos/` und werden in Originalfarben in dezenten Rahmen dargestellt.
   - Fehlende oder weitere Logos kannst du einfach dort ablegen und den Pfad in `content/cv.json` bzw. `content/stipendien.json` eintragen. Einträge ohne hinterlegte Bilddatei erhalten beim Build automatisch ein schlichtes Monogramm-Emblem.
2. **Eigene Bilder:**
   - Lege deine Fotos unter `assets/images/` ab.
   - Startseiten-Porträt: Pfad und `alt`-Text in `content/profile.json` unter `portrait` anpassen.
   - Beitragsbilder: Im Frontmatter von `content/posts/*.md` oder im Text per `![Alt-Text|16/10|Bildunterschrift](assets/images/dateiname.jpg)`.
3. **Eigene Docx-Vorlage als CV-PDF verwenden:**
   - Aktuell liegt unter `assets/docs/cv-benedikt-meier.pdf` eine aus `content/cv.json` generierte, bereinigte PDF-Fassung (ohne Wohnort und ohne E-Mail).
   - Exportiere deine `.docx`-Vorlage (ebenfalls ohne Wohnort/E-Mail, falls öffentlich) als PDF und überschreibe einfach `assets/docs/cv-benedikt-meier.pdf`.
4. **Stipendien-Kompass pflegen:**
   - Bearbeite `content/stipendien.json` (`kategorie: "eigen"` = Blau, `kategorie: "moeglich"` = Rot). Jeder Eintrag hat einen eigenen Weiterführungslink (`info_url`).
5. **Instagram-Integration (später optional):**
   - Solange `instagram.enabled` in `content/profile.json` auf `false` steht, bleibt die Anbindung deaktiviert.
6. **Rechtliches & GitHub Pages:**
   - `impressum.html` und `datenschutz.html` beziehen die Angaben aus `content/profile.json` (`legal`).
   - Beim Push auf `main` baut `.github/workflows/pages.yml` die Seite automatisch via `python3 build.py` und veröffentlicht `site/` auf GitHub Pages.
7. **Crawler-Steuerung (`robots.txt`):**
   - `build.py` erzeugt `site/robots.txt` (Suchmaschinen erlaubt, bekannte Trainings-Crawler per `Disallow: /` ausgeschlossen). Hinweis: Policy-Signal — server-/CDN-seitige Regeln (z. B. Cloudflare) zusätzlich prüfen.
8. **Detailseiten für Engagements:**
   - Jedes Engagement im Lebenslauf hat eine eigene Markdown-Seite unter `content/engagements/<slug>.md`, die automatisch nach `site/engagements/<slug>.html` gebaut wird.
   - Die Verknüpfung und der externe Link werden in `content/cv.json` über `detail_slug`, `website_url` und `website_label` gepflegt.
