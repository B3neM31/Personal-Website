#!/usr/bin/env python3
"""
Schlanker, abhängigkeitsfreier statischer Site-Generator (Python 3 Stdlib)
für die persönliche Website von Benedikt Meier.

Ausführen:
    python3 build.py

Erzeugt die vollständig hostbare Website im Unterordner `site/`.
"""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import struct
from typing import Any, Dict, List, Tuple

BASE_DIR = Path(__file__).resolve().parent
CONTENT_DIR = BASE_DIR / "content"
POSTS_DIR = CONTENT_DIR / "posts"
ENGAGEMENTS_DIR = CONTENT_DIR / "engagements"
BOOKS_DIR = CONTENT_DIR / "books"
STIP_GUIDES_DIR = CONTENT_DIR / "stipendien_guides"
ASSETS_DIR = BASE_DIR / "assets"
SITE_DIR = BASE_DIR / "site"
AUTO_LOGOS_DIR = SITE_DIR / "assets" / "images" / "logos" / "auto"

_CSS_VERSION = ""
_IMG_DIM_CACHE: Dict[str, Tuple[int, int] | None] = {}

GERMAN_MONTHS = {
    1: "Januar",
    2: "Februar",
    3: "März",
    4: "April",
    5: "Mai",
    6: "Juni",
    7: "Juli",
    8: "August",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Dezember",
}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def format_date_de(iso_date: str) -> str:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", (iso_date or "").strip())
    if not m:
        return iso_date or ""
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    month_name = GERMAN_MONTHS.get(month, f"{month:02d}")
    return f"{day}. {month_name} {year}"


def format_post_date(post: Dict[str, Any]) -> str:
    period = str(post.get("period") or "").strip()
    if period:
        return period
    return format_date_de(post.get("date", ""))


def normalize_aspect(raw: str) -> str:
    s = (raw or "16 / 10").strip().replace(":", " / ")
    if re.fullmatch(r"\d+(\.\d+)?\s*/\s*\d+(\.\d+)?", s):
        return s
    return "16 / 10"


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def make_monogram(name: str) -> str:
    """Bildet ein schlichtes 2–3-stelliges Monogramm für Stiftungen ohne eigene SVG-Datei."""
    cleaned = re.sub(r"[^A-Za-zÄÖÜäöüß0-9\s\-]", " ", name or "")
    stop = {"und", "der", "die", "das", "für", "in", "im", "von", "zu", "zur", "des", "den", "e", "v", "stiftung", "stiftungsfonds", "verband", "freunde"}
    words = [w for w in cleaned.split() if w.lower() not in stop and len(w) > 0]
    if not words:
        words = cleaned.split() or ["S"]
    if len(words) == 1:
        return words[0][:2].upper()
    return "".join(w[0].upper() for w in words[:2])


def ensure_auto_logo(entry_id: str, label: str, accent_hex: str) -> str:
    """Erstellt ein dezentes lokales SVG-Emblem unter site/assets/images/logos/auto/."""
    AUTO_LOGOS_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^a-z0-9\-_]", "-", entry_id.lower())
    file_path = AUTO_LOGOS_DIR / f"{safe_id}.svg"
    mono = make_monogram(label)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 54 36" width="54" height="36" '
        f'role="img" aria-label="{esc(label)}">\n'
        f'  <rect x="0" y="0" width="54" height="36" fill="#F1EFEA"/>\n'
        f'  <line x1="0" y1="33" x2="54" y2="33" stroke="{accent_hex}" stroke-width="2" opacity="0.85"/>\n'
        f'  <text x="27" y="21.5" text-anchor="middle" font-family="Georgia, serif" '
        f'font-size="13.5" font-weight="600" fill="{accent_hex}" letter-spacing="0.4">{esc(mono)}</text>\n'
        f'</svg>\n'
    )
    file_path.write_text(svg, encoding="utf-8")
    return f"assets/images/logos/auto/{safe_id}.svg"


def parse_frontmatter(raw_text: str) -> Tuple[Dict[str, Any], str]:
    raw_text = raw_text.lstrip("\ufeff")
    if not raw_text.startswith("---"):
        return {}, raw_text

    parts = re.split(r"\r?\n---\r?\n", raw_text[3:].lstrip("\r\n"), maxsplit=1)
    if len(parts) != 2:
        return {}, raw_text

    meta_block, body = parts
    meta: Dict[str, Any] = {}
    for line in meta_block.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if val.lower() == "true":
            meta[key] = True
        elif val.lower() == "false":
            meta[key] = False
        else:
            meta[key] = val
    return meta, body


def render_inline_md(text: str) -> str:
    code_tokens: List[str] = []

    def _stash_code(match: re.Match) -> str:
        code_tokens.append(f"<code>{esc(match.group(1))}</code>")
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    work = re.sub(r"`([^`]+)`", _stash_code, text)
    work = esc(work)

    def _replace_link(match: re.Match) -> str:
        label, url = match.group(1), match.group(2)
        if url.startswith(("http://", "https://", "mailto:")):
            return f'<a href="{url}" rel="noopener noreferrer">{label}</a>'
        return f'<a href="{url}">{label}</a>'

    work = re.sub(
        r"\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+|[A-Za-z0-9_./#-]+\.(?:html|pdf)(?:#[A-Za-z0-9_-]+)?)\)",
        _replace_link,
        work,
    )
    work = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", work)
    work = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", work)

    for idx, token in enumerate(code_tokens):
        work = work.replace(f"\x00CODE{idx}\x00", token)
    return work


def is_portrait_or_square(aspect_css: str) -> bool:
    parts = [p.strip() for p in aspect_css.split("/")]
    if len(parts) == 2:
        try:
            return float(parts[0]) <= float(parts[1])
        except ValueError:
            return False
    return False


def get_image_dimensions(src: str) -> Tuple[int, int] | None:
    """Liest width/height von lokalen PNG-, JPEG- und SVG-Dateien ohne Drittbibliotheken."""
    if not src or src.startswith(("http://", "https://", "data:")):
        return None
    rel = src.split("?", 1)[0].split("#", 1)[0]
    while rel.startswith("../"):
        rel = rel[3:]
    if rel in _IMG_DIM_CACHE:
        return _IMG_DIM_CACHE[rel]

    path = BASE_DIR / rel
    if not path.exists():
        path = SITE_DIR / rel
    if not path.exists():
        _IMG_DIM_CACHE[rel] = None
        return None

    dims: Tuple[int, int] | None = None
    suffix = path.suffix.lower()
    try:
        data = path.read_bytes()
        if suffix == ".png" and len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", data[16:24])
            if w > 0 and h > 0:
                dims = (w, h)
        elif suffix in (".jpg", ".jpeg") and data[:2] == b"\xff\xd8":
            idx = 2
            length = len(data)
            sof_markers = {
                0xC0, 0xC1, 0xC2, 0xC3,
                0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB,
                0xCD, 0xCE, 0xCF,
            }
            while idx + 4 < length:
                if data[idx] != 0xFF:
                    idx += 1
                    continue
                while idx < length and data[idx] == 0xFF:
                    idx += 1
                if idx >= length:
                    break
                marker = data[idx]
                idx += 1
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                    continue
                if idx + 2 > length:
                    break
                seg_len = struct.unpack(">H", data[idx:idx + 2])[0]
                if seg_len < 2 or idx + seg_len > length:
                    break
                if marker in sof_markers and seg_len >= 7:
                    h, w = struct.unpack(">HH", data[idx + 3:idx + 7])
                    if w > 0 and h > 0:
                        dims = (w, h)
                    break
                idx += seg_len
        elif suffix == ".svg":
            svg_txt = data[:4096].decode("utf-8", errors="ignore")
            vb = re.search(
                r'viewBox=["\']\s*[-0-9.]+\s+[-0-9.]+\s+([0-9.]+)\s+([0-9.]+)\s*["\']',
                svg_txt,
            )
            if vb:
                w, h = round(float(vb.group(1))), round(float(vb.group(2)))
                if w > 0 and h > 0:
                    dims = (w, h)
            else:
                tag_m = re.search(r"<svg\b[^>]*>", svg_txt, re.I)
                if tag_m:
                    tag = tag_m.group(0)
                    wm = re.search(r'\bwidth=["\']([0-9.]+)', tag)
                    hm = re.search(r'\bheight=["\']([0-9.]+)', tag)
                    if wm and hm:
                        w, h = round(float(wm.group(1))), round(float(hm.group(1)))
                        if w > 0 and h > 0:
                            dims = (w, h)
    except Exception:
        dims = None

    _IMG_DIM_CACHE[rel] = dims
    return dims


def build_search_index(parts: List[str]) -> str:
    """Normalisiert und dedupliziert Suchbegriffe für schlanke data-search-Attribute."""
    raw = " ".join(p for p in parts if p).lower()
    seen = set()
    tokens: List[str] = []
    for tok in re.split(r"[^a-z0-9äöüß+#.-]+", raw):
        tok = tok.strip(".-")
        if len(tok) >= 2 and tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return " ".join(tokens)


def render_figure(
    src: str,
    alt: str,
    aspect: str = "16 / 10",
    caption: str = "",
    css_class: str = "media-figure",
    fit: str = "cover",
    position: str = "center",
    constrain_portrait: bool = False,
    eager: bool = False,
) -> str:
    aspect_css = normalize_aspect(aspect)
    frame_cls = "media-frame"
    if constrain_portrait and is_portrait_or_square(aspect_css):
        frame_cls += " media-frame--compact"
    img_styles = []
    if fit and fit != "cover":
        img_styles.append(f"object-fit: {esc(fit)};")
    if position and position != "center":
        img_styles.append(f"object-position: {esc(position)};")
    img_style_attr = f' style="{" ".join(img_styles)}"' if img_styles else ""
    dims = get_image_dimensions(src)
    dim_attr = f' width="{dims[0]}" height="{dims[1]}"' if dims else ""
    load_attr = ' fetchpriority="high"' if eager else ' loading="lazy"'
    cap_html = f"\n  <figcaption>{esc(caption)}</figcaption>" if caption else ""
    return (
        f'<figure class="{esc(css_class)}">\n'
        f'  <div class="{frame_cls}" style="aspect-ratio: {esc(aspect_css)};">\n'
        f'    <img src="{esc(src)}" alt="{esc(alt)}"{dim_attr}{img_style_attr} decoding="async"{load_attr}>\n'
        f'  </div>{cap_html}\n'
        f'</figure>'
    )


