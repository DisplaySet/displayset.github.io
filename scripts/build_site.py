#!/usr/bin/env python3
import argparse
import json
import re
import sys
from collections import Counter
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "site_data" / "site.json"
START_MARKER = "<!-- APP_DIRECTORY_START -->"
END_MARKER = "<!-- APP_DIRECTORY_END -->"
FAVICON_LINK = '<link rel="icon" type="image/x-icon" href="/favicon.ico">'
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
REQUIRED_SOCIAL_META = (
    "og:type",
    "og:site_name",
    "og:url",
    "og:title",
    "og:description",
    "og:locale",
    "og:image",
    "twitter:card",
    "twitter:title",
    "twitter:description",
    "twitter:image",
)


class PageInspector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.title_parts = []
        self.in_title = False
        self.ignored_text_tags = []
        self.text_parts = []
        self.accessible_text = []
        self.meta = {}
        self.canonicals = []
        self.alternates = []
        self.favicons = []
        self.h1_count = 0
        self.directory_count = 0
        self.app_card_depth = 0
        self.app_card_count = 0
        self.app_card_hrefs = []
        self.app_card_images = []
        self.cross_promo_count = 0
        self.cross_promo_script_count = 0
        self.screenshot_images = []
        self.webp_sources = []

    @property
    def title(self):
        return "".join(self.title_parts).strip()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag in ("script", "style"):
            self.ignored_text_tags.append(tag)
        if tag == "html":
            self.lang = attrs.get("lang", "")
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            key = attrs.get("name") or attrs.get("property")
            if key:
                self.meta.setdefault(key, []).append(attrs.get("content", ""))
        elif tag == "link":
            rel = set(attrs.get("rel", "").lower().split())
            href = attrs.get("href", "")
            if "canonical" in rel:
                self.canonicals.append(href)
            if "alternate" in rel:
                self.alternates.append((attrs.get("hreflang", ""), href))
            if "icon" in rel:
                self.favicons.append(href)
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "section" and "app-directory" in attrs.get("class", "").split():
            self.directory_count += 1
        elif tag == "li" and "app-card" in attrs.get("class", "").split():
            self.app_card_count += 1
            self.app_card_depth += 1
        elif tag == "a" and self.app_card_depth:
            href = attrs.get("href")
            if href:
                self.app_card_hrefs.append(href)
        elif tag == "img":
            if self.app_card_depth:
                self.app_card_images.append(
                    {
                        key: attrs.get(key, "")
                        for key in ("src", "width", "height", "loading", "decoding", "alt")
                    }
                )
            elif attrs.get("src", "").startswith("assets/screenshots/"):
                self.screenshot_images.append(
                    {
                        key: attrs.get(key, "")
                        for key in ("src", "width", "height", "loading", "decoding", "alt")
                    }
                )
        elif tag == "source" and attrs.get("type") == "image/webp":
            self.webp_sources.append(attrs.get("srcset", ""))
        if tag == "nav" and attrs.get("id") == "hddevteam-cross-promo":
            self.cross_promo_count += 1
        if tag == "script" and "cross-promo.js" in attrs.get("src", ""):
            self.cross_promo_script_count += 1
        for key in ("aria-label", "alt", "title"):
            if attrs.get(key):
                self.accessible_text.append(attrs[key])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "li" and self.app_card_depth:
            self.app_card_depth -= 1
        elif self.ignored_text_tags and tag == self.ignored_text_tags[-1]:
            self.ignored_text_tags.pop()

    def handle_data(self, data):
        if self.ignored_text_tags:
            return
        self.text_parts.append(data)
        if self.in_title:
            self.title_parts.append(data)


def parse_page(markup):
    page = PageInspector()
    page.feed(markup)
    page.close()
    return page


def absolute_url(base_url, path):
    return base_url.rstrip("/") + path


