#!/usr/bin/env python3
"""Raw SOAP cast test against the MiAir renderer (no UPnPCast involved).

By default picks the first full-length audio/mpeg URL from data/kugou_batch_results.json,
or pass URL and title as arguments: python soap_cast_test.py "<url>" "<title>"
"""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from renderer_probe import soap  # noqa: E402


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def didl(title, url, mime="audio/mpeg"):
    return (
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        f'<item id="1" parentID="0" restricted="1"><dc:title>{esc(title)}</dc:title>'
        "<upnp:class>object.item.audioItem.musicTrack</upnp:class>"
        f'<res protocolInfo="http-get:*:{mime}:*">{esc(url)}</res></item></DIDL-Lite>'
    )


def state():
    _, out = soap("AVTransport", "GetTransportInfo")
    return re.findall(r"<CurrentTransportState>(.*?)</CurrentTransportState>", out)


def pos():
    _, out = soap("AVTransport", "GetPositionInfo")
    return dict(re.findall(r"<(Track|RelTime|TrackDuration|AbsTime)>(.*?)</\1>", out))


def media():
    _, out = soap("AVTransport", "GetMediaInfo")
    return dict(re.findall(r"<(CurrentURI|MediaDuration|NrTracks)>(.*?)</\1>", out))


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        title, url = sys.argv[2], sys.argv[1]
    else:
        rec = json.loads((HERE.parent / "data" / "kugou_batch_results.json").read_text(encoding="utf-8"))
        title = url = None
        for s in rec:
            r = s["qualities"].get("128")
            if not r or not r.get("ok"):
                continue
            total = int(r["http"].get("contentRange", "/0").split("/")[-1])
            if total > 1_500_000 and r["http"].get("contentType") == "audio/mpeg":
                url = r["url"]
                title = f"{s['singer']} - {s['song']}"
                break
        if not url:
            sys.exit("no suitable full-length URL found; pass URL and title explicitly")
    print("Casting:", title, url[:120])
    print("before:", state(), media())
    code, _ = soap(
        "AVTransport",
        "SetAVTransportURI",
        f"<CurrentURI>{esc(url)}</CurrentURI><CurrentURIMetaData>{esc(didl(title, url))}</CurrentURIMetaData>",
    )
    print("SetAVTransportURI ->", code)
    code, _ = soap("AVTransport", "Play", "<Speed>1</Speed>")
    print("Play ->", code)
    for i in range(4):
        time.sleep(2)
        print(f"t+{(i + 1) * 2}s state={state()} pos={pos()}")
    code, _ = soap("AVTransport", "Pause")
    time.sleep(1)
    print("Pause ->", code, state(), pos())
    time.sleep(1)
    print("after pause 1s state=", state(), pos())
    code, _ = soap("AVTransport", "Play", "<Speed>1</Speed>")
    time.sleep(1)
    print("Resume ->", code, state(), pos())
    code, _ = soap("AVTransport", "Seek", "<Unit>REL_TIME</Unit><Target>00:01:00</Target>")
    time.sleep(1.5)
    print("Seek 60s ->", code, state(), pos())
    code, out = soap("RenderingControl", "GetVolume", "<Channel>Master</Channel>")
    print("GetVolume ->", code, re.findall(r"<CurrentVolume>(.*?)</CurrentVolume>", out))
    code, _ = soap(
        "RenderingControl",
        "SetVolume",
        "<Channel>Master</Channel><DesiredVolume>20</DesiredVolume>",
    )
    print("SetVolume 20 ->", code)
    code, out = soap("RenderingControl", "GetVolume", "<Channel>Master</Channel>")
    print("GetVolume ->", code, re.findall(r"<CurrentVolume>(.*?)</CurrentVolume>", out))
    code, _ = soap("AVTransport", "Stop")
    time.sleep(1)
    print("Stop ->", code, state())