def render_markdown(md_body: str, root_prefix: str = "") -> str:
    lines = md_body.splitlines()
    blocks: List[str] = []
    para_buf: List[str] = []
    list_buf: List[str] = []
    quote_buf: List[str] = []

    def flush_para() -> None:
        if para_buf:
            text = " ".join(x.strip() for x in para_buf)
            blocks.append(f"<p>{render_inline_md(text)}</p>")
            para_buf.clear()

    def flush_list() -> None:
        if list_buf:
            items = "".join(f"<li>{render_inline_md(item)}</li>" for item in list_buf)
            blocks.append(f"<ul>{items}</ul>")
            list_buf.clear()

    def flush_quote() -> None:
        if quote_buf:
            text = " ".join(x.strip() for x in quote_buf)
            blocks.append(f"<blockquote><p>{render_inline_md(text)}</p></blockquote>")
            quote_buf.clear()

    def flush_all() -> None:
        flush_para()
        flush_list()
        flush_quote()

    img_re = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush_all()
            continue

        img_match = img_re.match(line)
        if img_match:
            flush_all()
            alt_spec = img_match.group(1)
            img_path = img_match.group(2).strip()
            parts = [p.strip() for p in alt_spec.split("|")]
            alt_text = parts[0] if parts else ""
            aspect = parts[1] if len(parts) >= 2 and parts[1] else "16 / 10"
            caption = parts[2] if len(parts) >= 3 else ""
            resolved_src = img_path if img_path.startswith(("http://", "https://")) else f"{root_prefix}{img_path}"
            blocks.append(
                render_figure(
                    resolved_src,
                    alt_text,
                    aspect,
                    caption,
                    css_class="media-figure article-figure",
                    constrain_portrait=True,
                )
            )
            continue

        if line.startswith("### "):
            flush_all()
            blocks.append(f"<h3>{render_inline_md(line[4:].strip())}</h3>")
            continue
        if line.startswith("## "):
            flush_all()
            blocks.append(f"<h2>{render_inline_md(line[3:].strip())}</h2>")
            continue
        if line.startswith("# "):
            flush_all()
            blocks.append(f"<h2>{render_inline_md(line[2:].strip())}</h2>")
            continue
        if line.startswith("- ") or line.startswith("* "):
            flush_para()
            flush_quote()
            list_buf.append(line[2:].strip())
            continue
        if line.startswith("> "):
            flush_para()
            flush_list()
            quote_buf.append(line[2:].strip())
            continue

        flush_list()
        flush_quote()
        para_buf.append(line)

    flush_all()
    return "\n\n".join(blocks)


def load_posts() -> List[Dict[str, Any]]:
    posts: List[Dict[str, Any]] = []
    if not POSTS_DIR.exists():
        return posts
    for path in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        slug = str(meta.get("slug") or path.stem).strip()
        posts.append({
            "slug": slug,
            "title": str(meta.get("title") or slug),
            "date": str(meta.get("date") or ""),
            "period": str(meta.get("period") or "").strip(),
            "category": str(meta.get("category") or "Notiz"),
            "summary": str(meta.get("summary") or ""),
            "cover_image": str(meta.get("cover_image") or ""),
            "cover_alt": str(meta.get("cover_alt") or ""),
            "cover_aspect": str(meta.get("cover_aspect") or "16 / 10"),
            "cover_fit": str(meta.get("cover_fit") or "cover"),
            "cover_position": str(meta.get("cover_position") or "center"),
            "cover_caption": str(meta.get("cover_caption") or ""),
            "external_url": str(meta.get("external_url") or ""),
            "external_label": str(meta.get("external_label") or "Externer Link"),
            "instagram_embed_enabled": bool(meta.get("instagram_embed_enabled", False)),
            "instagram_post_url": str(meta.get("instagram_post_url") or ""),
            "instagram_caption": str(meta.get("instagram_caption") or ""),
            "body_md": body,
            "source_file": path.name,
        })
    posts.sort(key=lambda p: (p["date"], p["title"]), reverse=True)
    return posts


