"""
Plain-English "what to do" advice for the Excel crawl report.

Everything a person reads as a fix instruction lives here, so the wording can
be edited without touching the report builder. Steps name the real admin
menus for Shopify and WordPress when the crawl looks like one of those, and
fall back to generic wording otherwise.
"""
import re
from urllib.parse import urlparse

# ------------------------------------------------------------ platform
SHOPIFY, WORDPRESS, GENERIC = "shopify", "wordpress", "generic"


def detect_platform(urls):
    """Guess the CMS from the crawled URLs (image/CDN paths give it away)."""
    shopify = wordpress = 0
    for u in urls[:3000]:
        s = u.get("url", "") if isinstance(u, dict) else str(u)
        if "/cdn/shop/" in s or "cdn.shopify.com" in s or "/collections/" in s or "/products/" in s:
            shopify += 1
        if "/wp-content/" in s or "/wp-includes/" in s or "/wp-json/" in s:
            wordpress += 1
    if shopify >= 3 and shopify >= wordpress:
        return SHOPIFY
    if wordpress >= 3:
        return WORDPRESS
    return GENERIC


# Where things live in each admin. {} placeholders are filled by the callers.
WHERE = {
    SHOPIFY: {
        "menu": "Shopify admin → Online Store → Navigation → Main menu",
        "footer": "Shopify admin → Online Store → Navigation → Footer menu",
        "redirect": "Shopify admin → Online Store → Navigation → URL Redirects (top right) → Create URL redirect",
        "meta": "Shopify admin → open the page/product/collection → scroll to 'Search engine listing' → Edit → Meta description",
        "h1": "Shopify admin → Online Store → Themes → Customize → open the page → make the main heading block a Heading (H1), or put the page title in the content as Heading 1",
        "alt": "Shopify admin → Content → Files (or the product's media) → click the image → Add alt text",
        "edit_page": "Shopify admin → open that page, blog post or product → edit the text and fix the link",
        "hide": "Shopify admin → Online Store → Pages → open it → Visibility: Hidden (then add a URL redirect so old links still land somewhere)",
    },
    WORDPRESS: {
        "menu": "WordPress admin → Appearance → Menus (or Appearance → Editor → Navigation for block themes)",
        "footer": "WordPress admin → Appearance → Menus / Widgets (or the footer template part in Appearance → Editor)",
        "redirect": "WordPress admin → your SEO or Redirection plugin (Yoast Premium, Rank Math → Redirections, or the free 'Redirection' plugin) → add a 301 redirect",
        "meta": "WordPress admin → edit the page → Yoast SEO / Rank Math box → Meta description",
        "h1": "WordPress admin → edit the page → make sure the page title is shown, or add one Heading block set to H1",
        "alt": "WordPress admin → Media → Library → click the image → Alternative Text",
        "edit_page": "WordPress admin → edit that page or post → fix the link in the content",
        "hide": "WordPress admin → set the page to Draft or Private (then add a 301 redirect so old links still land somewhere)",
    },
    GENERIC: {
        "menu": "your CMS's main navigation / menu settings",
        "footer": "your CMS's footer menu or footer template",
        "redirect": "your CMS's redirects settings (or the server's redirect rules) → add a 301 redirect",
        "meta": "the page's SEO settings in your CMS → Meta description",
        "h1": "the page editor: give the page one main heading set as Heading 1 (H1)",
        "alt": "the image settings in your CMS → Alt text",
        "edit_page": "your CMS → edit that page → fix the link in the content",
        "hide": "your CMS → unpublish the page (then add a 301 redirect so old links still land somewhere)",
    },
}


def where(platform, what):
    return WHERE.get(platform, WHERE[GENERIC])[what]


# ------------------------------------------------------------ statuses
PLAIN_STATUS = {
    0: "No response - site down, address doesn't exist, or it timed out",
    301: "Moved permanently (redirect)",
    302: "Moved temporarily (redirect)",
    400: "Bad request - the link address is malformed",
    401: "Needs a login",
    403: "Forbidden - often the site blocking crawlers; check in a browser",
    404: "Not found - the page doesn't exist",
    405: "Method not allowed - usually fine in a browser",
    410: "Gone - removed on purpose",
    429: "Too many requests - site throttled the crawler (not broken)",
    500: "Server error - the site crashed on this page",
    502: "Bad gateway - server problem",
    503: "Service unavailable - server busy or throttling the crawler",
    504: "Gateway timeout - server too slow",
    999: "Blocked - LinkedIn blocks all crawlers (not broken)",
}


