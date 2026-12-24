#!/usr/bin/env python3
"""Query a DLNA MediaRenderer (MiAir) over raw SOAP: protocol info, transport, position, volume.

Usage:
  RENDERER_BASE=http://192.168.23.5:8200/device/<udn> python renderer_probe.py [proto]
"""
import os
import re
import sys
import urllib.error
import urllib.request

BASE = os.environ.get(
    "RENDERER_BASE",
    "http://192.168.23.5:8200/device/28155b49-1f1d-573d-a905-fb457eb887e5",
)


def soap(service, action, body=""):
    svc = "urn:schemas-upnp-org:service:%s:1" % service
    env = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">\n'
        f'<s:Body><u:{action} xmlns:u="{svc}"><InstanceID>0</InstanceID>{body}'
        f'</u:{action}></s:Body></s:Envelope>'
    )
    req = urllib.request.Request(
        f"{BASE}/{service}/control",
        data=env.encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{svc}#{action}"',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def find(pattern, text):
    return re.findall(pattern, text)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "proto":
        print(soap("ConnectionManager", "GetProtocolInfo"))
        sys.exit(0)
    code, out = soap("AVTransport", "GetTransportInfo")
    print("transport", code, find(r"<CurrentTransportState>(.*?)</CurrentTransportState>", out))
    code, out = soap("AVTransport", "GetPositionInfo")
    print("position", code, find(r"<(Track|RelTime|TrackDuration|AbsTime)>(.*?)</\1>", out))
    code, out = soap("RenderingControl", "GetVolume", "<Channel>Master</Channel>")
    print("volume", code, find(r"<(CurrentVolume|Mute)>(.*?)</\1>", out))
    code, out = soap("AVTransport", "GetDeviceCapabilities")
    print("caps", code, find(r"<(PlayMedia|RecMedia|RecQualityModes)>(.*?)</\1>", out))
    code, out = soap("AVTransport", "GetMediaInfo")
    print("media", code, find(r"<(CurrentURI|CurrentURIMetaData|MediaDuration|NrTracks)>(.*?)</\1>", out))