def load_instagram_items(profile: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    ig_cfg = profile.get("instagram", {})
    if not ig_cfg.get("enabled"):
        return {}
    import_path = BASE_DIR / ig_cfg.get("import_file", "content/instagram_import.json")
    if not import_path.exists():
        return {}
    data = load_json(import_path)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in data.get("posts", []):
        slug = str(item.get("linked_post_slug") or "").strip()
        if slug:
            grouped.setdefault(slug, []).append(item)
    return grouped


def render_layout(
    *,
    title: str,
    description: str,
    active_nav: str,
    root_prefix: str,
    profile: Dict[str, Any],
    content_html: str,
    extra_script: str = "",
) -> str:
    site_title = profile["site_title"]
    subtitle = profile["subtitle"]
    nav_items = [
        ("start", "Start", f"{root_prefix}index.html"),
        ("projekte", "Projekte & Blog", f"{root_prefix}projekte/index.html"),
        ("cv", "CV", f"{root_prefix}cv.html"),
        ("stipendien", "Stipendien", f"{root_prefix}stipendien.html"),
    ]
    nav_parts = []
    for key, label, href in nav_items:
        current_attr = ' aria-current="page"' if key == active_nav else ""
        nav_parts.append(f'<a href="{esc(href)}"{current_attr}>{esc(label)}</a>')
    nav_html = "\n        ".join(nav_parts)
    script_tag = f"\n<script>\n{extra_script}\n</script>" if extra_script else ""
    css_href = f"{root_prefix}assets/css/style.css?v={_CSS_VERSION}" if _CSS_VERSION else f"{root_prefix}assets/css/style.css"

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)} — {esc(site_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta name="robots" content="index, follow, noai, noimageai">
  <link rel="stylesheet" href="{esc(css_href)}">
</head>
<body>
  <a class="skip-link" href="#inhalt">Zum Inhalt springen</a>

  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="{esc(root_prefix)}index.html">
        <span class="brand-name">{esc(site_title)}</span>
        <span class="brand-sub">{esc(subtitle)}</span>
      </a>
      <nav class="site-nav" aria-label="Hauptnavigation">
        {nav_html}
      </nav>
    </div>
  </header>

  <main id="inhalt">
    <div class="container">
{content_html}
    </div>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div>&copy; 2026 {esc(site_title)}</div>
      <div class="footer-links">
        <a href="{esc(root_prefix)}impressum.html">Impressum</a>
        <a href="{esc(root_prefix)}datenschutz.html">Datenschutz</a>
      </div>
    </div>
  </footer>{script_tag}
</body>
</html>
"""


def build_robots_txt() -> str:
    """
    Erzeugt eine robots.txt, die reguläre Suchmaschinen erlaubt und bekannte
    KI-Trainings-Crawler ausschließt.

    WICHTIGER HINWEIS:
    `robots.txt` ist ein freiwilliges Policy-Signal (kein technischer Zugriffsschutz).
    Für eine wirksame Durchsetzung sollten zusätzlich server- oder CDN-seitige Regeln
    (z. B. Cloudflare WAF / AI-Bot-Regeln oder User-Agent-Sperren in Nginx/Apache)
    geprüft und aktiviert werden.
    """
    return """# =====================================================================
# robots.txt — Policy-Signal für Suchmaschinen und Trainings-Crawler
# =====================================================================
# Hinweis: robots.txt ist ein freiwilliges Policy-Signal und erzwingt
# technisch keinen Zugriffsausschluss. Für eine wirksame Durchsetzung
# sollten zusätzlich server- bzw. CDN-seitige Regeln (z. B. Cloudflare
# WAF / Bot Management oder Webserver-Filter) geprüft werden.

# Reguläre Suchmaschinen ausdrücklich erlaubt
User-agent: Googlebot
Allow: /

User-agent: Bingbot
Allow: /

User-agent: DuckDuckBot
Allow: /

# Bekannte KI-Trainings- und Scraping-Crawler ausgeschlossen
User-agent: GPTBot
Disallow: /

User-agent: OAI-SearchBot
Disallow: /

User-agent: ChatGPT-User
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: Claude-Web
Disallow: /

User-agent: anthropic-ai
Disallow: /

User-agent: Google-Extended
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: Bytespider
Disallow: /

User-agent: Applebot-Extended
Disallow: /

User-agent: Meta-ExternalAgent
Disallow: /

User-agent: PerplexityBot
Disallow: /

User-agent: Amazonbot
Disallow: /

User-agent: Diffbot
Disallow: /

User-agent: Omgilibot
Disallow: /

# Standardregel für alle übrigen Suchmaschinen-Crawler
User-agent: *
Allow: /
"""


def build_index_page(
    profile: Dict[str, Any],
    posts: List[Dict[str, Any]],
    stip_count: int,
    total_blog_count: int | None = None,
) -> str:
    all_count = len(posts) if total_blog_count is None else total_blog_count
    portrait = profile["portrait"]
    portrait_html = render_figure(
        portrait["src"],
        portrait["alt"],
        portrait.get("aspect_ratio", "4 / 5"),
        portrait.get("caption", ""),
        css_class="media-figure",
        eager=True,
    )

    focus_items = "\n".join(f"    <li>{esc(item)}</li>" for item in profile.get("current_focus", []))

    cards_html = []
    for post in posts[:3]:
        img_block = ""
        if post["cover_image"]:
            img_block = render_figure(
                post["cover_image"],
                post["cover_alt"],
                "16 / 10",
                "",
                css_class="media-figure",
                fit=post["cover_fit"],
                position=post["cover_position"],
            )
        cards_html.append(f"""  <article class="post-card">
    {img_block}
    <div class="post-card-body">
      <div class="meta">{esc(post["category"])} &middot; {esc(format_post_date(post))}</div>
      <h3><a href="projekte/{esc(post["slug"])}.html">{esc(post["title"])}</a></h3>
      <p>{esc(post["summary"])}</p>
      <a class="post-card-more" href="projekte/{esc(post["slug"])}.html">Weiterlesen &rarr;</a>
    </div>
  </article>""")

    content = f"""<section class="hero">
  <div class="hero-text">
    <p class="eyebrow">{esc(profile["subtitle"])}</p>
    <h1>{esc(profile["intro_heading"])}</h1>
    <p class="lead">{esc(profile["intro_lead"])}</p>
    <p>{esc(profile["intro_body"])}</p>
    <div class="hero-actions">
      <a class="btn btn-primary" href="stipendien.html">Stipendien-Kompass ({stip_count})</a>
      <a class="btn" href="cv.html">Lebenslauf (CV)</a>
      <a class="btn" href="projekte/index.html">Projekte &amp; Blog</a>
    </div>
  </div>
  <div class="hero-media">
    {portrait_html}
  </div>
</section>

<section class="section" aria-labelledby="fokus-heading">
  <div class="section-header">
    <h2 id="fokus-heading">Aktueller Fokus</h2>
  </div>
  <ul class="focus-list">
{focus_items}
  </ul>
</section>

<section class="section" aria-labelledby="auswahl-heading">
  <div class="section-header">
    <h2 id="auswahl-heading">Ausgewählte Projekte &amp; Beiträge</h2>
    <a class="section-link" href="projekte/index.html">Alle Einträge ({all_count}) &rarr;</a>
  </div>
  <div class="post-grid">
{chr(10).join(cards_html)}
  </div>
</section>

<section class="section" aria-labelledby="direkt-heading">
  <div class="section-header">
    <h2 id="direkt-heading">Direktlinks</h2>
  </div>
  <div class="contact-grid">
    <div class="contact-box">
      <h3>Stipendien</h3>
      <p><a href="stipendien.html">Orientierungsliste für Studierende &amp; Erstakademiker:innen &rarr;</a></p>
    </div>
    <div class="contact-box">
      <h3>Lebenslauf</h3>
      <p><a href="cv.html">Web-Ansicht &amp; PDF-Download &rarr;</a></p>
    </div>
    <div class="contact-box">
      <h3>Rechtliches</h3>
      <p><a href="impressum.html">Impressum</a> &middot; <a href="datenschutz.html">Datenschutz</a></p>
    </div>
  </div>
</section>"""

    return render_layout(
        title="Start",
        description=profile["intro_lead"],
        active_nav="start",
        root_prefix="",
        profile=profile,
        content_html=content,
    )


def strip_markdown_for_search(md_body: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", md_body or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#*_`>]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_blog_entries(
    posts: List[Dict[str, Any]],
    books: List[Dict[str, Any]],
    guides: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []

    for post in posts:
        date_display = format_post_date(post)
        search_text = build_search_index(
            [
                post["title"],
                post["category"],
                date_display,
                post["summary"],
                strip_markdown_for_search(post["body_md"]),
            ]
        )
        entries.append(
            {
                "category": post["category"],
                "href": f"{post['slug']}.html",
                "link_label": "Beitrag öffnen",
                "date": post["date"],
                "date_display": date_display,
                "title": post["title"],
                "submeta": "",
                "summary": post["summary"],
                "badges": [],
                "is_planned": False,
                "cover_image": post["cover_image"],
                "cover_alt": post["cover_alt"],
                "cover_fit": post["cover_fit"],
                "cover_position": post["cover_position"],
                "search_text": search_text,
            }
        )

    for book in books:
        status_label = "Aktuell in Lektüre" if book["status"] == "aktuell" else "Gelesen"
        badges = [status_label]
        if book["placeholder"]:
            badges.append("Beitrag in Vorbereitung")
        submeta = " · ".join(p for p in [book["author"], book["subtitle"], book["genre"]] if p)
        search_text = build_search_index(
            [
                book["title"],
                book["subtitle"],
                book["author"],
                book["publisher"],
                book["year"],
                book["genre"],
                "Buch",
                " ".join(badges),
                book["summary"],
                strip_markdown_for_search(book["body_md"]),
            ]
        )
        entries.append(
            {
                "category": "Buch",
                "href": f"../buecher/{book['slug']}.html",
                "link_label": "Buchseite öffnen",
                "date": book["date"],
                "date_display": format_date_de(book["date"]),
                "title": book["title"],
                "submeta": submeta,
                "summary": book["summary"],
                "badges": badges,
                "is_planned": False,
                "cover_image": book["cover_image"],
                "cover_alt": book["cover_alt"] or book["title"],
                "cover_fit": "contain",
                "cover_position": "center",
                "search_text": search_text,
            }
        )

    for guide in guides:
        is_planned = guide["status"] == "geplant"
        badges = [guide["tag"]]
        if is_planned:
            badges.append("Coming soon")
        search_text = build_search_index(
            [
                guide["title"],
                guide["tag"],
                "Ratgeber & Infos",
                " ".join(badges),
                guide["summary"],
                strip_markdown_for_search(guide["body_md"]),
            ]
        )
        entries.append(
            {
                "category": "Ratgeber & Infos",
                "href": f"../stipendien-ratgeber/{guide['slug']}.html",
                "link_label": "Vorschau ansehen" if is_planned else "Beitrag lesen",
                "date": guide["date"],
                "date_display": "Coming soon" if is_planned else format_date_de(guide["date"]),
                "title": guide["title"],
                "submeta": "",
                "summary": guide["summary"],
                "badges": badges,
                "is_planned": is_planned,
                "cover_image": "",
                "cover_alt": "",
                "cover_fit": "cover",
                "cover_position": "center",
                "search_text": search_text,
            }
        )

    entries.sort(key=lambda e: e["title"].lower())
    entries.sort(key=lambda e: e["date"], reverse=True)
    entries.sort(key=lambda e: e["is_planned"])
    return entries


def build_projects_index_page(profile: Dict[str, Any], entries: List[Dict[str, Any]]) -> str:
    preferred_order = ["Projekt", "Veranstaltung", "Publikation", "Buch", "Ratgeber & Infos"]
    cat_counts: Dict[str, int] = {}
    for entry in entries:
        cat = entry["category"]
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    categories = [c for c in preferred_order if c in cat_counts]
    for c in cat_counts:
        if c not in categories:
            categories.append(c)

    filter_buttons = [
        f'<button type="button" class="filter-btn" data-filter="alle" aria-pressed="true">Alle ({len(entries)})</button>'
    ]
    for cat in categories:
        filter_buttons.append(
            f'<button type="button" class="filter-btn" data-filter="{esc(cat)}" aria-pressed="false">'
            f'{esc(cat)} ({cat_counts[cat]})</button>'
        )

    rows_html = []
    for entry in entries:
        img_block = ""
        row_cls = "post-row"
        if entry["cover_image"]:
            img_block = render_figure(
                f"../{entry['cover_image']}",
                entry["cover_alt"],
                "16 / 10",
                "",
                css_class="media-figure",
                fit=entry["cover_fit"],
                position=entry["cover_position"],
            )
        else:
            row_cls = "post-row post-row--no-media"

        badge_parts = [f'<span class="tag">{esc(entry["category"])}</span>']
        for badge in entry["badges"]:
            if badge in ("Coming soon", "Beitrag in Vorbereitung"):
                badge_parts.append(f'<span class="timeline-placeholder-tag">{esc(badge)}</span>')
            else:
                badge_parts.append(f'<span class="tag">{esc(badge)}</span>')

        date_sep = f' &middot; {esc(entry["date_display"])}' if entry["date_display"] else ""
        submeta_html = f'\n      <div class="post-row-submeta">{esc(entry["submeta"])}</div>' if entry["submeta"] else ""

        rows_html.append(f"""  <article class="{row_cls}" data-category="{esc(entry["category"])}" data-search="{esc(entry["search_text"])}">
    {img_block}
    <div class="post-row-content">
      <div class="meta">{" ".join(badge_parts)}{date_sep}</div>
      <h2><a href="{esc(entry["href"])}">{esc(entry["title"])}</a></h2>{submeta_html}
      <p>{esc(entry["summary"])}</p>
      <a class="post-card-more" href="{esc(entry["href"])}">{esc(entry["link_label"])} &rarr;</a>
    </div>
  </article>""")

    content = f"""<div class="page-intro">
  <p class="eyebrow">Übersicht</p>
  <h1>Projekte &amp; Blog</h1>
</div>

<section class="projects-controls" aria-label="Beiträge suchen und filtern">
  <div class="projects-search-row">
    <div class="filter-field projects-search-field">
      <label for="projects-search">Suche</label>
      <input type="search" id="projects-search" class="search-input" placeholder="Stichwort (z. B. KI, Oslo, Buch, Stipendium, Gutachten)...">
    </div>
    <div class="projects-search-status">
      <span id="projects-count" class="filter-count" aria-live="polite">{len(entries)} von {len(entries)} Beiträgen</span>
      <button type="button" id="projects-reset" class="btn btn-sm">Filter zurücksetzen</button>
    </div>
  </div>
  <div class="filter-bar" role="group" aria-label="Nach Kategorie filtern">
    {" ".join(filter_buttons)}
  </div>
</section>

<div class="post-list">
{chr(10).join(rows_html)}
</div>
<p id="projects-empty" class="scholarship-empty" hidden>Keine Beiträge entsprechen den aktuellen Filter- oder Suchkriterien.</p>"""

    filter_js = """(function () {
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.filter-btn'));
  var rows = Array.prototype.slice.call(document.querySelectorAll('.post-row'));
  var searchEl = document.getElementById('projects-search');
  var countEl = document.getElementById('projects-count');
  var emptyEl = document.getElementById('projects-empty');
  var resetEl = document.getElementById('projects-reset');
  var total = rows.length;
  var activeCategory = 'alle';

  function setActiveButton(cat) {
    activeCategory = cat || 'alle';
    buttons.forEach(function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-filter') === activeCategory ? 'true' : 'false');
    });
  }

  function applyFilters() {
    var rawQuery = (searchEl ? searchEl.value : '').trim().toLowerCase();
    var tokens = rawQuery ? rawQuery.split(/\\s+/).filter(Boolean) : [];
    var visible = 0;

    rows.forEach(function (row) {
      var cat = row.getAttribute('data-category');
      var matchCat = (activeCategory === 'alle' || cat === activeCategory);
      var text = row.getAttribute('data-search') || '';
      var matchQuery = true;
      for (var i = 0; i < tokens.length; i += 1) {
        if (text.indexOf(tokens[i]) === -1) {
          matchQuery = false;
          break;
        }
      }
      var show = matchCat && matchQuery;
      row.hidden = !show;
      if (show) visible += 1;
    });

    if (countEl) {
      countEl.textContent = visible + ' von ' + total + ' Beiträgen';
    }
    if (emptyEl) {
      emptyEl.hidden = visible !== 0;
    }
  }

  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      setActiveButton(btn.getAttribute('data-filter'));
      applyFilters();
    });
  });

  if (searchEl) {
    searchEl.addEventListener('input', applyFilters);
  }

  if (resetEl) {
    resetEl.addEventListener('click', function () {
      if (searchEl) searchEl.value = '';
      setActiveButton('alle');
      applyFilters();
    });
  }

  if (window.URLSearchParams) {
    var params = new URLSearchParams(window.location.search);
    var initCat = params.get('kategorie');
    var initQ = params.get('q');
    if (initCat && buttons.some(function (b) { return b.getAttribute('data-filter') === initCat; })) {
      setActiveButton(initCat);
    }
    if (initQ && searchEl) {
      searchEl.value = initQ;
    }
  }

  applyFilters();
})();"""

    return render_layout(
        title="Projekte & Blog",
        description="Übersicht über Projekte, Veranstaltungen, Publikationen, Bücher und Stipendien-Ratgeber von Benedikt Meier.",
        active_nav="projekte",
        root_prefix="../",
        profile=profile,
        content_html=content,
        extra_script=filter_js,
    )


def build_post_detail_page(
    profile: Dict[str, Any],
    post: Dict[str, Any],
    ig_items_for_post: List[Dict[str, Any]],
) -> str:
    root_prefix = "../"
    cover_html = ""
    if post["cover_image"]:
        cover_html = render_figure(
            f"{root_prefix}{post['cover_image']}",
            post["cover_alt"],
            post["cover_aspect"],
            post["cover_caption"],
            css_class="media-figure article-figure",
            fit=post["cover_fit"],
            position=post["cover_position"],
            constrain_portrait=True,
            eager=True,
        )

    body_html = render_markdown(post["body_md"], root_prefix=root_prefix)

    ext_html = ""
    if post["external_url"]:
        raw_url = post["external_url"].strip()
        is_external = raw_url.startswith(("http://", "https://", "mailto:"))
        href = raw_url if is_external else f"{root_prefix}{raw_url}"
        rel_attr = ' rel="noopener noreferrer"' if is_external else ""
        ext_html = (
            f'<p style="margin-top: 1.5rem;">'
            f'<a class="btn" href="{esc(href)}"{rel_attr}>'
            f'{esc(post["external_label"])} &rarr;</a></p>'
        )

    ig_global_enabled = bool(profile.get("instagram", {}).get("enabled", False))
    ig_post_enabled = bool(post.get("instagram_embed_enabled", False))

    if ig_global_enabled and (ig_post_enabled or ig_items_for_post):
        links = []
        if post.get("instagram_post_url"):
            links.append(
                f'<p><a href="{esc(post["instagram_post_url"])}" rel="noopener noreferrer">'
                f'Verknüpften Beitrag auf Instagram öffnen &rarr;</a></p>'
            )
        for item in ig_items_for_post:
            perm = item.get("permalink", "")
            cap = item.get("caption", "")
            if perm:
                links.append(
                    f'<p>{esc(cap)} <a href="{esc(perm)}" rel="noopener noreferrer">Auf Instagram ansehen &rarr;</a></p>'
                )
        ig_slot_html = f"""<aside class="instagram-slot" aria-label="Instagram-Verknüpfung">
  <div class="instagram-slot-head">
    <h3>Instagram</h3>
  </div>
  {"".join(links)}
