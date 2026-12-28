"""Run python3 net/live.py [--asan]. Build a disposable Blood fixture for both backends."""
import email.utils
import os
import pathlib
import resource
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

FIXTURE = r'''
namespace fixture
layer App: moskito.net.Handler {
    fn handle(_method: [u8], target: [u8], _head: [u8], body: [u8]) -> moskito.net.Response {
        if std.bytes.eq(target, "/large") {
            return moskito.net.Response { body: .Bytes(Vec.zeroed_u8(8388608)) }
        }
        if std.bytes.eq(target, "/inject") { return moskito.net.Response { content_type: "a\r\nX: bad" } }
        let out = std.bytes.Bytes.new()
        out.push_bytes(target)
        out.push_bytes(body)
        moskito.net.Response { body: .Bytes(out.into_vec()) }
    }
}
pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host, std.tasks.PoolTasks, App } {
        moskito.net.serve(std.sys.SocketAddr.localhost(PORT), moskito.net.Options {
            idle_ms: 350, read_ms: 450, write_ms: 900, drain_ms: 1000,
            poll_only: POLL, threads: THREADS, connections: 64,
        })?
    }
}
'''

GET = b"GET / HTTP/1.1\r\nHost: h\r\n\r\n"
LARGE = GET.replace(b"/", b"/large", 1)
POST = b"POST / HTTP/1.1\r\nHost: h\r\nExpect: 100-continue\r\nContent-Length: 3\r\n\r\n"
CHUNKED = GET[:-2] + b"Transfer-Encoding: chunked\r\n\r\n"
REFUSED = [(b"GET / HTTP/1.1\nHost: h\n\n", 400), (b"GET / HTTP/1.1\r\n\r\n", 400), (b"GET / HTTP/2.0\r\nHost: h\r\n\r\n", 400),
           (GET[:-2] + b"X: a\0b\r\n\r\n", 400), (GET[:-2] + b"Content-Length: 0x1\r\n\r\n", 400),
           (GET[:-2] + b"Transfer-Encoding: \x0bchunked\r\n\r\n", 400), (GET[:-2] + b"Transfer-Encoding: identity\r\n\r\n", 400),
           (CHUNKED + b"3 \r\nabc\r\n0\r\n\r\n", 400), (CHUNKED + b"0x3\r\nabc\r\n0\r\n\r\n", 400), (CHUNKED + b"3\nabc\n0\n\n", 400),
           (CHUNKED + b"3;a\nb\r\nabc\r\n0\r\n\r\n", 400), (CHUNKED + b"f" * 17 + b"\r\n", 413),
           (b"GET /" + b"a" * 9000 + b" HTTP/1.1\r\nHost: h\r\n\r\n", 414), (GET[:-2] + b"X: " + b"a" * 20000, 431)]


def cpu(pid):
    with open(f"/proc/{pid}/stat") as f:
        return sum(map(int, f.read().split()[13:15])) / os.sysconf("SC_CLK_TCK")


def reply(stream, head=False, code=200):
    line = stream.readline()
    assert line.startswith((b"HTTP/1.1 ", b"HTTP/1.0 ")), line
    assert line.split()[1] == str(code).encode(), line
    fields = {}
    while (line := stream.readline()) != b"\r\n":
        name, value = line.split(b":", 1)
        assert name not in fields
        fields[name] = value.strip()
    date = email.utils.parsedate_to_datetime(fields[b"Date"].decode())
    assert abs(date.timestamp() - time.time()) < 5
    size = int(fields[b"Content-Length"])
    if head:
        assert size == 1
        return
    body = stream.read(size)
    assert len(body) == size
    return body