def plain_status(code, fallback=""):
    if code in PLAIN_STATUS:
        return PLAIN_STATUS[code]
    if isinstance(code, int) and 400 <= code < 500:
        return f"{fallback or 'Client error'} - the link doesn't work"
    if isinstance(code, int) and code >= 500:
        return f"{fallback or 'Server error'} - server problem"
    return fallback


# Statuses that usually mean "a crawler was refused", not "the link is dead"
BOT_BLOCK = {401, 403, 405, 429, 999}

# ------------------------------------------------------------ old / test pages
# Matched against the LAST part of the URL path only, and kept deliberately
# narrow: a wrong "hide this page?" hint is worse than a missing one.
_DISPOSABLE = [
    (r"^(test|testing|test-page|preview|draft|temp|tmp|new-page)(-\d+)?$|-copy(-\d+)?$|^copy-of-",
     "looks like a test/draft page"),
    (r"^(coming-soon|under-construction|placeholder)$", "looks like a placeholder page"),
    (r"competition|giveaway|sweepstake", "looks like a competition (ended?)"),
    (r"black-friday|cyber-monday|(^|-)(aw|ss)\d\d(-|$)|(sale|launch|campaign|christmas|xmas)-?(19|20)\d\d"
     r"|(19|20)\d\d-?(sale|launch|campaign|christmas|xmas)",
     "looks like an old campaign/season page"),
    (r"lookbook|look-book", "looks like a seasonal lookbook (old?)"),
    (r"^(search-results|store-login|bundle-page)$", "looks like an internal/utility page"),
]


def archive_kind(url):
    """'tag archive', 'category archive' ... for CMS listing pages, else ''."""
    path = urlparse(url or "").path.lower().strip("/")
    parts = path.split("/") if path else []
    if not parts:
        return ""
    first = parts[0]
    if first in ("tag", "tags") or "tagged" in parts:
        return "tag archives"
    if first in ("category", "categories"):
        return "category archives"
    if first == "author":
        return "author archives"
    if re.fullmatch(r"[a-z]+(_[a-z]+)+", first):   # WordPress custom taxonomies: product_types, webinar_types
        return "taxonomy archives"
    if len(parts) >= 2 and parts[-2] == "page" and parts[-1].isdigit():
        return "paginated listing pages"
    return ""


def archive_action(platform):
    if platform == WORDPRESS:
        return ("Don't write these one by one. Tag and taxonomy archives usually shouldn't be in Google at "
                "all: Yoast → Settings → Categories & tags (or Rank Math → Titles & Meta → Tags / "
                "custom taxonomies) → turn 'Show in search results' off. For category archives you want "
                "found, set a meta description template there, or add a description to each category.")
    if platform == SHOPIFY:
        return ("Collection and blog-tag listing pages: give important collections a meta description "
                "(Shopify admin → Products → Collections → open it → Search engine listing). Tag-filtered "
                "pages (/tagged/) usually shouldn't be indexed - most Shopify themes already noindex them.")
    return ("These are automatic listing pages. Set a meta description template in your CMS/SEO plugin, "
            "or noindex the ones that don't need to be found in Google (tag and author archives usually).")


def disposable_reason(url):
    """Why a URL looks like an old, test or utility page - or '' if it doesn't."""
    path = urlparse(url or "").path.lower().rstrip("/")
    last = path.rsplit("/", 1)[-1]
    if not last:
        return ""
    for pattern, reason in _DISPOSABLE:
        if re.search(pattern, last):
            return reason
    return ""


# ------------------------------------------------------------ per-row actions
def link_action(platform, position, internal, code, target):
    """What to do about one broken link row."""
    position = (position or "").lower()
    if code in BOT_BLOCK and not internal:
        return ("Open the link in your browser. If it loads, the site just blocks crawlers - "
                "no action needed. If it doesn't, update or remove the link.")
    if position == "image":
        return ("The image file is missing. Re-upload it, or remove it from this page "
                f"({where(platform, 'edit_page')}).")
    if position == "navigation":
        fix = f"It's in the menu, so one change fixes every page that shows it: {where(platform, 'menu')}."
    elif position == "footer":
        fix = f"It's in the footer, so one change fixes every page that shows it: {where(platform, 'footer')}."
    else:
        fix = f"Edit this page and update or remove the link: {where(platform, 'edit_page')}."
    if internal and code in (404, 410):
        fix += (" If the old page was moved or replaced, also redirect the dead URL to the "
                f"closest live page: {where(platform, 'redirect')}.")
    elif not internal:
        fix = ("The other site moved or removed this page. Find its new address and update "
               "the link, or remove it. " + fix)
    return fix