</aside>"""
    else:
        ig_slot_html = ""

    content = f"""<div class="breadcrumb"><a href="index.html">&larr; Zurück zu Projekte &amp; Blog</a></div>

<article>
  <header class="article-header">
    <div class="article-meta">
      <span class="tag">{esc(post["category"])}</span>
      <span class="meta">{esc(format_post_date(post))}</span>
    </div>
    <h1>{esc(post["title"])}</h1>
    <p class="lead">{esc(post["summary"])}</p>
  </header>

  {cover_html}

  <div class="article-body">
{body_html}
{ext_html}
  </div>

  {ig_slot_html}
</article>"""

    return render_layout(
        title=post["title"],
        description=post["summary"],
        active_nav="projekte",
        root_prefix=root_prefix,
        profile=profile,
        content_html=content,
    )


def load_engagements(cv: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    by_slug: Dict[str, Dict[str, Any]] = {}
    if ENGAGEMENTS_DIR.exists():
        for path in sorted(ENGAGEMENTS_DIR.glob("*.md")):
            meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            slug = str(meta.get("slug") or path.stem).strip()
            by_slug[slug] = {
                "slug": slug,
                "status": str(meta.get("status") or "active").strip(),
                "title": str(meta.get("title") or slug),
                "period": str(meta.get("period") or ""),
                "role": str(meta.get("role") or ""),
                "logo": str(meta.get("logo") or ""),
                "website_url": str(meta.get("website_url") or ""),
                "website_label": str(meta.get("website_label") or "Offizielle Website"),
                "summary": str(meta.get("summary") or ""),
                "body_md": body,
                "source_file": path.name,
            }

    ordered: List[Dict[str, Any]] = []
    seen = set()
    for section_key in ("ausseruniversitaeres", "ehemalige_engagements"):
        for entry in cv.get(section_key, []):
            ds = str(entry.get("detail_slug") or "").strip()
            if ds and ds in by_slug and ds not in seen:
                ordered.append(by_slug[ds])
                seen.add(ds)
    for slug in sorted(by_slug.keys()):
        if slug not in seen:
            ordered.append(by_slug[slug])
            seen.add(slug)
    return ordered, by_slug


def render_cv_entries(
    entries: List[Dict[str, Any]],
    engagement_slugs: set[str] | None = None,
    root_prefix: str = "",
    engagement_href_prefix: str = "engagements/",
) -> str:
    engagement_slugs = engagement_slugs or set()
    blocks = []
    for entry in entries:
        details_html = ""
        if entry.get("details"):
            items = "".join(f"<li>{esc(d)}</li>" for d in entry["details"])
            details_html = f'\n    <ul class="cv-details">{items}</ul>'
        inst_html = f'\n    <div class="cv-inst">{esc(entry["institution"])}</div>' if entry.get("institution") else ""

        action_links: List[str] = []
        detail_slug = str(entry.get("detail_slug") or "").strip()
        if detail_slug and detail_slug in engagement_slugs:
            action_links.append(f'<a href="{esc(engagement_href_prefix + detail_slug)}.html">Ausführliche Beschreibung &rarr;</a>')
        website_url = str(entry.get("website_url") or "").strip()
        if website_url:
            website_label = str(entry.get("website_label") or "Offizielle Website")
            action_links.append(f'<a href="{esc(website_url)}" rel="noopener noreferrer">{esc(website_label)} &nearr;</a>')
        links_html = f'\n    <div class="cv-entry-links">{" ".join(action_links)}</div>' if action_links else ""

        logo_src = entry.get("logo") or ""
        if not logo_src:
            logo_src = ensure_auto_logo(
                f"cv-{entry['titel'][:18]}",
                entry.get("institution") or entry["titel"],
                "#1F3A52",
            )
        logo_alt = f"Logo {entry.get('institution') or entry['titel']}"
        entry_cls = "cv-entry cv-entry--compact" if entry.get("compact") else "cv-entry"
        blocks.append(f"""<div class="{entry_cls}">
  <div class="cv-period">{esc(entry["zeitraum"])}</div>
  <div class="cv-logo-cell">
    <img class="institution-logo" src="{esc(root_prefix + logo_src)}" alt="{esc(logo_alt)}" width="68" height="42" decoding="async" loading="lazy">
  </div>
  <div>
    <div class="cv-role">{esc(entry["titel"])}</div>{inst_html}{details_html}{links_html}
  </div>
</div>""")
    return "\n".join(blocks)


def load_engagement_timelines() -> Dict[str, List[Dict[str, Any]]]:
    path = CONTENT_DIR / "engagement_timelines.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def render_engagement_timeline(
    items: List[Dict[str, Any]],
    root_prefix: str,
    valid_post_slugs: set[str],
) -> str:
    if not items:
        return ""
    rows: List[str] = []
    for item in items:
        is_ph = bool(item.get("placeholder", False))
        item_cls = "timeline-item timeline-item--placeholder" if is_ph else "timeline-item"
        badge_html = '<span class="timeline-placeholder-tag">Platzhalter</span>' if is_ph else ""

        link_html = ""
        post_slug = str(item.get("post_slug") or "").strip()
        if post_slug and post_slug in valid_post_slugs:
            link_html = (
                f'\n          <a class="timeline-link" href="{esc(root_prefix)}projekte/{esc(post_slug)}.html">'
                f'Zum ausführlichen Beitrag &rarr;</a>'
            )

        image = str(item.get("image") or "").strip()
        if image:
            media_html = render_figure(
                f"{root_prefix}{image}",
                str(item.get("image_alt") or item.get("title") or ""),
                str(item.get("image_aspect") or "4 / 3"),
                str(item.get("image_caption") or ""),
                css_class="media-figure timeline-figure",
                position=str(item.get("image_position") or "center"),
                constrain_portrait=False,
            )
            card_html = f"""        <div class="timeline-card">
          <div class="timeline-content">
            <div class="timeline-meta">
              <span class="timeline-date">{esc(item.get("date", ""))}</span>
              {badge_html}
            </div>
            <h3>{esc(item.get("title", ""))}</h3>
            <p>{esc(item.get("text", ""))}</p>{link_html}
          </div>
          <div class="timeline-media">
            {media_html}
          </div>
        </div>"""
        elif is_ph:
            hint = str(item.get("image_hint") or "Passendes Bild ergänzen")
            media_html = (
                '<div class="timeline-media-placeholder" aria-label="Bild-Platzhalter">\n'
                '            <span class="timeline-media-placeholder-label">Bild-Platzhalter</span>\n'
                f'            <span class="timeline-media-placeholder-hint">{esc(hint)}</span>\n'
                '          </div>'
            )
            card_html = f"""        <div class="timeline-card">
          <div class="timeline-content">
            <div class="timeline-meta">
              <span class="timeline-date">{esc(item.get("date", ""))}</span>
              {badge_html}
            </div>
            <h3>{esc(item.get("title", ""))}</h3>
            <p>{esc(item.get("text", ""))}</p>{link_html}
          </div>
          <div class="timeline-media">
            {media_html}
          </div>
        </div>"""
        else:
            card_html = f"""        <div class="timeline-card timeline-card--text-only">
          <div class="timeline-content">
            <div class="timeline-meta">
              <span class="timeline-date">{esc(item.get("date", ""))}</span>
              {badge_html}
            </div>
            <h3>{esc(item.get("title", ""))}</h3>
            <p>{esc(item.get("text", ""))}</p>{link_html}
          </div>
        </div>"""

        rows.append(f"""      <li class="{item_cls}">
{card_html}
      </li>""")

    return f"""<section class="section timeline-section" aria-labelledby="zeitleiste-heading">
  <div class="section-header">
    <h2 id="zeitleiste-heading">Zeitleiste</h2>
  </div>
  <ol class="timeline">
{chr(10).join(rows)}
  </ol>
