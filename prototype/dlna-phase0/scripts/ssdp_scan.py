import socket, struct, sys, time, select
MCAST = '239.255.255.250'
PORT = 1900
def scan(iface_ip, timeout=4.0, targets=('urn:schemas-upnp-org:device:MediaRenderer:1',)):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', 0))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    if iface_ip:
        try:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface_ip))
        except OSError as e:
            print('IP_MULTICAST_IF failed', iface_ip, e)
    for t in targets:
        msg = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: %s\r\nUSER-AGENT: phase0-scan/1.0\r\n\r\n' % t).encode()
        s.sendto(msg, (MCAST, PORT))
        try:
            s.sendto(msg, ('239.255.255.250', PORT))
        except OSError:
            pass
    end = time.time() + timeout
    seen = {}
    while time.time() < end:
        r, _, _ = select.select([s], [], [], max(0, end - time.time()))
        if not r: break
        data, addr = s.recvfrom(8192)
        txt = data.decode('utf-8', 'replace')
        if addr[0] not in seen:
            seen[addr[0]] = txt
            print('=== response from', addr[0], '===')
            print(txt[:600])
    s.close()
    if not seen:
        print('no SSDP responses via', iface_ip or 'default')
if __name__ == '__main__':
    ips = sys.argv[1:] or [None]
    for ip in ips:
        print('--- scanning via', ip or 'default')
        scan(None if ip == 'default' else ip)
