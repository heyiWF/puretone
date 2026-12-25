#!/usr/bin/env python3
"""Exercise a test renderer using an explicitly supplied test URL and title."""
import argparse
import re
import time
from xml.sax.saxutils import escape as esc

from renderer_probe import soap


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


def command(action, body="", service="AVTransport"):
    code, out = soap(service, action, body)
    if code != 200 or re.search(r"<(?:[\w.-]+:)?Fault[\s/>]", out):
        raise RuntimeError(f"{action} failed (HTTP {code})")
    print(action, code)


def set_volume(level):
    command("SetVolume", f"<Channel>Master</Channel><DesiredVolume>{level}</DesiredVolume>", "RenderingControl")


def run(url, title):
    command(
        "SetAVTransportURI",
        f"<CurrentURI>{esc(url)}</CurrentURI><CurrentURIMetaData>{esc(didl(title, url))}</CurrentURIMetaData>",
    )
    original = None
    try:
        command("Play", "<Speed>1</Speed>")
        for i in range(4):
            time.sleep(2)
            print(f"t+{(i + 1) * 2}s state={state()} pos={pos()}")
        for action, body in [
            ("Pause", ""),
            ("Play", "<Speed>1</Speed>"),
            ("Seek", "<Unit>REL_TIME</Unit><Target>00:01:00</Target>"),
        ]:
            command(action, body)
            time.sleep(1.5)
            print(state(), pos())
        code, out = soap("RenderingControl", "GetVolume", "<Channel>Master</Channel>")
        match = re.search(r"<CurrentVolume>\s*(\d{1,3})\s*</CurrentVolume>", out)
        if code == 200 and match and 0 < int(match[1]) <= 100:
            original = int(match[1])
            set_volume(min(20, original - 1))
            _, out = soap("RenderingControl", "GetVolume", "<Channel>Master</Channel>")
            print("volume", re.findall(r"<CurrentVolume>(\d+)</CurrentVolume>", out))
    finally:
        try:
            command("Stop")
        finally:
            if original is not None:
                set_volume(original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("title")
    args = parser.parse_args()
    run(args.url, args.title)