</section>"""


def build_engagement_detail_page(
    profile: Dict[str, Any],
    engagement: Dict[str, Any],
    all_engagements: List[Dict[str, Any]],
    timeline_items: List[Dict[str, Any]] | None = None,
    valid_post_slugs: set[str] | None = None,
) -> str:
    root_prefix = "../"
    logo_html = ""
    if engagement.get("logo"):
        eng_logo_src = f"{root_prefix}{engagement['logo']}"
        eng_dims = get_image_dimensions(eng_logo_src)
        eng_dim_attr = f' width="{eng_dims[0]}" height="{eng_dims[1]}"' if eng_dims else ""
        logo_html = (
            f'<img class="engagement-logo" src="{esc(eng_logo_src)}" '
            f'alt="Logo {esc(engagement["title"])}"{eng_dim_attr} decoding="async" loading="lazy">'
        )

    eyebrow = f"Engagement · {engagement['period']}" if engagement.get("period") else "Engagement"
    role_html = f'<p class="engagement-role">{esc(engagement["role"])}</p>' if engagement.get("role") else ""
    summary_html = f'<p class="lead">{esc(engagement["summary"])}</p>' if engagement.get("summary") else ""

    ext_html = ""
    if engagement.get("website_url"):
        ext_html = (
            f'<div class="engagement-actions">'
            f'<a class="btn" href="{esc(engagement["website_url"])}" rel="noopener noreferrer">'
            f'{esc(engagement["website_label"])} &nearr;</a></div>'
        )

    body_html = render_markdown(engagement["body_md"], root_prefix=root_prefix)
    timeline_html = render_engagement_timeline(
        timeline_items or [],
        root_prefix=root_prefix,
        valid_post_slugs=valid_post_slugs or set(),
    )

    is_former = engagement.get("status") == "former"
    if is_former:
        breadcrumb_html = (
            '<div class="breadcrumb">'
            '<a href="ehemalige.html">&larr; Zurück zu Ehemalige Engagements</a>'
            ' &middot; <a href="../cv.html#cv-ausseruni">Lebenslauf</a>'
            '</div>'
        )
    else:
        breadcrumb_html = (
            '<div class="breadcrumb">'
            '<a href="../cv.html#cv-ausseruni">&larr; Zurück zum Lebenslauf (Außeruniversitäres)</a>'
            '</div>'
        )

    other_items = []
    for item in all_engagements:
        if item["slug"] == engagement["slug"]:
            continue
        p_txt = f' <span class="meta">({esc(item["period"])})</span>' if item.get("period") else ""
        former_tag = ' <span class="meta">[ehemalig]</span>' if item.get("status") == "former" else ""
        other_items.append(f'<li><a href="{esc(item["slug"])}.html">{esc(item["title"])}</a>{p_txt}{former_tag}</li>')
    more_html = ""
    if other_items:
        more_html = f"""<section class="section" aria-labelledby="weitere-engagements">
  <div class="section-header">
    <h2 id="weitere-engagements">Weitere Engagements</h2>
    <a class="section-link" href="../cv.html#cv-ausseruni">Lebenslauf &rarr;</a>
  </div>
  <ul class="engagement-more-list">
    {"".join(other_items)}
  </ul>
</section>"""

    content = f"""{breadcrumb_html}

<article>
  <header class="article-header engagement-header">
    <div class="engagement-head-row">
      {logo_html}
      <div>
        <p class="eyebrow" style="margin-bottom: 0.35rem;">{esc(eyebrow)}</p>
        <h1 style="margin-bottom: 0.35rem;">{esc(engagement["title"])}</h1>
        {role_html}
      </div>
    </div>
    {summary_html}
    {ext_html}
  </header>

  <div class="article-body">
{body_html}
  </div>
</article>

{timeline_html}

{more_html}"""

    return render_layout(
        title=engagement["title"],
        description=engagement.get("summary") or f"Engagement: {engagement['title']}",
        active_nav="cv",
        root_prefix=root_prefix,
        profile=profile,
        content_html=content,
    )


def build_former_engagements_page(
    profile: Dict[str, Any],
    cv: Dict[str, Any],
    engagement_slugs: set[str] | None = None,
) -> str:
    entries = cv.get("ehemalige_engagements", [])
    content = f"""<div class="breadcrumb"><a href="../cv.html#cv-ausseruni">&larr; Zurück zum Lebenslauf (Außeruniversitäres)</a></div>

<div class="page-intro">
  <p class="eyebrow">Lebenslauf &middot; Außeruniversitäres</p>
  <h1>Ehemalige Engagements</h1>
</div>

<section class="cv-section" style="margin-top: 1.5rem;" aria-label="Liste ehemaliger Engagements">
  {render_cv_entries(entries, engagement_slugs=engagement_slugs, root_prefix="../", engagement_href_prefix="")}
</section>"""

    return render_layout(
        title="Ehemalige Engagements",
        description=f"Ehemalige außeruniversitäre Engagements von {cv['name']}.",
        active_nav="cv",
        root_prefix="../",
        profile=profile,
        content_html=content,
    )


def build_cv_page(
    profile: Dict[str, Any],
    cv: Dict[str, Any],
    engagement_slugs: set[str] | None = None,
) -> str:
    pdf_cfg = profile.get("cv_pdf", {})
    pdf_rel_path = pdf_cfg.get("path", "assets/docs/cv-benedikt-meier.pdf")
    pdf_exists = (BASE_DIR / pdf_rel_path).exists()

    if pdf_exists:
        pdf_action_html = f'<a class="btn btn-primary" href="{esc(pdf_rel_path)}" download>{esc(pdf_cfg.get("label", "PDF herunterladen"))}</a>'
        pdf_note_html = f'<div class="cv-pdf-note">{esc(pdf_cfg.get("note", ""))}</div>' if pdf_cfg.get("note") else ""
    else:
        pdf_action_html = '<span class="btn btn-muted" aria-disabled="true">PDF derzeit nicht hinterlegt</span>'
        pdf_note_html = ""

    qual = cv.get("qualifikationen", {})
    sprachen_text = " · ".join(f'{s["sprache"]} ({s["niveau"]})' for s in qual.get("sprachen", []))

    pub_items = []
    for pub in qual.get("publikationen", []):
        if pub.get("url"):
            pub_items.append(
                f'<li>{esc(pub["zitat"])} — <a href="{esc(pub["url"])}" rel="noopener noreferrer">{esc(pub["url"])}</a></li>'
            )
        else:
            pub_items.append(f'<li>{esc(pub["zitat"])}</li>')

    former_list = cv.get("ehemalige_engagements", [])
    former_link_html = (
        f'\n  <p class="cv-section-more"><a href="engagements/ehemalige.html">'
        f'Ehemalige Engagements ansehen ({len(former_list)}) &rarr;</a></p>'
        if former_list
        else ""
    )

    stip_section_html = ""
    if cv.get("stipendien"):
        stip_section_html = f"""
<section class="cv-section" aria-labelledby="cv-stipendien">
  <h2 class="cv-section-title" id="cv-stipendien">Stipendien</h2>
  {render_cv_entries(cv.get("stipendien", []))}
  <p class="cv-section-more"><a href="stipendien.html">Zur allgemeinen, filterbaren Stipendienübersicht &rarr;</a></p>
</section>"""

    content = f"""<div class="cv-header-bar">
  <div>
    <p class="eyebrow">Lebenslauf</p>
    <h1 style="margin-bottom: 0.25rem;">{esc(cv["name"])}</h1>
    <p class="meta" style="margin-bottom: 0;">Rechtswissenschaften &amp; VWL &middot; Recht &amp; Technologie &middot; Stand: {esc(cv.get("stand", ""))}</p>
  </div>
  <div class="cv-actions">
    {pdf_action_html}
    <button type="button" class="btn" onclick="window.print()">Seite drucken</button>
  </div>
</div>

{pdf_note_html}

<section class="cv-section" aria-labelledby="cv-ausbildung">
  <h2 class="cv-section-title" id="cv-ausbildung">Ausbildung</h2>
  {render_cv_entries(cv.get("ausbildung", []))}
</section>

<section class="cv-section" aria-labelledby="cv-beruf">
  <h2 class="cv-section-title" id="cv-beruf">Berufserfahrung</h2>
  {render_cv_entries(cv.get("berufserfahrung", []))}
</section>

<section class="cv-section" aria-labelledby="cv-ausseruni">
  <h2 class="cv-section-title" id="cv-ausseruni">Außeruniversitäres</h2>
  {render_cv_entries(cv.get("ausseruniversitaeres", []), engagement_slugs=engagement_slugs)}{former_link_html}
</section>
{stip_section_html}
<section class="cv-section" aria-labelledby="cv-qual">
  <h2 class="cv-section-title" id="cv-qual">Qualifikationen</h2>
  <div class="cv-qual-grid">
    <div class="cv-qual-label">Sprachen</div>
    <div>{esc(sprachen_text)}</div>
  </div>
  <div class="cv-qual-grid">
    <div class="cv-qual-label">Publikationen</div>
    <ul class="cv-qual-list">
      {"".join(pub_items)}
    </ul>
  </div>"""
    if qual.get("freizeitaktivitaeten_items"):
        fz_li = []
        for item in qual["freizeitaktivitaeten_items"]:
            txt = esc(item.get("text", ""))
            if item.get("link_url"):
                lbl = esc(item.get("link_label") or "Mehr ansehen")
                fz_li.append(f'<li>{txt} &mdash; <a href="{esc(item["link_url"])}">{lbl} &rarr;</a></li>')
            else:
                fz_li.append(f"<li>{txt}</li>")
        content += f"""
  <div class="cv-qual-grid">
    <div class="cv-qual-label">Freizeitaktivitäten</div>
    <ul class="cv-qual-list">
      {"".join(fz_li)}
    </ul>
  </div>"""
    elif qual.get("freizeitaktivitaeten"):
        content += f"""
  <div class="cv-qual-grid">
    <div class="cv-qual-label">Freizeitaktivitäten</div>
    <div>{esc(qual["freizeitaktivitaeten"])}</div>
  </div>"""
    content += f"""
</section>

<p class="cv-stand">Stand: {esc(cv.get("stand", ""))}</p>"""

    return render_layout(
        title="Lebenslauf (CV)",
        description=f"Lebenslauf von {cv['name']} (Stand: {cv.get('stand', '')}).",
        active_nav="cv",
        root_prefix="",
        profile=profile,
        content_html=content,
    )


def load_music() -> Dict[str, Any]:
    path = CONTENT_DIR / "musik.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def build_music_page(profile: Dict[str, Any], music: Dict[str, Any]) -> str:
    title = str(music.get("title") or "Schlagwerk & Posaune im Orchester")
    lead = str(music.get("lead") or "")
    cards: List[str] = []
    for item in music.get("bilder", []):
        is_ph = bool(item.get("placeholder", False))
        card_cls = "gallery-card gallery-card--placeholder" if is_ph else "gallery-card"
        badge_html = '<span class="timeline-placeholder-tag">Platzhalter</span>' if is_ph else ""
        date_html = f'<span class="meta">{esc(item["date"])}</span>' if item.get("date") else ""
        image = str(item.get("image") or "").strip()
        if image:
            media_html = render_figure(
                image,
                str(item.get("image_alt") or item.get("title") or ""),
                str(item.get("image_aspect") or "4 / 3"),
                str(item.get("caption") or ""),
                css_class="media-figure gallery-figure",
                position=str(item.get("image_position") or "center"),
            )
        else:
            hint = str(item.get("image_hint") or "Passendes Bild ergänzen")
            media_html = (
                '<div class="timeline-media-placeholder" aria-label="Bild-Platzhalter">\n'
                '      <span class="timeline-media-placeholder-label">Bild-Platzhalter</span>\n'
                f'      <span class="timeline-media-placeholder-hint">{esc(hint)}</span>\n'
                '    </div>'
            )
        cap_html = f'<p class="gallery-caption">{esc(item["caption"])}</p>' if (not image and item.get("caption")) else ""
        meta_row = f'<div class="timeline-meta">{date_html}{badge_html}</div>' if (date_html or badge_html) else ""
        cards.append(f"""  <figure class="{card_cls}">
    {media_html}
    <figcaption class="gallery-card-body">
      {meta_row}
      <h2>{esc(item.get("title", ""))}</h2>
      {cap_html}
    </figcaption>
  </figure>""")

    yt = music.get("youtube") or {}
    yt_html = ""
    if yt.get("channel_url") or yt.get("videos"):
        yt_parts = []
        if yt.get("description"):
            yt_parts.append(f'<p>{esc(yt["description"])}</p>')
        if yt.get("channel_url"):
            ch_label = yt.get("channel_label") or "YouTube-Kanal"
            yt_parts.append(
                f'<p style="margin-bottom: 1rem;">'
                f'<a class="btn" href="{esc(yt["channel_url"])}" rel="noopener noreferrer">{esc(ch_label)} &nearr;</a>'
                f'</p>'
            )
        if yt.get("videos"):
            vid_items = "".join(
                f'<li><a href="{esc(v["url"])}" rel="noopener noreferrer">{esc(v["title"])} &nearr;</a></li>'
                for v in yt["videos"]
                if v.get("url")
            )
            if vid_items:
                yt_parts.append(f'<ul class="engagement-more-list">{vid_items}</ul>')
        yt_html = f"""
