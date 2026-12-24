import socket, threading, sys, time
LISTEN=('0.0.0.0', 8201); TARGET=('192.168.23.5', 8200)
def pipe(src, dst, tag):
    try:
        while True:
            data=src.recv(65536)
            if not data: break
            if tag=='C->S':
                print('=== REQUEST', len(data), '===', flush=True)
                print(data.decode('utf-8','replace')[:1800], flush=True)
            else:
                head=data[:160].decode('utf-8','replace').splitlines()[:1]
                print('=== RESPONSE', len(data), head, '===', flush=True)
            dst.sendall(data)
    except Exception as e:
        pass
    finally:
        try: dst.shutdown(socket.SHUT_WR)
        except Exception: pass
def handle(c):
    s=socket.socket(); s.connect(TARGET)
    t1=threading.Thread(target=pipe,args=(c,s,'C->S')); t2=threading.Thread(target=pipe,args=(s,c,'S->C'))
    t1.start(); t2.start(); t1.join(); t2.join(); c.close(); s.close()
srv=socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1); srv.bind(LISTEN); srv.listen(16)
print('proxy listening', LISTEN, '->', TARGET, flush=True)
while True:
    c,a=srv.accept(); print('conn from', a, flush=True); threading.Thread(target=handle,args=(c,),daemon=True).start()