def language_section_action(platform, seg):
    plugin = {WORDPRESS: " (WPML / Polylang / TranslatePress)",
              SHOPIFY: " (Shopify Markets / Translate & Adapt, or a translation app)"}.get(platform, "")
    return (f"Many links in the /{seg}/ language version point to pages that don't exist. Usually the "
            f"translated menu links to pages that were never translated or were deleted. Check the "
            f"/{seg}/ menu in your translation settings{plugin}: point those items at pages that "
            f"exist, translate the missing pages, or remove the items. Full list on the tab.")


def page_action(platform, issue, url):
    """What to do about one page in the H1 / Meta Missing tabs."""
    kind = archive_kind(url)
    if kind:
        return f"Automatic listing page ({kind[:-1]}). " + archive_action(platform)
    reason = disposable_reason(url)
    if reason:
        return (f"Check first: {reason}. If it's no longer needed, hide/unpublish it instead of "
                f"fixing it: {where(platform, 'hide')}.")
    if issue == "meta":
        return ("Write a meta description (about 120-155 characters: what the page is and why "
                f"to click): {where(platform, 'meta')}.")
    return f"Give the page one main heading (H1) that says what it's about: {where(platform, 'h1')}."


_DECORATIVE = re.compile(r"icon|logo|arrow|spacer|divider|pixel|blank|chevron|badge|\.svg($|\?)", re.I)


def alt_action(platform, issue, src):
    if issue == "No alt attribute":
        return ("Add alt text describing what the image shows (or alt=\"\" if purely decorative): "
                f"{where(platform, 'alt')}.")
    if _DECORATIVE.search(src or ""):
        return "Probably decorative (icon/logo/divider) - no action needed."
    return ("Fine if decorative. If it shows a product, person or information, add alt text: "
            f"{where(platform, 'alt')}.")


def server_error_action(code, internal):
    if code == 0:
        return ("Open it in a browser. If it fails there too, the address is wrong or the site "
                "is gone - update or remove the link." if not internal else
                "Open it in a browser. If it fails there too, ask the developer/host - the page "
                "times out or the server refuses the connection.")
    if code in (503, 429):
        return ("Usually the server throttling the crawler. Re-crawl more slowly; only act if "
                "it still fails in a browser.")
    if internal:
        return ("Open it in a browser. If it errors, send the URL to the developer/host - the "
                "page is crashing.")
    return "The other site has a problem. Check later; remove the link if it stays broken."


# ------------------------------------------------------------ summary How To Fix
def how_to_fix(platform, issue):
    w = lambda k: where(platform, k)
    return {
        "404s": ("Open each link in your browser first (403s are usually the other site blocking "
                 "crawlers). For real dead links, find the new address on that site and update "
                 "the link, or remove it. The '404s' tab's What to do column says where each link is."),
        "Pages Broken links": (f"Start with the Action Plan tab: links in the menu or footer are one fix "
                               f"each ({w('menu')}). For links in page text, edit that page. Then redirect "
                               f"each dead URL to the closest live page so old links and Google still land "
                               f"somewhere: {w('redirect')}."),
        "H1 Missing": (f"Give every page one main heading (H1) that says what it's about: {w('h1')}. "
                       "Old, test or campaign pages are better hidden than fixed."),
        "Meta Missing": (f"Write a unique 120-155 character description for each page: {w('meta')}. "
                         "Old, test or campaign pages are better hidden than fixed."),
        "Missing Alt Text": (f"Describe each listed image in its alt text: {w('alt')}. Images with "
                             "empty alt=\"\" are fine if purely decorative."),
        "Server Errors": ("Open each URL in a browser. If it errors there too, send the list to the "
                          "developer/host. If it loads, the server was throttling the crawler - "
                          "re-crawl more slowly."),
        "Not Checked (Rate Limited)": ("Not a website problem. In the crawler's Settings set "
                                       "Concurrent Requests to 1-2 and Crawl Delay to 2+ seconds, "
                                       "then re-crawl to check these URLs."),
    }.get(issue, "")
