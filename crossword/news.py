"""Freeze an English day pack. WP post timestamps are publisher metadata, not search dates."""

from __future__ import annotations
import html, re, time, os, json
from datetime import date, datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import httpx
from bs4 import BeautifulSoup
from .storage import PRIVATE, save, frozen, read, key, now
from .schema import Article

IST = timezone(timedelta(hours=5, minutes=30))
S, E, C = "sports", "entertainment", "current_affairs"
GROUPS = (S, E, C)
FEEDS = {
    "www.newsonair.gov.in": {S: [11], C: [39, 41706, 388]},
    "www.siasat.com": {
        S: [16],
        E: [9, 37, 36, 360267, 740458, 761925],
        C: [14, 2, 45, 40, 471526],
    },
    "www.koimoi.com": {E: []},
}


def clean(value):
    text = BeautifulSoup(value, "html.parser")
    for tag in text.select(
        "script, style, nav, aside, footer, iframe, figure, .related-posts, .sharedaddy, .code-block, .wp-block-embed, .social-share, .wp-block-buttons"
    ):
        tag.decompose()
    for p in text.find_all(["p", "h2", "h3", "li", "div"]):
        if re.match(
            r"^(Also read|Read more|Must Read|Follow us|Subscribe|For more|Trending|Get the latest|Join us|Click here)\b",
            p.get_text(strip=True),
            re.I,
        ):
            p.decompose()
    return " ".join(
        html.unescape(text.get_text(" ", strip=True)).replace("\u200b", "").split()
    )


def tokens(s):
    return {
        w
        for w in re.findall("[a-z]{4,}", s.lower())
        if w
        not in {
            "from",
            "after",
            "over",
            "this",
            "that",
            "with",
            "india",
            "more",
            "news",
            "into",
            "first",
            "says",
            "than",
            "amid",
            "have",
            "will",
            "world",
        }
    }


def stamp(value):
    d = datetime.fromisoformat(value)
    if d.tzinfo is None:
        raise ValueError("Timestamp lacks timezone")
    return d.astimezone(timezone.utc)


def verify_article(a, day):
    x = Article.model_validate(a)
    if x.published_date != day or any(
        stamp(v).astimezone(IST).date().isoformat() != day
        for v in (x.published_utc, x.modified_utc)
    ):
        raise ValueError("Original publication or last update outside day")
    if not x.publication_field or not x.event:
        raise ValueError("Missing source evidence")
    return a


def from_wp(raw, day, host):
    dt = stamp(raw["date_gmt"] + "Z")
    if raw["date"][:10] != day or dt.astimezone(IST).date().isoformat() != day:
        raise ValueError("Conflicting publisher date")
    if not raw.get("modified_gmt"):
        raise ValueError("Missing edit timestamp")
    if urlparse(raw["link"]).hostname not in {host, host.removeprefix("www.")}:
        raise ValueError("Unrecognised publisher")
    topic = next(
        (
            t
            for t, ids in FEEDS[host].items()
            if not ids or set(ids) & set(raw["categories"])
        ),
        None,
    )
    if not topic:
        raise ValueError("No category match")
    title = clean(raw["title"]["rendered"])
    if (
        topic == C
        and host == "www.newsonair.gov.in"
        and not set(raw["categories"]) & {39, 388}
    ):
        if not re.search(
            r"\b(PM|minister|govt|government|technology|parliament|business|digital|AI|president|council|chief|tax|Lok Sabha|cabinet|finance|Rajya Sabha|tech|ISRO|export|election|defence|ministry|bill|RBI)\b",
            title,
            re.I,
        ):
            raise ValueError("Unrelated national story")
    data = dict(
        title=title,
        body=clean(raw["content"]["rendered"]),
        id=key(raw["link"])[:12],
        topic=topic,
        url=raw["link"],
        published_date=day,
        published_utc=dt.isoformat(),
        modified_utc=stamp(raw["modified_gmt"] + "Z").isoformat(),
        publication_field=f"WP posts/{raw['id']} date_gmt and date={raw['date']}",
        event=key(title)[:12],
    )
    return verify_article(data, day)


def request(client, url, **params):
    for retry in range(3):
        try:
            r = client.get(url, params=params)
            if r.status_code == 429 or r.status_code >= 500:
                r.raise_for_status()
            r.raise_for_status()
            return r
        except httpx.HTTPError as exc:
            if retry == 2 or (
                isinstance(exc, httpx.HTTPStatusError)
                and exc.response.status_code not in (429, 502, 503, 504, 500)
            ):
                raise
            time.sleep(2**retry)


def get_publisher(host, day):
    rs = []
    errors = []
    args = dict(
        after=day + "T00:00:00",
        before=day + "T23:59:59",
        per_page=100,
        _fields="id,title,link,date,date_gmt,modified_gmt,categories,content",
    )
    ids = [str(i) for group in FEEDS[host].values() for i in group]
    if ids:
        args["categories"] = ",".join(ids)
    try:
        with httpx.Client(follow_redirects=True, timeout=32) as c:
            for page in range(1, 4):
                resp = request(
                    c, f"https://{host}/wp-json/wp/v2/posts", **args, page=page
                )
                for raw in resp.json():
                    try:
                        rs.append(from_wp(raw, day, host))
                    except (KeyError, ValueError, TypeError):
                        continue
                if page >= int(resp.headers.get("X-WP-TotalPages", 1)):
                    break
    except Exception as exc:
        errors.append(
            [
                host,
                type(exc).__name__,
                getattr(getattr(exc, "response", None), "status_code", None),
            ]
        )
    return rs, errors