def load_config():
    with CONFIG_PATH.open(encoding="utf-8") as file:
        config = json.load(file)

    base_url = config.get("base_url", "")
    parsed_base = urlsplit(base_url)
    if parsed_base.scheme != "https" or not parsed_base.netloc or parsed_base.path:
        raise ValueError("base_url must be an HTTPS origin without a path")

    pages = config.get("pages", {})
    if len(pages) != 11:
        raise ValueError("Expected configuration for all 11 public HTML pages")
    canonical_paths = set()
    for source_path, page in pages.items():
        if not (ROOT / source_path).is_file():
            raise ValueError(f"Configured page does not exist: {source_path}")
        canonical_path = page.get("canonical", "")
        if not canonical_path.startswith("/") or "?" in canonical_path or "#" in canonical_path:
            raise ValueError(f"Invalid canonical path for {source_path}: {canonical_path}")
        if canonical_path in canonical_paths:
            raise ValueError(f"Duplicate canonical path: {canonical_path}")
        canonical_paths.add(canonical_path)
        expected_lang = "zh-Hans" if source_path.startswith("zh-hans-") or source_path == "zh-hans.html" else "en"
        if page.get("lang") != expected_lang:
            raise ValueError(f"Unexpected language for {source_path}: {page.get('lang')}")

    canonical_pages = {page["canonical"]: page for page in pages.values()}
    for source_path, page in pages.items():
        for language, target_path in page.get("alternates", {}).items():
            target_page = canonical_pages.get(target_path)
            if target_page is None:
                raise ValueError(f"Invalid language alternate on {source_path}: {target_path}")
            if language != "x-default" and target_page["lang"] != language:
                raise ValueError(f"Language alternate does not match {target_path}: {language}")
            if language != "x-default":
                reciprocal = page["canonical"] in target_page.get("alternates", {}).values()
                if not reciprocal:
                    raise ValueError(f"Language alternate is not reciprocal: {source_path} <-> {target_path}")

    directory_pages = set(config.get("directory_pages", []))
    expected_directory_pages = {
        "index.html",
        "zh-hans.html",
        "displaypilot.html",
        "zh-hans-displaypilot.html",
    }
    if directory_pages != expected_directory_pages:
        raise ValueError("The app directory must appear on the four primary product pages")

    apps = config.get("apps", [])
    if len(apps) != 5 or len({app.get("id") for app in apps}) != len(apps):
        raise ValueError("The cross-site directory must contain five uniquely identified apps")
    for app in apps:
        for key in (
            "name_en",
            "name_zh",
            "description_en",
            "description_zh",
            "url_en",
            "url_zh",
            "icon_source_url",
            "icon",
        ):
            if not app.get(key):
                raise ValueError(f"Missing {key} for app {app.get('id', '<unknown>')}")
        if re.search(r"[\u3400-\u9fff（）()]", app["name_en"] + app["description_en"]):
            raise ValueError(f"English app copy must not contain Chinese or parentheses: {app['id']}")
        if re.search(r"[（）()]", app["name_zh"] + app["description_zh"]):
            raise ValueError(f"Chinese app copy must not use parentheses: {app['id']}")
        for key in ("url_en", "url_zh", "icon_source_url"):
            parsed_url = urlsplit(app[key])
            if parsed_url.scheme != "https" or not parsed_url.netloc:
                raise ValueError(f"App URLs must use HTTPS: {app[key]}")
        official_hosts = {urlsplit(app[key]).hostname for key in ("url_en", "url_zh")}
        if urlsplit(app["icon_source_url"]).hostname not in official_hosts:
            raise ValueError(f"App icon source must be on its official site: {app['icon_source_url']}")
        if "displaypreset" in app["id"].lower() or "displaypilot" in app["id"].lower():
            raise ValueError("Do not list this site's own apps in the other-app directory")
        icon_path = Path(app["icon"])
        if icon_path.is_absolute() or ".." in icon_path.parts or not (ROOT / icon_path).is_file():
            raise ValueError(f"Missing or invalid local app icon: {app['icon']}")
        icon_bytes = (ROOT / icon_path).read_bytes()
        if not icon_bytes or len(icon_bytes) > 100_000:
            raise ValueError(f"Local app icon must be nonempty and under 100 KB: {app['icon']}")
        if icon_path.suffix == ".webp" and icon_bytes[:4] != b"RIFF":
            raise ValueError(f"Invalid WebP app icon: {app['icon']}")
        if icon_path.suffix == ".svg" and b"<svg" not in icon_bytes[:1024]:
            raise ValueError(f"Invalid SVG app icon: {app['icon']}")

    favicon_path = Path(config.get("favicon", ""))
    if favicon_path.is_absolute() or ".." in favicon_path.parts or not (ROOT / favicon_path).is_file():
        raise ValueError("favicon.ico is missing")
    if (ROOT / favicon_path).read_bytes()[:4] != b"\x00\x00\x01\x00":
        raise ValueError("favicon.ico has an invalid ICO signature")
    for webp_path in (
        "assets/screenshots/display-profiles.webp",
        "assets/screenshots/display-profiles-zh.webp",
    ):
        webp_file = ROOT / webp_path
        if not webp_file.is_file():
            raise ValueError(f"Missing optimized screenshot: {webp_path}")
        webp_bytes = webp_file.read_bytes()
        if webp_bytes[:4] != b"RIFF" or webp_bytes[8:12] != b"WEBP":
            raise ValueError(f"Invalid WebP screenshot: {webp_path}")

    return config