def suite(exe, port, signum):
    def connect():
        return socket.create_connection(("127.0.0.1", port), timeout=4)

    proc = subprocess.Popen([exe])
    try:
        for _ in range(200):
            try:
                connect().close()
                break
            except ConnectionRefusedError:
                assert proc.poll() is None
                time.sleep(.01)
        with connect() as s, s.makefile("rb") as f:
            s.sendall(GET + GET.replace(b"GET", b"HEAD") +
                      b"POST /2 HTTP/1.1\r\nHost: h\r\nTransfer-Encoding: chunked\r\n\r\n"
                      b"3\r\nabc\r\n0\r\n\r\nGET /3 HTTP/1.0\r\n\r\n" + GET)
            assert reply(f) == b"/"
            reply(f, head=True)
            assert reply(f) == b"/2abc"
            assert reply(f) == b"/3" and f.read() == b""
        with connect() as s, s.makefile("rb") as f:
            s.sendall(b"GET /old HTTP/1.0\r\nConnection: keep-alive\r\n\r\n"
                      b"GET /new HTTP/1.1\r\nHost: h\r\nConnection: keep-alive, Close\r\n\r\n" + GET)
            assert reply(f) == b"/old" and reply(f) == b"/new" and not f.read()
        with connect() as s, s.makefile("rb") as f:
            s.sendall(GET * 3 + GET[:-2] + b"Content-Length: 0\r\nContent-Length: 0\r\n\r\n" + GET)
            for _ in range(3):
                assert reply(f) == b"/"
            assert reply(f, code=400) == b"" and not f.read()
        with connect() as s, s.makefile("rb") as f:
            s.sendall(GET.replace(b"/", b"/inject", 1))
            assert reply(f, code=500) == b"" and not f.read()
        with connect() as s, s.makefile("rb") as f:
            data = b"x" * 131072
            s.sendall(LARGE + b"POST / HTTP/1.1\r\nHost: h\r\nContent-Length: 131072\r\n\r\n" + data + GET)
            time.sleep(.05)
            assert reply(f) == bytes(8388608)
            assert reply(f) == b"/" + data and reply(f) == b"/"
        for msg in (b"", b"GET /", LARGE):
            with connect() as s:
                s.sendall(msg)
                if msg == LARGE:
                    time.sleep(1.2)
                total = 0
                try:
                    while data := s.recv(65536):
                        total += len(data)
                except ConnectionResetError:
                    pass
                assert 0 < total < 8388608 if msg == LARGE else total == 0
        for msg, code in REFUSED:
            with connect() as s, s.makefile("rb") as f:
                s.sendall(msg)
                assert reply(f, code=code) == b"" and not f.read(), msg
        # Slow but steady transfers outlast every deadline above. A trickled head does not.
        with connect() as s:
            s.sendall(LARGE[:-2] + b"Connection: close\r\n\r\n")
            total = 0
            while data := s.recv(32768):
                total += len(data)
                time.sleep(.006)
            assert total > 8388608
        with connect() as s, s.makefile("rb") as f:
            s.sendall(GET.replace(b"GET", b"POST")[:-2] + b"Content-Length: 8\r\n\r\n")
            for _ in range(8):
                s.sendall(b"x")
                time.sleep(.1)
            assert reply(f) == b"/xxxxxxxx"
        with connect() as s:
            start = time.time()
            try:
                while time.time() - start < 2:
                    s.sendall(b"G")
                    time.sleep(.03)
            except OSError:
                pass
            assert time.time() - start < 1.5
        # Out of descriptors: wait instead of spinning, then recover.
        limit = resource.prlimit(proc.pid, resource.RLIMIT_NOFILE)
        resource.prlimit(proc.pid, resource.RLIMIT_NOFILE, (len(os.listdir(f"/proc/{proc.pid}/fd")) + 5, limit[1]))
        held = [connect() for _ in range(30)]
        time.sleep(.1)
        before = cpu(proc.pid)
        time.sleep(.25)
        assert cpu(proc.pid) - before < .12
        for s in held:
            s.close()
        resource.prlimit(proc.pid, resource.RLIMIT_NOFILE, limit)
        time.sleep(.2)
        for i in range(300):
            with connect() as s:
                s.sendall(LARGE if i % 30 == 0 else GET)
                if i % 7 == 1 and i % 30:
                    with s.makefile("rb") as f:
                        assert reply(f) == b"/"
        with connect() as s, s.makefile("rb") as f:
            s.sendall(POST)
            assert f.readline() == b"HTTP/1.1 100 Continue\r\n" and f.readline() == b"\r\n"
            proc.send_signal(signum)
            time.sleep(.12)
            s.sendall(b"abc")
            assert reply(f) == b"/abc" and not f.read()
        assert proc.wait(4) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        shutil.copytree(pathlib.Path(__file__).resolve().parent, root / "net")
        (root / "workspace.blood").write_text('Workspace { members: ["net","fixture"] }')
        app = root / "fixture"
        app.mkdir()
        (app / "package.blood").write_text('Package { name: "fixture", entry: "fixture.main", '
            'deps: [Dep { name: "moskito.net", caps: [.Clock,.Net,.Process,.Scheduler] }] }')
        for poll, threads, port, sig in [("false", "2", 9221, signal.SIGTERM), ("true", "1", 9222, signal.SIGINT)]:
            (app / "main.blood").write_text(FIXTURE.replace("POLL", poll).replace("THREADS", threads)
                                            .replace("PORT", str(port)))
            exe = root / "live"
            subprocess.run(["blood", "build", "fixture.main", "-o", exe, *sys.argv[1:]], cwd=root, check=True)
            suite(exe, port, sig)
            print("passed", port)


if __name__ == "__main__":
    main()
