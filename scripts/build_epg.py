import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

URL = os.environ.get("TAP_URL", "https://tapdmv.com/taptv/")

def fetch_schedule():
    # TODO: I-replace ito ng actual request/parser mula sa nakita mo sa browser DevTools
    # Halimbawa ng return format:
    # [
    #   {
    #     "channel_id": "taptv.ph",
    #     "channel_name": "TAP TV",
    #     "title": "Show Title",
    #     "start": datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc),
    #     "stop": datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc),
    #   }
    # ]
    return []

def to_xmltv_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S +0000")

def main():
    items = fetch_schedule()
    tv = ET.Element("tv", attrib={"generator-info-name": "tap-epg-bot"})

    seen_channels = set()
    for item in items:
        cid = item["channel_id"]
        if cid not in seen_channels:
            ch = ET.SubElement(tv, "channel", attrib={"id": cid})
            dn = ET.SubElement(ch, "display-name")
            dn.text = item["channel_name"]
            seen_channels.add(cid)

        prog = ET.SubElement(
            tv,
            "programme",
            attrib={
                "start": to_xmltv_time(item["start"]),
                "stop": to_xmltv_time(item["stop"]),
                "channel": cid,
            },
        )
        title = ET.SubElement(prog, "title", attrib={"lang": "en"})
        title.text = item["title"]

    tree = ET.ElementTree(tv)
    ET.indent(tree, space="  ")
    tree.write("epg.xml", encoding="utf-8", xml_declaration=True)

if __name__ == "__main__":
    main()