<section class="section" aria-labelledby="benerimba-heading">
  <div class="section-header">
    <h2 id="benerimba-heading">Aufnahmen &amp; YouTube-Projekt Benerimba</h2>
  </div>
  {chr(10).join("  " + p for p in yt_parts)}
</section>"""

    content = f"""<div class="breadcrumb"><a href="cv.html#cv-qual">&larr; Zurück zum Lebenslauf</a></div>

<div class="page-intro">
  <p class="eyebrow">Freizeitaktivitäten &middot; Musik</p>
  <h1>{esc(title)}</h1>
  <p class="lead">{esc(lead)}</p>
</div>

<div class="gallery-grid">
{chr(10).join(cards)}
</div>{yt_html}"""

    return render_layout(
        title=title,
        description=lead or title,
        active_nav="cv",
        root_prefix="",
        profile=profile,
        content_html=content,
    )


def load_books() -> List[Dict[str, Any]]:
    books: List[Dict[str, Any]] = []
    if not BOOKS_DIR.exists():
        return books
    for path in sorted(BOOKS_DIR.glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        slug = str(meta.get("slug") or path.stem).strip()
        books.append({
            "slug": slug,
            "title": str(meta.get("title") or slug),
            "subtitle": str(meta.get("subtitle") or ""),
            "author": str(meta.get("author") or ""),
            "status": str(meta.get("status") or "gelesen").strip().lower(),
            "date": str(meta.get("date") or ""),
            "publisher": str(meta.get("publisher") or ""),
            "year": str(meta.get("year") or ""),
            "language": str(meta.get("language") or ""),
            "genre": str(meta.get("genre") or ""),
            "summary": str(meta.get("summary") or ""),
            "cover_image": str(meta.get("cover_image") or ""),
            "cover_alt": str(meta.get("cover_alt") or ""),
            "placeholder": bool(meta.get("placeholder", False)),
            "body_md": body,
        })
    books.sort(key=lambda b: (b["date"], b["title"]), reverse=True)
    return books


def _render_book_card(book: Dict[str, Any]) -> str:
    is_current = book["status"] == "aktuell"
    card_cls = "book-card book-card--current" if is_current else "book-card"
    status_label = "Aktuell in Lektüre" if is_current else "Gelesen"
    ph_badge = '<span class="timeline-placeholder-tag">Beitrag in Vorbereitung</span>' if book["placeholder"] else ""
    meta_parts = [p for p in (book["publisher"], book["year"], book["genre"]) if p]
    meta_line = " · ".join(meta_parts)
    sub_html = f'<div class="book-subtitle">{esc(book["subtitle"])}</div>' if book["subtitle"] else ""
    return f"""  <article class="{card_cls}">
    <div class="timeline-meta">
      <span class="tag book-status-tag">{esc(status_label)}</span>
      {ph_badge}
    </div>
    <h3><a href="{esc(book["slug"])}.html">{esc(book["title"])}</a></h3>
    {sub_html}
    <div class="book-author">{esc(book["author"])}</div>
    <p>{esc(book["summary"])}</p>
    <div class="book-meta-line">{esc(meta_line)}</div>
    <a class="post-card-more" href="{esc(book["slug"])}.html">Buchseite öffnen &rarr;</a>
  </article>"""


def build_books_index_page(profile: Dict[str, Any], books: List[Dict[str, Any]]) -> str:
    current = [b for b in books if b["status"] == "aktuell"]
    read = [b for b in books if b["status"] != "aktuell"]

    current_html = ""
    if current:
        current_html = f"""<section class="section" aria-labelledby="aktuell-lesen">
  <div class="section-header">
    <h2 id="aktuell-lesen">Aktuell in Lektüre</h2>
  </div>
  <div class="book-list">
{chr(10).join(_render_book_card(b) for b in current)}
  </div>
</section>"""

    read_html = ""
    if read:
        read_html = f"""<section class="section" aria-labelledby="gelesen-heading">
  <div class="section-header">
    <h2 id="gelesen-heading">Gelesene Bücher &amp; Besprechungen</h2>
  </div>
  <div class="book-list">
{chr(10).join(_render_book_card(b) for b in read)}
  </div>
</section>"""

    content = f"""<div class="breadcrumb"><a href="../cv.html#cv-qual">&larr; Zurück zum Lebenslauf</a></div>

<div class="page-intro">
  <p class="eyebrow">Freizeitaktivitäten &middot; Lesen</p>
  <h1>Bücher-Blog</h1>
  <p class="lead">Notizen, Einordnungen und Besprechungen zu Büchern aus Wirtschaft, Recht, Philosophie und anderen Genres.</p>
</div>

{current_html}
{read_html}"""

    return render_layout(
        title="Bücher-Blog",
        description="Lektürenotizen und Buchbesprechungen von Benedikt Meier.",
        active_nav="cv",
        root_prefix="../",
        profile=profile,
        content_html=content,
    )


def build_book_detail_page(
    profile: Dict[str, Any],
    book: Dict[str, Any],
    all_books: List[Dict[str, Any]],
) -> str:
    root_prefix = "../"
    status_label = "Aktuell in Lektüre" if book["status"] == "aktuell" else "Gelesen"
    ph_badge = '<span class="timeline-placeholder-tag">Beitrag in Vorbereitung</span>' if book["placeholder"] else ""
    sub_html = f'<p class="book-detail-subtitle">{esc(book["subtitle"])}</p>' if book["subtitle"] else ""
    meta_parts = [p for p in (book["publisher"], book["year"], book["language"], book["genre"]) if p]
    meta_line = " · ".join(meta_parts)

    cover_html = ""
    if book["cover_image"]:
        cover_html = render_figure(
            f"{root_prefix}{book['cover_image']}",
            book["cover_alt"] or book["title"],
            "3 / 4",
            "",
            css_class="media-figure article-figure",
            fit="contain",
            constrain_portrait=True,
            eager=True,
        )

    body_html = render_markdown(book["body_md"], root_prefix=root_prefix)

    other_items = []
    for item in all_books:
        if item["slug"] == book["slug"]:
            continue
        other_items.append(f'<li><a href="{esc(item["slug"])}.html">{esc(item["title"])}</a> <span class="meta">({esc(item["author"])})</span></li>')
    more_html = ""
    if other_items:
        more_html = f"""<section class="section" aria-labelledby="weitere-buecher">
  <div class="section-header">
    <h2 id="weitere-buecher">Weitere Bücher</h2>
    <a class="section-link" href="index.html">Alle Bücher &rarr;</a>
  </div>
  <ul class="engagement-more-list">
    {"".join(other_items)}
  </ul>
</section>"""

    content = f"""<div class="breadcrumb"><a href="index.html">&larr; Zurück zum Bücher-Blog</a> &middot; <a href="../projekte/index.html">Projekte &amp; Blog</a> &middot; <a href="../cv.html#cv-qual">Lebenslauf</a></div>

<article>
  <header class="article-header">
    <div class="article-meta">
      <span class="tag book-status-tag">{esc(status_label)}</span>
      {ph_badge}
    </div>
    <h1 style="margin-bottom: 0.35rem;">{esc(book["title"])}</h1>
    {sub_html}
    <p class="book-detail-author">{esc(book["author"])}</p>
    <p class="meta">{esc(meta_line)}</p>
  </header>

  {cover_html}

  <div class="article-body">
{body_html}
  </div>
</article>

{more_html}"""

    return render_layout(
        title=f"{book['title']} — Bücher-Blog",
        description=book["summary"] or f"{book['title']} von {book['author']}",
        active_nav="cv",
        root_prefix=root_prefix,
        profile=profile,
        content_html=content,
    )


def load_scholarship_guides() -> List[Dict[str, Any]]:
    guides: List[Dict[str, Any]] = []
    if not STIP_GUIDES_DIR.exists():
        return guides
    for path in sorted(STIP_GUIDES_DIR.glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        slug = str(meta.get("slug") or path.stem).strip()
        try:
            order = int(str(meta.get("order") or 99))
        except ValueError:
            order = 99
        guides.append({
            "slug": slug,
            "title": str(meta.get("title") or slug),
            "tag": str(meta.get("tag") or "Ratgeber"),
            "order": order,
            "status": str(meta.get("status") or "veroeffentlicht").strip().lower(),
            "date": str(meta.get("date") or ""),
            "summary": str(meta.get("summary") or ""),
            "body_md": body,
        })
    guides.sort(key=lambda g: (g["order"], g["title"]))
    return guides


def build_scholarship_guide_page(
    profile: Dict[str, Any],
    guide: Dict[str, Any],
    all_guides: List[Dict[str, Any]],
) -> str:
    root_prefix = "../"
    is_planned = guide["status"] == "geplant"
    meta_badge = (
        '<span class="timeline-placeholder-tag">Coming soon</span>'
        if is_planned
        else (f'<span class="meta">{esc(format_date_de(guide["date"]))}</span>' if guide["date"] else "")
    )
    body_html = render_markdown(guide["body_md"], root_prefix=root_prefix)

    other_items = []
    for item in all_guides:
        if item["slug"] == guide["slug"]:
            continue
        status_note = ' <span class="meta">[Coming soon]</span>' if item["status"] == "geplant" else ""
        other_items.append(f'<li><a href="{esc(item["slug"])}.html">{esc(item["title"])}</a>{status_note}</li>')
    more_html = ""
    if other_items:
        more_html = f"""<section class="section" aria-labelledby="weitere-ratgeber">
  <div class="section-header">
    <h2 id="weitere-ratgeber">Weitere Stipendien-Ratgeber</h2>
    <a class="section-link" href="../stipendien.html">Zur Stipendienübersicht &rarr;</a>
  </div>
  <ul class="engagement-more-list">
    {"".join(other_items)}
  </ul>
