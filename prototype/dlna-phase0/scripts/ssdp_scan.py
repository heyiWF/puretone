"""Count unique renderer responses without printing interface or device identifiers."""
import socket
import sys
import time

GROUP = ("239.255.255.250", 1900)
SEARCH = (
    "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
    'MAN: "ssdp:discover"\r\nMX: 2\r\n'
    "ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n"
).encode("ascii")


def scan(interface=None, timeout=4):
    seen = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        if interface and interface != "default":
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface))
        sock.sendto(SEARCH, GROUP)
        deadline = time.monotonic() + timeout
        while (remaining := deadline - time.monotonic()) > 0:
            sock.settimeout(remaining)
            try:
                packet, sender = sock.recvfrom(8192)
            except socket.timeout:
                break
            if packet.startswith(b"HTTP/1.1 200"):
                seen.add(sender[0])
    return len(seen)


if __name__ == "__main__":
    for iface in sys.argv[1:] or [None]:
        print("responding hosts", scan(iface))
