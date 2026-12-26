"""RustDesk OnlineRequest for the configured hbbs. No credentials sent."""
import socket
import time

def varint(n):
    return bytes([n]) if n < 128 else bytes([128 | (n & 127)]) + varint(n >> 7)

def field(tag, value):
    return varint(tag * 8 + 2) + varint(len(value)) + value

def read_exact(sock, size, deadline):
    data = bytearray()
    while len(data) < size:
        sock.settimeout(max(.001, deadline - time.monotonic()))
        part = sock.recv(size - len(data))
        if not part or time.monotonic() > deadline:
            raise OSError("Incomplete online response")
        data.extend(part)
    return bytes(data)

def query(host, port, own_id, peers, timeout=.85):
    ids = list(dict.fromkeys(peers))
    if not ids:
        return {}
    if len(ids) > 256 or any(not v.isascii() or not v.isdigit() or len(v)>16 for v in ([own_id] if own_id else []) + ids):
        raise ValueError("Expected up to 256 numeric IDs")
    data = field(23, (field(1,own_id.encode()) if own_id else b"") + b''.join(field(2,v.encode()) for v in ids))
    width = 1 if len(data)<64 else 2
    frame = ((len(data)<<2) | (width-1)).to_bytes(width,'little') + data
    deadline = time.monotonic()+timeout
    with socket.create_connection((host,port),timeout) as sock:
        sock.sendall(frame)
        first = read_exact(sock,1,deadline)
        length = int.from_bytes(first+read_exact(sock,first[0]&3,deadline),'little')>>2
        count = (len(ids)+7)//8
        prefix = field(24,field(1,bytes(count)))[:-count]
        if length != len(prefix)+count:
            raise ValueError("Invalid online frame size")
        result = read_exact(sock,length,deadline)
        if not result.startswith(prefix):
            raise ValueError("Invalid online response")
        bits = result[-count:]
        return {v:bool(bits[i//8] & (128>>(i%8))) for i,v in enumerate(ids)}