def render_app_directory(page, apps):
    is_chinese = page["lang"] == "zh-Hans"
    heading = "更多应用" if is_chinese else "Explore our other apps"
    visit_text = "访问应用网站" if is_chinese else "Visit app website"
    language = "zh" if is_chinese else "en"
    cards = []
    for app in apps:
        name = app["name_zh" if is_chinese else "name_en"]
        description = app["description_zh" if is_chinese else "description_en"]
        url = app["url_zh" if is_chinese else "url_en"]
        safe_name = escape(name, quote=True)
        safe_url = escape(url, quote=True)
        safe_icon = escape(app["icon"], quote=True)
        cards.append(
            "    <li class=\"app-card\" data-app-id=\"" + escape(app["id"], quote=True) + "\">\n"
            "      <div class=\"app-card-heading\">\n"
            f"        <img class=\"app-icon\" src=\"{safe_icon}\" width=\"56\" height=\"56\" "
            f"loading=\"lazy\" decoding=\"async\" alt=\"\">\n"
            f"        <h3><a translate=\"no\" href=\"{safe_url}\">{safe_name}</a></h3>\n"
            "      </div>\n"
            f"      <p>{escape(description)}</p>\n"
            f"      <a class=\"app-link\" href=\"{safe_url}\" "
            f"aria-label=\"{escape(visit_text + ': ' + name, quote=True)}\">{visit_text}</a>\n"
            "    </li>"
        )
    section = (
        '<section class="app-directory" aria-labelledby="more-apps-heading">\n'
        f"  <h2 id=\"more-apps-heading\">{heading}</h2>\n"
        '  <ul class="app-directory-grid">\n'
        + "\n".join(cards)
        + "\n  </ul>\n"
        "</section>"
    )
    return f"{START_MARKER}\n{section}\n{END_MARKER}"


def insert_favicon(markup):
    page = parse_page(markup)
    if page.favicons:
        if page.favicons != ["/favicon.ico"]:
            raise ValueError("Existing favicon declaration must remain /favicon.ico")
        return markup
    viewport = re.search(
        r"<meta\b(?=[^>]*\bname=[\"']viewport[\"'])[^>]*>",
        markup,
        flags=re.IGNORECASE,
    )
    if viewport is None:
        raise ValueError("Cannot add favicon without a viewport declaration")
    return markup[: viewport.end()] + "\n  " + FAVICON_LINK + markup[viewport.end() :]