</section>"""

    content = f"""<div class="breadcrumb"><a href="../stipendien.html">&larr; Zurück zum Stipendien-Kompass</a> &middot; <a href="../projekte/index.html">Projekte &amp; Blog</a></div>

<article>
  <header class="article-header">
    <div class="article-meta">
      <span class="tag">{esc(guide["tag"])}</span>
      {meta_badge}
    </div>
    <h1>{esc(guide["title"])}</h1>
    <p class="lead">{esc(guide["summary"])}</p>
  </header>

  <div class="article-body">
{body_html}
  </div>
</article>

{more_html}"""

    return render_layout(
        title=f"{guide['title']} — Stipendien-Ratgeber",
        description=guide["summary"] or guide["title"],
        active_nav="stipendien",
        root_prefix=root_prefix,
        profile=profile,
        content_html=content,
    )


def build_scholarships_page(
    profile: Dict[str, Any],
    stip: Dict[str, Any],
    guides: List[Dict[str, Any]] | None = None,
) -> str:
    entries = stip.get("eintraege", [])
    opts = stip.get("filter_optionen", {})
    guides = guides or []

    def _ordered_values(field: str, is_list: bool = True) -> List[str]:
        configured = list(opts.get(field, []))
        present: List[str] = []
        for entry in entries:
            raw_val = entry.get(field, [] if is_list else "")
            vals = raw_val if is_list else ([raw_val] if raw_val else [])
            for v in vals:
                if v and v not in present:
                    present.append(v)
        ordered = [v for v in configured if v in present]
        for v in present:
            if v not in ordered:
                ordered.append(v)
        return ordered

    def _count_matches(field: str, value: str, is_list: bool = True) -> int:
        total = 0
        for entry in entries:
            raw_val = entry.get(field, [] if is_list else "")
            vals = raw_val if is_list else ([raw_val] if raw_val else [])
            if value in vals:
                total += 1
        return total

    def _render_select(select_id: str, label: str, field: str, is_list: bool = True) -> str:
        values = _ordered_values(field, is_list=is_list)
        options_html = ['<option value="">Alle</option>']
        for val in values:
            cnt = _count_matches(field, val, is_list=is_list)
            options_html.append(f'<option value="{esc(val)}">{esc(val)} ({cnt})</option>')
        return f"""    <div class="filter-field">
      <label for="{esc(select_id)}">{esc(label)}</label>
      <select id="{esc(select_id)}" class="filter-select">
        {"".join(options_html)}
      </select>
    </div>"""

    cards = []
    for entry in entries:
        logo_src = entry.get("logo") or ensure_auto_logo(
            entry["id"],
            entry.get("vergabestelle") or entry.get("name", ""),
            "#1F3A52",
        )

        foerderarten = list(entry.get("foerderart", []))
        fachrichtungen = list(entry.get("fachrichtung", []))
        studienphasen = list(entry.get("studienphase", []))
        regionen = list(entry.get("region", []))
        frist_typ = str(entry.get("frist_typ") or "")

        fach_text = str(entry.get("fachrichtung_detail") or " · ".join(fachrichtungen))
        region_text = str(entry.get("region_detail") or " · ".join(regionen))

        dl_rows: List[str] = []
        if foerderarten:
            dl_rows.append(f"<dt>Förderart</dt><dd>{esc(' · '.join(foerderarten))}</dd>")
        if fach_text:
            dl_rows.append(f"<dt>Fachrichtung</dt><dd>{esc(fach_text)}</dd>")
        if studienphasen:
            dl_rows.append(f"<dt>Studienphase</dt><dd>{esc(' · '.join(studienphasen))}</dd>")
        if region_text:
            dl_rows.append(f"<dt>Region / Ziel</dt><dd>{esc(region_text)}</dd>")
        if entry.get("bewerbungsfrist"):
            dl_rows.append(f"<dt>Frist</dt><dd>{esc(entry['bewerbungsfrist'])}</dd>")
        if entry.get("hinweis"):
            dl_rows.append(f"<dt>Hinweis</dt><dd>{esc(entry['hinweis'])}</dd>")

        info_url = entry.get("info_url", "")
        info_label = entry.get("info_label", "Weiterführende Infos")
        link_html = (
            f'<a class="scholarship-info-link" href="{esc(info_url)}" rel="noopener noreferrer">{esc(info_label)} &rarr;</a>'
            if info_url
            else ""
        )
        foot_html = f'\n    <div class="scholarship-foot">\n      {link_html}\n    </div>' if link_html else ""

        search_blob = build_search_index(
            [
                str(entry.get("name", "")),
                str(entry.get("vergabestelle", "")),
                " ".join(foerderarten),
                " ".join(fachrichtungen),
                str(entry.get("fachrichtung_detail", "")),
                " ".join(studienphasen),
                " ".join(regionen),
                str(entry.get("region_detail", "")),
                frist_typ,
                str(entry.get("bewerbungsfrist", "")),
                str(entry.get("hinweis", "")),
            ]
        )

        cards.append(f"""  <article class="scholarship-card" data-foerderart="{esc('|'.join(foerderarten))}" data-fachrichtung="{esc('|'.join(fachrichtungen))}" data-studienphase="{esc('|'.join(studienphasen))}" data-region="{esc('|'.join(regionen))}" data-frist="{esc(frist_typ)}" data-search="{esc(search_blob)}">
    <div class="scholarship-head">
      <img class="institution-logo institution-logo--sm" src="{esc(logo_src)}" alt="Logo {esc(entry.get('vergabestelle', ''))}" width="54" height="36" decoding="async" loading="lazy">
      <div class="scholarship-head-text">
        <h2>{esc(entry.get("name", ""))}</h2>
        <div class="scholarship-inst">{esc(entry.get("vergabestelle", ""))}</div>
      </div>
    </div>
    <dl class="scholarship-dl">
      {"".join(dl_rows)}
    </dl>{foot_html}
  </article>""")

    disclaimer_html = (
        f'\n<div class="notice-box" role="note">\n  {esc(stip["disclaimer"])}\n</div>\n'
        if stip.get("disclaimer")
        else ""
    )

    guides_html = ""
    if guides:
        guide_cards = []
        for g in guides:
            is_planned = g["status"] == "geplant"
            card_cls = "stip-guide-card stip-guide-card--planned" if is_planned else "stip-guide-card"
            status_badge = '<span class="timeline-placeholder-tag">Coming soon</span>' if is_planned else ""
            link_label = "Vorschau ansehen" if is_planned else "Beitrag lesen"
            guide_cards.append(f"""  <article class="{card_cls}">
    <div class="timeline-meta">
      <span class="tag">{esc(g["tag"])}</span>
      {status_badge}
    </div>
    <h3><a href="stipendien-ratgeber/{esc(g["slug"])}.html">{esc(g["title"])}</a></h3>
    <p>{esc(g["summary"])}</p>
    <a class="stip-guide-link" href="stipendien-ratgeber/{esc(g["slug"])}.html">{esc(link_label)} &rarr;</a>
  </article>""")
        guides_html = f"""
<section class="stip-guides" aria-labelledby="stip-guides-heading">
  <div class="section-header" style="margin-bottom: 0.9rem;">
    <h2 id="stip-guides-heading">Ratgeber &amp; Leitfäden</h2>
  </div>
  <div class="stip-guides-grid">
{chr(10).join(guide_cards)}
  </div>
</section>
"""

    content = f"""<div class="page-intro">
  <p class="eyebrow">Stipendien-Kompass</p>
  <h1>Stipendien &amp; Fördermöglichkeiten</h1>
  <p class="lead">{esc(stip.get("einleitung", ""))}</p>
</div>
{disclaimer_html}{guides_html}
<section class="scholarship-filters" aria-label="Stipendien filtern">
  <div class="filter-grid">
    <div class="filter-field">
      <label for="stip-search">Suche</label>
      <input type="search" id="stip-search" class="search-input" placeholder="Stichwort (z. B. Jura, USA, Oxford)...">
    </div>
{_render_select("filter-foerderart", "Förderart", "foerderart", is_list=True)}
{_render_select("filter-fachrichtung", "Fachrichtung", "fachrichtung", is_list=True)}
{_render_select("filter-studienphase", "Studienphase", "studienphase", is_list=True)}
{_render_select("filter-region", "Region / Ziel", "region", is_list=True)}
{_render_select("filter-frist", "Bewerbungsfrist", "frist_typ", is_list=False)}
  </div>
  <div class="filter-toolbar">
    <label class="filter-checkbox">
      <input type="checkbox" id="filter-include-all-fields" checked>
      <span>Programme für „Alle Fachrichtungen“ bei Fachwahl mit anzeigen</span>
    </label>
    <div class="filter-status">
      <span id="stip-count" class="filter-count" aria-live="polite">{len(entries)} von {len(entries)} Programmen</span>
      <button type="button" id="stip-reset" class="btn btn-sm">Filter zurücksetzen</button>
    </div>
  </div>
</section>

