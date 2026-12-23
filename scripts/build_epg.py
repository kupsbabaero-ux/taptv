import gzip
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

PAGE_URL = os.environ.get("TAP_SOURCE_URL", "https://tapdmv.com/")
EPG_XML_PATH = os.environ.get("EPG_XML_PATH", "epg.xml")
EPG_GZ_PATH = os.environ.get("EPG_GZ_PATH", "epg.xml.gz")
TZ_OFFSET_HOURS = int(os.environ.get("TZ_OFFSET_HOURS", "8"))


def fetch_raw_page(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.text


def parse_time_to_utc(clock_text: str, base_date: datetime, tz_offset_hours: int) -> datetime:
    cleaned = clock_text.strip().upper().replace(".", "")
    local_tz = timezone(timedelta(hours=tz_offset_hours))

    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            local_dt = datetime(
                year=base_date.year,
                month=base_date.month,
                day=base_date.day,
                hour=parsed.hour,
                minute=parsed.minute,
                tzinfo=local_tz,
            )
            return local_dt.astimezone(timezone.utc)
        except ValueError:
            continue

    raise ValueError(f"Unrecognized time format: {clock_text!r}")


def parse_epg_entries(html: str) -> list[dict[str, Any]]:
    """
    Generic parser para sa #epg section.
    I-adjust ang CSS selectors kapag nakuha mo na ang actual HTML/JSON ng tapdmv.com/#epg.
    """
    soup = BeautifulSoup(html, "html.parser")
    epg_root = soup.select_one("#epg") or soup
    entries: list[dict[str, Any]] = []

    now_local = datetime.now(timezone(timedelta(hours=TZ_OFFSET_HOURS)))
    base_date = datetime(now_local.year, now_local.month, now_local.day)

    # Karaniwang fallback kung naka-render bilang blocks/cards o table rows
    rows = epg_root.select("[data-channel], .epg-row, .schedule-item, tr")
    for idx, row in enumerate(rows):
        text = " ".join(row.get_text(" ", strip=True).split())
        if not text:
            continue

        time_matches = re.findall(r"\b\d{1,2}:\d{2}(?:\s*[APap][Mm])?\b", text)
        if len(time_matches) < 2:
            continue

        start_utc = parse_time_to_utc(time_matches[0], base_date, TZ_OFFSET_HOURS)
        stop_utc = parse_time_to_utc(time_matches[1], base_date, TZ_OFFSET_HOURS)
        if stop_utc <= start_utc:
            stop_utc += timedelta(days=1)

        channel_name = (
            row.get("data-channel")
            or row.get("data-channel-name")
            or "TAP TV"
        )
        channel_id = re.sub(r"[^a-z0-9]+", ".", str(channel_name).lower()).strip(".") or "taptv.ph"

        title = re.sub(r"\b\d{1,2}:\d{2}(?:\s*[APap][Mm])?\b", "", text).strip(" -|:\t")
        if not title:
            title = f"Program {idx + 1}"

        entries.append(
            {
                "channel_id": channel_id,
                "channel_name": str(channel_name),
                "title": title,
                "start": start_utc,
                "stop": stop_utc,
            }
        )

    return entries


def format_xmltv_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S +0000")


def build_xmltv(entries: list[dict[str, Any]]) -> bytes:
    tv = ET.Element(
        "tv",
        attrib={
            "generator-info-name": "tapdmv-epg-actions",
            "generator-info-url": PAGE_URL,
        },
    )

    channels_added: set[str] = set()
    for item in entries:
        cid = item["channel_id"]
        if cid not in channels_added:
            ch_el = ET.SubElement(tv, "channel", attrib={"id": cid})
            name_el = ET.SubElement(ch_el, "display-name")
            name_el.text = item["channel_name"]
            channels_added.add(cid)

        prog_el = ET.SubElement(
            tv,
            "programme",
            attrib={
                "start": format_xmltv_time(item["start"]),
                "stop": format_xmltv_time(item["stop"]),
                "channel": cid,
            },
        )
        title_el = ET.SubElement(prog_el, "title", attrib={"lang": "en"})
        title_el.text = item["title"]

    tree = ET.ElementTree(tv)
    ET.indent(tree, space="  ")

    from io import BytesIO

    buf = BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def main() -> None:
    html = fetch_raw_page(PAGE_URL)
    entries = parse_epg_entries(html)

    if not entries:
        raise RuntimeError(
            "Walang na-parse na EPG entries mula sa page. "
            "Posibleng client-side JS/API ang nagla-load ng #epg o naka-block ang runner."
        )

    xml_bytes = build_xmltv(entries)

    with open(EPG_XML_PATH, "wb") as f:
        f.write(xml_bytes)

    with gzip.open(EPG_GZ_PATH, "wb") as f:
        f.write(xml_bytes)

    print(f"Saved {len(entries)} programmes to {EPG_XML_PATH} and {EPG_GZ_PATH}")


if __name__ == "__main__":
    main()