def replace_directory(markup, directory):
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    matches = list(pattern.finditer(markup))
    if len(matches) > 1:
        raise ValueError("Found multiple app directory generated blocks")
    if matches:
        return pattern.sub(directory, markup, count=1)
    if START_MARKER in markup or END_MARKER in markup:
        raise ValueError("Found an incomplete app directory generated block")
    if markup.count("</main>") != 1:
        raise ValueError("Expected exactly one closing main tag for app directory insertion")
    return markup.replace("</main>", directory + "\n  </main>", 1)


def expected_directory_images(apps):
    return [
        {
            "src": app["icon"],
            "width": "56",
            "height": "56",
            "loading": "lazy",
            "decoding": "async",
            "alt": "",
        }
        for app in apps
    ]


def validate_site(generated, config):
    base_url = config["base_url"]
    pages = config["pages"]
    canonical_urls = []
    for source_path, page_config in pages.items():
        markup = generated[source_path]
        inspected = parse_page(markup)
        expected_canonical = absolute_url(base_url, page_config["canonical"])
        canonical_urls.append(expected_canonical)
        if inspected.lang != page_config["lang"]:
            raise ValueError(f"Wrong lang on {source_path}: {inspected.lang}")
        if not inspected.title or inspected.h1_count != 1:
            raise ValueError(f"{source_path} must have a title and exactly one H1")
        if len(inspected.meta.get("description", [])) != 1:
            raise ValueError(f"{source_path} must have exactly one meta description")
        if inspected.canonicals != [expected_canonical]:
            raise ValueError(f"Canonical URL changed or is invalid on {source_path}")
        expected_alternates = {
            language: absolute_url(base_url, path)
            for language, path in page_config.get("alternates", {}).items()
        }
        actual_alternates = dict(inspected.alternates)
        if len(actual_alternates) != len(inspected.alternates) or actual_alternates != expected_alternates:
            raise ValueError(f"Language alternates changed or are invalid on {source_path}")
        for key in REQUIRED_SOCIAL_META:
            if len(inspected.meta.get(key, [])) != 1 or not inspected.meta[key][0]:
                raise ValueError(f"Missing or duplicate {key} on {source_path}")
        if inspected.meta["og:url"] != [expected_canonical]:
            raise ValueError(f"og:url does not match canonical on {source_path}")
        if inspected.favicons != ["/favicon.ico"]:
            raise ValueError(f"Missing or duplicate favicon link on {source_path}")
        if inspected.cross_promo_count != 1 or inspected.cross_promo_script_count != 1:
            raise ValueError(f"HDDevTeam cross-promo must remain present on {source_path}")
        if page_config["lang"] == "en":
            copy = "".join(
                inspected.text_parts
                + inspected.accessible_text
                + inspected.meta.get("description", [])
                + inspected.meta.get("og:title", [])
                + inspected.meta.get("og:description", [])
                + inspected.meta.get("twitter:title", [])
                + inspected.meta.get("twitter:description", [])
            )
            if re.search(r"[\u3400-\u9fff]", copy):
                raise ValueError(f"English page contains Chinese copy: {source_path}")
            if re.search(r"[（）()]", copy):
                raise ValueError(f"English interface copy must not use parentheses: {source_path}")

        if source_path in config["directory_pages"]:
            if inspected.directory_count != 1 or inspected.app_card_count != len(config["apps"]):
                raise ValueError(f"App directory must contain exactly five cards on {source_path}")
            expected_urls = [
                app["url_zh" if page_config["lang"] == "zh-Hans" else "url_en"]
                for app in config["apps"]
            ]
            if Counter(inspected.app_card_hrefs) != Counter({url: 2 for url in expected_urls}):
                raise ValueError(f"App directory links changed on {source_path}")
            if inspected.app_card_images != expected_directory_images(config["apps"]):
                raise ValueError(f"App directory icons or image attributes changed on {source_path}")
        elif inspected.directory_count or inspected.app_card_count:
            raise ValueError(f"Unexpected app directory on {source_path}")

        expected_webp_sources = {
            "index.html": ["assets/screenshots/display-profiles.webp"],
            "zh-hans.html": ["assets/screenshots/display-profiles-zh.webp"],
        }
        if inspected.webp_sources != expected_webp_sources.get(source_path, []):
            raise ValueError(f"Unexpected WebP screenshot sources on {source_path}")
        if source_path in {
            "index.html",
            "zh-hans.html",
            "displaypilot.html",
            "zh-hans-displaypilot.html",
        }:
            if not inspected.screenshot_images:
                raise ValueError(f"Expected product screenshots in {source_path}")
            for image in inspected.screenshot_images:
                if not image["width"] or not image["height"]:
                    raise ValueError(f"Screenshot dimensions missing in {source_path}: {image['src']}")
                if image["loading"] != "lazy" or image["decoding"] != "async":
                    raise ValueError(f"Screenshot loading attributes missing in {source_path}: {image['src']}")

    if len(canonical_urls) != len(set(canonical_urls)):
        raise ValueError("Canonical URLs must be unique")

    sitemap_path = ROOT / "sitemap.xml"
    sitemap_root = ET.parse(sitemap_path).getroot()
    sitemap_urls = [
        node.text
        for node in sitemap_root.findall(
            f"{{{SITEMAP_NAMESPACE}}}url/{{{SITEMAP_NAMESPACE}}}loc"
        )
    ]
    if Counter(sitemap_urls) != Counter(canonical_urls):
        raise ValueError("sitemap.xml must contain the public canonical URLs and exclude aliases")
    if any(url.endswith("/index.html") for url in sitemap_urls):
        raise ValueError("sitemap.xml must not include the /index.html alias")
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
    if "User-agent: *" not in robots or "Allow: /" not in robots:
        raise ValueError("robots.txt must allow normal crawling")
    if f"Sitemap: {base_url}/sitemap.xml" not in robots:
        raise ValueError("robots.txt must point to sitemap.xml")

    index = parse_page(generated["index.html"])
    if len(index.meta.get("google-site-verification", [])) != 1:
        raise ValueError("Google Search Console verification tag must be preserved")
    if len(index.meta.get("msvalidate.01", [])) != 1:
        raise ValueError("Bing Webmaster verification tag must be preserved")
    if "1.1.2" not in (ROOT / "displaypilot-appcast.xml").read_text(encoding="utf-8"):
        raise ValueError("DisplayPilot release history or appcast is missing")