def fallback_links(c, day, topic, feed_urls):
    # Optional feeds and date-constrained search provide links only.
    for url in feed_urls:
        xml = ET.fromstring(request(c, url).content)
        for item in xml.findall(".//item"):
            link = item.findtext("link")
            if link:
                yield link
    if os.getenv("TAVILY_API_KEY"):
        start = date.fromisoformat(day)
        q = {
            S: "Indian sports",
            E: "Indian cinema music",
            C: "Indian politics business technology",
        }[topic]
        r = c.post(
            "https://api.tavily.com/search",
            headers={"Authorization": "Bearer " + os.environ["TAVILY_API_KEY"]},
            json=dict(
                query=q + " news " + day,
                topic="news",
                max_results=10,
                start_date=str(start - timedelta(days=1)),
                end_date=str(start + timedelta(days=1)),
                filter_by_published_date=True,
                include_domains=list(FEEDS),
            ),
        )
        r.raise_for_status()
        for row in r.json()["results"]:
            yield row["url"]


def from_page(c, link, day, topic):
    if urlparse(link).scheme != "https" or urlparse(link).hostname not in {
        a for h in FEEDS for a in [h, h.removeprefix("www.")]
    }:
        raise ValueError("Unapproved feed link")
    soup = BeautifulSoup(request(c, link).text, "html.parser")
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        for v in data if isinstance(data, list) else data.get("@graph", [data]):
            if "Article" not in str(v.get("@type")) or not v.get("articleBody"):
                continue
            section = str(v.get("articleSection", "")).lower()
            if not re.search(
                {
                    S: "sport|cricket|football",
                    E: "entertain|movie|film|bollywood|music",
                    C: "politics|business|technology",
                }[topic],
                section,
            ):
                continue
            pub = stamp(v["datePublished"])
            ed = stamp(v.get("dateModified", v["datePublished"]))
            return verify_article(
                dict(
                    id=key(link)[:12],
                    event=key(v["headline"])[:12],
                    title=clean(v["headline"]),
                    topic=topic,
                    body=clean(v["articleBody"]),
                    url=link,
                    published_date=day,
                    published_utc=pub.isoformat(),
                    modified_utc=ed.isoformat(),
                    publication_field="JSON-LD datePublished",
                ),
                day,
            )
    raise ValueError("No full publisher article")


def choose_pack(chosen, topic, pool, limit):
    for a in sorted(
        pool, key=lambda r: (len(r["body"]) > 2400, abs(len(r["body"]) - 820), r["id"])
    ):
        if a["topic"] != topic or sum(x["topic"] == topic for x in chosen) >= limit:
            continue
        title = a["title"]
        if not (
            180 <= len(a["body"]) <= 5200
            and 20 < len(title) <= 160
            and sum(c.isascii() for c in title) > 0.88 * len(title)
        ):
            continue
        if (
            sum(len(x["body"]) for x in chosen if x["topic"] == topic) + len(a["body"])
            > 11600
        ):
            continue
        if sum(c.isascii() for c in a["body"]) < 0.88 * len(a["body"]):
            continue
        if re.search(
            r"\b(killed|killing|died|dead|death|murder|rape|suicide|assault|tragedy|photos|victims|obituary|hospitalised)\b",
            title,
            re.I,
        ):
            continue
        t = tokens(title)
        if not t or any(
            a["url"] == b["url"]
            or len(t & tokens(b["title"]))
            / max(1, min(len(t), len(tokens(b["title"]))))
            >= 0.52
            for b in chosen
        ):
            continue
        chosen.append(a)


def snapshot(day, limit=7, feeds=None, directory=PRIVATE / "news"):
    if date.fromisoformat(day) >= datetime.now(IST).date():
        raise ValueError("Use a completed IST day")
    path = directory / (day + ".json")
    if not path.exists():
        items = []
        errors = []
        with ThreadPoolExecutor(max_workers=3) as pool:
            for rows, err in pool.map(lambda h: get_publisher(h, day), FEEDS):
                items.extend(rows)
                errors.extend(err)
        chosen = []
        for topic in GROUPS:
            choose_pack(chosen, topic, items, limit)
            if sum(a["topic"] == topic for a in chosen) < limit and (
                feeds or os.getenv("TAVILY_API_KEY")
            ):
                with httpx.Client(timeout=20, follow_redirects=True) as c:
                    for link in fallback_links(
                        c, day, topic, (feeds or {}).get(topic, [])
                    ):
                        try:
                            choose_pack(
                                chosen, topic, [from_page(c, link, day, topic)], limit
                            )
                        except (KeyError, ValueError, httpx.HTTPError):
                            continue
                        if sum(a["topic"] == topic for a in chosen) >= limit:
                            break
        counts = {t: sum(x["topic"] == t for x in chosen) for t in GROUPS}
        if min(counts.values()) < 3 or len(chosen) < 14:
            save(
                directory / (day + "-incomplete.json"),
                dict(errors=errors, counts=counts),
            )
            raise ValueError(
                f"Insufficient verified stories on {day}: {counts} {errors}"
            )
        ordered = sorted(chosen, key=lambda a: a["id"])
        frozen(
            path,
            dict(
                day=day,
                retrieved=now(),
                articles=ordered,
                counts=counts,
                errors=errors,
                digest=key(ordered),
            ),
        )
    data = read(path)
    if key(data["articles"]) != data["digest"] or data["day"] != day:
        raise ValueError("Snapshot mismatch")
    for a in data["articles"]:
        verify_article(a, day)
    return data