<div class="scholarship-list">
{chr(10).join(cards)}
</div>
<p id="stip-empty" class="scholarship-empty" hidden>Keine Programme entsprechen den aktuellen Filterkriterien.</p>"""

    filter_js = """(function () {
  var cards = Array.prototype.slice.call(document.querySelectorAll('.scholarship-card'));
  var searchEl = document.getElementById('stip-search');
  var foerderartEl = document.getElementById('filter-foerderart');
  var fachEl = document.getElementById('filter-fachrichtung');
  var phaseEl = document.getElementById('filter-studienphase');
  var regionEl = document.getElementById('filter-region');
  var fristEl = document.getElementById('filter-frist');
  var includeAllEl = document.getElementById('filter-include-all-fields');
  var countEl = document.getElementById('stip-count');
  var emptyEl = document.getElementById('stip-empty');
  var resetEl = document.getElementById('stip-reset');
  var total = cards.length;

  function hasToken(attrValue, target) {
    if (!target) return true;
    if (!attrValue) return false;
    return attrValue.split('|').indexOf(target) !== -1;
  }

  function applyFilters() {
    var query = (searchEl ? searchEl.value : '').trim().toLowerCase();
    var tokens = query ? query.split(/\\s+/).filter(Boolean) : [];
    var foerderart = foerderartEl ? foerderartEl.value : '';
    var fach = fachEl ? fachEl.value : '';
    var phase = phaseEl ? phaseEl.value : '';
    var region = regionEl ? regionEl.value : '';
    var frist = fristEl ? fristEl.value : '';
    var includeAll = includeAllEl ? includeAllEl.checked : true;
    var visible = 0;

    cards.forEach(function (card) {
      var matchFoerder = hasToken(card.getAttribute('data-foerderart'), foerderart);
      var matchFach = true;
      if (fach) {
        var fachAttr = card.getAttribute('data-fachrichtung');
        matchFach = hasToken(fachAttr, fach) || (includeAll && fach !== 'Alle Fachrichtungen' && hasToken(fachAttr, 'Alle Fachrichtungen'));
      }
      var matchPhase = hasToken(card.getAttribute('data-studienphase'), phase);
      var matchRegion = hasToken(card.getAttribute('data-region'), region);
      var matchFrist = !frist || card.getAttribute('data-frist') === frist;
      var text = card.getAttribute('data-search') || '';
      var matchQuery = true;
      for (var i = 0; i < tokens.length; i += 1) {
        if (text.indexOf(tokens[i]) === -1) {
          matchQuery = false;
          break;
        }
      }

      var show = matchFoerder && matchFach && matchPhase && matchRegion && matchFrist && matchQuery;
      card.hidden = !show;
      if (show) visible += 1;
    });

    if (countEl) {
      countEl.textContent = visible + ' von ' + total + ' Programmen';
    }
    if (emptyEl) {
      emptyEl.hidden = visible !== 0;
    }
  }

  [searchEl, foerderartEl, fachEl, phaseEl, regionEl, fristEl, includeAllEl].forEach(function (el) {
    if (!el) return;
    el.addEventListener(el === searchEl ? 'input' : 'change', applyFilters);
  });

  if (resetEl) {
    resetEl.addEventListener('click', function () {
      if (searchEl) searchEl.value = '';
      [foerderartEl, fachEl, phaseEl, regionEl, fristEl].forEach(function (el) {
        if (el) el.value = '';
      });
      if (includeAllEl) includeAllEl.checked = true;
      applyFilters();
    });
  }

  applyFilters();
})();"""

    return render_layout(
        title="Stipendien",
        description="Filterbare Übersicht zu Stipendien und Förderprogrammen für Studierende, Promovierende und Erstakademiker:innen.",
        active_nav="stipendien",
        root_prefix="",
        profile=profile,
        content_html=content,
        extra_script=filter_js,
    )


def build_impressum_page(profile: Dict[str, Any]) -> str:
    legal = profile.get("legal", {})
    owner = legal.get("owner_name") or profile["site_title"]
    address = legal.get("address") or legal.get("address_placeholder", "")
    city = legal.get("city") or legal.get("city_placeholder", "")
    email = legal.get("email") or legal.get("email_placeholder", "")
    phone = legal.get("phone") or ""

    email_html = (
        f'E-Mail: <a href="mailto:{esc(email)}">{esc(email)}</a>'
        if "@" in email and not email.startswith("[")
        else esc(email)
    )
    phone_html = f"<br>\n    Telefon: {esc(phone)}" if phone else ""

    content = f"""<div class="page-intro">
  <p class="eyebrow">Rechtliches</p>
  <h1>Impressum</h1>
</div>

<div class="legal-body">
  <h2>Angaben gemäß § 5 DDG</h2>
  <p>
    {esc(owner)}<br>
    {esc(address)}<br>
    {esc(city)}
  </p>

  <h2>Kontakt</h2>
  <p>
    {email_html}{phone_html}
  </p>

  <h2>Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV</h2>
  <p>
    {esc(owner)}<br>
    Anschrift wie oben.
  </p>

  <h2>Hinweis zu externen Links</h2>
  <p>Diese Website enthält Verweise auf externe Websites Dritter, auf deren Inhalte kein Einfluss besteht. Für die Inhalte verlinkter Seiten ist stets die jeweilige Anbieterin bzw. der jeweilige Anbieter verantwortlich.</p>
</div>"""

    return render_layout(
        title="Impressum",
        description="Impressum und Pflichtangaben.",
        active_nav="",
        root_prefix="",
        profile=profile,
        content_html=content,
    )


def build_datenschutz_page(profile: Dict[str, Any]) -> str:
    legal = profile.get("legal", {})
    owner = legal.get("owner_name") or profile["site_title"]
    address = legal.get("address") or legal.get("address_placeholder", "")
    city = legal.get("city") or legal.get("city_placeholder", "")
    email = legal.get("email") or legal.get("email_placeholder", "")
    hosting = legal.get("hosting_provider") or legal.get("hosting_provider_placeholder", "GitHub Pages")

    email_html = (
        f'<a href="mailto:{esc(email)}">{esc(email)}</a>'
        if "@" in email and not email.startswith("[")
        else esc(email)
    )

    content = f"""<div class="page-intro">
  <p class="eyebrow">Rechtliches</p>
  <h1>Datenschutzerklärung</h1>
</div>

<div class="legal-body">
  <h2>1. Verantwortliche Stelle</h2>
  <p>
    {esc(owner)}<br>
    {esc(address)}<br>
    {esc(city)}<br>
    E-Mail: {email_html}
  </p>

  <h2>2. Hosting und Server-Logfiles</h2>
  <p>Diese Website wird statisch ausgeliefert über {esc(hosting)}.</p>
  <p>Beim Aufruf der Seiten können durch den Hosting-Anbieter technisch notwendige Verbindungs- und Server-Logdaten (z. B. IP-Adresse, Zeitpunkt des Zugriffs, aufgerufene Datei, übertragene Datenmenge, Browsertyp und Betriebssystem) verarbeitet werden, um die sichere und zuverlässige Bereitstellung der Website zu gewährleisten (Art. 6 Abs. 1 lit. f DSGVO).</p>

  <h2>3. Keine Analyse-Tracker, keine Cookies, keine externen Schrift-CDNs</h2>
  <p>Diese Website setzt keine Werbe- oder Analyse-Cookies ein, nutzt lokale Systemschriften und lädt keine externen Skripte oder Logos von Drittanbietern.</p>

  <h2>4. Kontaktaufnahme</h2>
  <p>Bei einer Kontaktaufnahme per E-Mail werden die übermittelten Angaben ausschließlich zur Bearbeitung der Anfrage verwendet (Art. 6 Abs. 1 lit. b bzw. lit. f DSGVO).</p>

  <h2>5. Optionale Instagram-Einbindung</h2>
  <p>Eine Instagram-Integration ist derzeit deaktiviert. Es findet beim Seitenaufruf keine Datenübertragung an Meta/Instagram statt.</p>

  <h2>6. Betroffenenrechte</h2>
  <p>Es bestehen nach der DSGVO die Rechte auf Auskunft (Art. 15), Berichtigung (Art. 16), Löschung (Art. 17), Einschränkung der Verarbeitung (Art. 18), Datenübertragbarkeit (Art. 20) und Widerspruch (Art. 21) sowie ein Beschwerderecht bei einer Datenschutz-Aufsichtsbehörde (Art. 77 DSGVO).</p>
</div>"""

    return render_layout(
        title="Datenschutzerklärung",
        description="Datenschutzerklärung dieser persönlichen Website.",
        active_nav="",
        root_prefix="",
        profile=profile,
        content_html=content,
    )


def copy_assets() -> None:
    target = SITE_DIR / "assets"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ASSETS_DIR, target)


def build_site() -> None:
    global _CSS_VERSION
    _IMG_DIM_CACHE.clear()
    _CSS_VERSION = hashlib.sha256((ASSETS_DIR / "css" / "style.css").read_bytes()).hexdigest()[:8]

    profile = load_json(CONTENT_DIR / "profile.json")
    cv = load_json(CONTENT_DIR / "cv.json")
    stip = load_json(CONTENT_DIR / "stipendien.json")
    posts = load_posts()
    post_slugs = {p["slug"] for p in posts}
    engagements, eng_by_slug = load_engagements(cv)
    timelines = load_engagement_timelines()
    music = load_music()
    books = load_books()
    guides = load_scholarship_guides()
    blog_entries = build_blog_entries(posts, books, guides)
    ig_items = load_instagram_items(profile)

    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "projekte").mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "engagements").mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "buecher").mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "stipendien-ratgeber").mkdir(parents=True, exist_ok=True)

    copy_assets()

    (SITE_DIR / "index.html").write_text(
        build_index_page(profile, posts, len(stip.get("eintraege", [])), total_blog_count=len(blog_entries)),
        encoding="utf-8",
    )
    (SITE_DIR / "cv.html").write_text(
        build_cv_page(profile, cv, engagement_slugs=set(eng_by_slug.keys())),
        encoding="utf-8",
    )
    (SITE_DIR / "stipendien.html").write_text(
        build_scholarships_page(profile, stip, guides=guides),
        encoding="utf-8",
    )
    for guide in guides:
        (SITE_DIR / "stipendien-ratgeber" / f"{guide['slug']}.html").write_text(
            build_scholarship_guide_page(profile, guide, guides),
            encoding="utf-8",
        )
    (SITE_DIR / "impressum.html").write_text(build_impressum_page(profile), encoding="utf-8")
    (SITE_DIR / "datenschutz.html").write_text(build_datenschutz_page(profile), encoding="utf-8")
    (SITE_DIR / "robots.txt").write_text(build_robots_txt(), encoding="utf-8")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")

    (SITE_DIR / "projekte" / "index.html").write_text(
        build_projects_index_page(profile, blog_entries), encoding="utf-8"
    )
    for post in posts:
        (SITE_DIR / "projekte" / f"{post['slug']}.html").write_text(
            build_post_detail_page(profile, post, ig_items.get(post["slug"], [])),
            encoding="utf-8",
        )
    (SITE_DIR / "engagements" / "ehemalige.html").write_text(
        build_former_engagements_page(profile, cv, engagement_slugs=set(eng_by_slug.keys())),
        encoding="utf-8",
    )
    for eng in engagements:
        (SITE_DIR / "engagements" / f"{eng['slug']}.html").write_text(
            build_engagement_detail_page(
                profile,
                eng,
                engagements,
                timeline_items=timelines.get(eng["slug"], []),
                valid_post_slugs=post_slugs,
            ),
            encoding="utf-8",
        )

    (SITE_DIR / "musik.html").write_text(build_music_page(profile, music), encoding="utf-8")
    (SITE_DIR / "buecher" / "index.html").write_text(
        build_books_index_page(profile, books),
        encoding="utf-8",
    )
    for book in books:
        (SITE_DIR / "buecher" / f"{book['slug']}.html").write_text(
            build_book_detail_page(profile, book, books),
            encoding="utf-8",
        )

    print(f"Website erfolgreich erzeugt in: {SITE_DIR}")
    print(f"Seiten: 6 Haupt-/Rechtsseiten + 1 Projektübersicht ({len(blog_entries)} Einträge) + {len(posts)} Beitragsdetailseiten + {len(engagements)} Engagement-Seiten + {len(books)} Buchseiten + {len(guides)} Stipendien-Ratgeber + robots.txt")


if __name__ == "__main__":
    build_site()