def build(check_only=False):
    config = load_config()
    directory_pages = set(config["directory_pages"])
    originals = {
        source_path: (ROOT / source_path).read_text(encoding="utf-8")
        for source_path in config["pages"]
    }
    generated = {}
    for source_path, original in originals.items():
        rendered = insert_favicon(original)
        if source_path in directory_pages:
            page_config = config["pages"][source_path]
            rendered = replace_directory(
                rendered,
                render_app_directory(page_config, config["apps"]),
            )
        generated[source_path] = rendered

    validate_site(generated, config)
    changed = [
        source_path
        for source_path in config["pages"]
        if generated[source_path] != originals[source_path]
    ]
    if check_only:
        if changed:
            raise ValueError(
                "Generated root pages are out of date; run python3 scripts/build_site.py "
                f"to update: {', '.join(changed)}"
            )
        print(f"Validated {len(generated)} root HTML pages and the static app directory")
        return

    for source_path in changed:
        (ROOT / source_path).write_text(generated[source_path], encoding="utf-8")
    print(f"Updated {len(changed)} root HTML pages with the favicon and static app directory")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate and validate the root static site.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate the committed root pages without writing changes.",
    )
    args = parser.parse_args()
    try:
        build(check_only=args.check)
    except (OSError, ValueError, json.JSONDecodeError, ET.ParseError) as error:
        print(f"Site build failed: {error}", file=sys.stderr)
        sys.exit(1)
