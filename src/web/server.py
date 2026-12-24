"""The HTTP side of the web page, on the standard library's server so that there is nothing extra to install.

Every request is checked in the same order: the Host header (against DNS rebinding), the Origin and a custom
header on anything that changes something (against other web pages talking to the machine), then the login if
a password is set. See docs/software/web-ui.md."""
import http.server
import ipaddress
import json
import socket
import threading
import traceback
from pathlib import Path
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, unquote, urlparse

from config import Config
from version import __version__
from . import auth, logbus
from .controller import Controller, WebError
from .maintenance import Maintenance
from .page import PAGE
from .setup import Setup
from .sounds import Sounds

DEFAULT_PORT = 8080
MAX_JSON = 2 * 1024 * 1024
COOKIE = "goblin_session"
CUSTOM_HEADER = "X-Goblin"


class WebSettings:
    def __init__(self, config=None):
        config = config or Config()
        self.enabled = config.get("web.enabled", True)
        self.auth = str(config.get("web.auth", "none")).strip().lower()
        self.bind = str(config.get("web.bind", "0.0.0.0"))
        self.port = config.get("web.port", DEFAULT_PORT)
        self.password_hash = config.get("web.password_hash", "")
        self.hosts = [str(h).lower() for h in (config.get("web.hosts", []) or [])]


def local_addresses():
    """The addresses this machine answers on, for the log and the page."""
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("192.0.2.1", 9))      # no packet is sent; this asks which address would be used
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted(a for a in found if not a.startswith("127."))


def host_allowed(header, settings):
    """A request for the machine by IP address, localhost, name.local, its own name or a name in web.hosts."""
    if not header:
        return False
    host = header.strip().lower()
    if host.startswith("["):
        host = host[1:].split("]")[0]
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return host == "localhost" or host.endswith(".local") or host == socket.gethostname().lower() \
        or host in settings.hosts


class WebServer:
    def __init__(self, settings, controller, bus):
        self.settings = settings
        self.controller = controller
        self.bus = bus
        self.sounds = Sounds(controller)
        self.setup = Setup(controller)
        self.maintenance = Maintenance(controller, settings)
        self.sessions = auth.Sessions()
        self.throttle = auth.Throttle()
        self.stopping = threading.Event()
        handler = type("Handler", (_Handler,), {"app": self})
        self.httpd = http.server.ThreadingHTTPServer((settings.bind, int(settings.port)), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="web")
        self._undo_log = None
        self.addresses = []
        # looking up the machine's own name can stall when there is no network, so it is done off to the side
        threading.Thread(target=lambda: setattr(self, "addresses", local_addresses()), daemon=True).start()

    def start(self):
        self._thread.start()

    def stop(self):
        self.stopping.set()
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._undo_log:
            self._undo_log()


class _Handler(http.server.BaseHTTPRequestHandler):
    app = None
    server_version = "GoblinSpeaks"
    protocol_version = "HTTP/1.1"
    timeout = 60            # a client that stops talking mid-request is let go (the log stream sends keep-alives)

    def log_message(self, format, *args):       # the machine's log shows actions, not every poll
        pass

    # -- plumbing --------------------------------------------------------------------------------------
    @property
    def who(self):
        return self.client_address[0]

    def _send(self, status, body, content_type="application/json", headers=()):
        if not isinstance(body, bytes):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if status >= 400:
            self.close_connection = True            # a body that was not read must not be taken for the next request
            self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data, headers=()):
        self._send(status, json.dumps(data), headers=headers)

    def _length(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise WebError("Bad Content-Length.")
        if length < 0:
            raise WebError("Bad Content-Length.")
        return length

    def _read_json(self):
        length = self._length()
        if length > MAX_JSON:
            raise WebError("That request is too large.", 413)
        raw = self.rfile.read(length) if length else b""
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise WebError("The request was not valid JSON.")
        if not isinstance(data, dict):
            raise WebError("The request must be a JSON object.")
        return data

    def _read_raw(self, limit):
        length = self._length()
        if length > limit:
            raise WebError("That file is too large.", 413)
        return self.rfile.read(length)

    def _token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie[COOKIE].value if COOKIE in cookie else None

    @property
    def _password_mode(self):
        return self.app.settings.auth == "password"

    def _logged_in(self):
        return not self._password_mode or self.app.sessions.valid(self._token())

    def _safe(self):
        """The Host check, and for changes the Origin and custom header checks. Returns an error message or None."""
        if not host_allowed(self.headers.get("Host"), self.app.settings):
            return "This address is not one this machine answers to. Use its IP address or name.local, " \
                   "or add the name to web.hosts."
        if self.command not in ("GET", "HEAD"):
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc.lower() != (self.headers.get("Host") or "").lower():
                return "The request came from another web page."
            if self.headers.get(CUSTOM_HEADER) != "1":
                return "The request did not come from this page."
        return None

    def _note(self, text):
        print(f"[web] {self.who}: {text}")

    # -- dispatch --------------------------------------------------------------------------------------
    def do_GET(self):
        self._handle()

    do_POST = do_PUT = do_GET

    def _handle(self):
        try:
            problem = self._safe()
            if problem:
                return self._json(403, {"error": problem})
            url = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if self.command == "GET" and url.path in ("/", "/index.html"):
                return self._send(200, PAGE, "text/html; charset=utf-8")
            if not url.path.startswith("/api/"):
                return self._json(404, {"error": "Not found."})
            route = url.path[len("/api/"):]
            if route == "session":
                return self._json(200, self._session_info())
            if route == "login":
                return self._login()
            if route == "logout":
                self.app.sessions.end(self._token())
                return self._json(200, {"ok": True}, headers=[("Set-Cookie", f"{COOKIE}=; Max-Age=0; Path=/")])
            if not self._logged_in():
                return self._json(401, {"error": "Log in first."})
            self._route(route, query)
        except WebError as error:
            self._json(error.status, {**error.extra, "error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            traceback.print_exc()
            self._json(500, {"error": f"{type(error).__name__}: {error}"})

    def _session_info(self):
        app = self.app
        if self._password_mode and not self._logged_in():       # nothing about the machine before the login
            return {"version": __version__, "auth": app.settings.auth, "logged_in": False, "banner": None}
        return {"version": __version__, "host": socket.gethostname(), "addresses": app.addresses,
                "port": app.port, "auth": app.settings.auth, "logged_in": self._logged_in(),
                "banner": None if self._password_mode else
                "Anyone on this network can open this page. It can change the config, restore backups and "
                "update the machine. To require a password: goblin-speaks web-password, then set web.auth: password."}

    def _login(self):
        app = self.app
        if not self._password_mode:
            return self._json(200, {"ok": True})
        wait = app.throttle.wait_time(self.who)
        if wait:
            return self._json(429, {"error": f"Too many wrong passwords. Wait {wait} seconds."})
        data = self._read_json()
        if auth.check_password(str(data.get("password", "")), app.settings.password_hash):
            app.throttle.succeeded(self.who)
            self._note("logged in")
            token = app.sessions.start()
            cookie = f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={auth.SESSION_HOURS * 3600}"
            return self._json(200, {"ok": True}, headers=[("Set-Cookie", cookie)])
        app.throttle.failed(self.who)
        self._note("wrong password")
        return self._json(401, {"error": "Wrong password."})

    def _route(self, route, q):
        app, c, m, s, u = self.app, self.app.controller, self.app.maintenance, self.app.sounds, self.app.setup
        method = self.command

        def body():
            return self._read_json()

        if method == "GET":
            if route == "state":
                return self._json(200, c.state())
            if route == "catalog":
                return self._json(200, u.catalog())
            if route == "setup":
                return self._json(200, u.overview())
            if route == "log":
                lines, last = app.bus.since(int(q.get("since", 0)))
                return self._json(200, {"lines": lines, "last": last})
            if route == "log/stream":
                return self._stream(int(q.get("since", 0)))
            if route == "stats":
                return self._json(200, m.stats(q.get("since")))
            if route == "plays.csv":
                return self._send(200, m.csv(), "text/csv", [("Content-Disposition", 'attachment; filename="plays.csv"')])
            if route.startswith("config/component/"):
                return self._json(200, c.component_config(route.rsplit("/", 1)[1]))
            if route == "config/text":
                return self._json(200, c.config_text())
            if route == "servo":
                return self._json(200, c.servo_info(q.get("entry"), q.get("index")))
            if route == "sounds":
                return self._json(200, {**s.listing(), "lip_sync": s.lip_sync_actions()})
            if route == "sounds/file":
                return self._download(s.path_of(q.get("bank"), q.get("file")))
            if route == "mouth":
                return self._json(200, s.mouth(q.get("bank"), q.get("file")))
            if route == "backups":
                return self._json(200, m.list_backups())
            if route == "backups/download":
                return self._download(m.backup_path(q.get("kind"), q.get("name")))
            if route == "update/releases":
                return self._json(200, m.releases())
            if route == "update/log":
                return self._json(200, m.update_log())
        elif method == "POST":
            if route == "run":
                data = body()
                return self._json(200, c.run_action(data.get("entry"), data.get("index")))
            if route == "stop":
                return self._json(200, c.stop())
            if route == "mark":
                data = body()
                self._note(f"marked '{data.get('label')}'")
                return self._json(200, m.mark(data.get("label")))
            if route == "config/check":
                return self._json(200, c.check_text(str(body().get("text", ""))))
            if route == "servo/go":
                data = body()
                return self._json(200, c.servo_go(data.get("entry"), data.get("index"), data.get("angle")))
            if route == "servo/save":
                data = body()
                self._note("saved servo angles")
                return self._json(200, c.servo_save(data.get("entry"), data.get("index"), data.get("marked")))
            if route == "sounds/play":
                data = body()
                return self._json(200, s.play(data.get("bank"), data.get("file")))
            if route == "sounds/lipsync":
                data = body()
                return self._json(200, s.lip_sync(data.get("entry"), data.get("index"), data.get("bank"),
                                                  data.get("file")))
            if route == "components":
                data = body()
                self._note(f"added component '{data.get('name')}'")
                return self._json(200, u.add_component(data.get("name"), data.get("kind"), data.get("class"), data.get("settings")))
            if route == "components/rename":
                data = body()
                self._note(f"renamed component '{data.get('name')}' to '{data.get('new_name')}'")
                return self._json(200, u.rename_component(data.get("name"), data.get("new_name")))
            if route == "components/delete":
                data = body()
                self._note(f"removed component '{data.get('name')}'")
                return self._json(200, u.remove_component(data.get("name")))
            if route == "activators":
                data = body()
                self._note(f"added activator '{data.get('name')}'")
                return self._json(200, u.add_activator(data.get("name"), data.get("class"), data.get("sequence"), data.get("settings")))
            if route == "activators/delete":
                data = body()
                self._note(f"removed activator '{data.get('name')}'")
                return self._json(200, u.remove_activator(data.get("name")))
            if route == "sequences/check":
                return self._json(200, u.check(body().get("sequence")))
            if route == "sequences":
                data = body()
                self._note(f"created sequence '{data.get('name')}'")
                return self._json(200, u.save_sequence(data.get("name"), data.get("sequence") or {}, create=True))
            if route == "sequences/rename":
                data = body()
                self._note(f"renamed sequence '{data.get('name')}' to '{data.get('new_name')}'")
                return self._json(200, u.rename_sequence(data.get("name"), data.get("new_name")))
            if route == "sequences/delete":
                data = body()
                self._note(f"deleted sequence '{data.get('name')}'")
                return self._json(200, u.delete_sequence(data.get("name")))
            if route == "sequences/run":
                return self._json(200, c.run_draft(body().get("sequence")))
            if route == "sequences/to_yaml":
                return self._json(200, u.to_yaml(body().get("sequence")))
            if route == "sequences/from_yaml":
                return self._json(200, u.from_yaml(body().get("text")))
            if route == "sounds/bank":
                data = body()
                self._note(f"created sound bank '{data.get('name')}'")
                return self._json(200, s.create_bank(data.get("name"), data.get("mode")))
            if route == "sounds/delete":
                data = body()
                self._note(f"deleted sound {data.get('file')} from {data.get('bank')}")
                return self._json(200, s.delete_sound(data.get("bank"), data.get("file")))
            if route == "sounds/bank/rename":
                data = body()
                self._note(f"renamed sound bank '{data.get('name')}' to '{data.get('new_name')}'")
                return self._json(200, s.rename_bank(data.get("name"), data.get("new_name")))
            if route == "sounds/bank/delete":
                data = body()
                self._note(f"removed sound bank '{data.get('name')}'")
                return self._json(200, s.delete_bank(data.get("name"), bool(data.get("delete_files"))))
            if route == "backups":
                self._note("made a backup")
                return self._json(200, m.create_backup(body().get("sounds", True)))
            if route == "restore/stage":
                data = body()
                return self._json(200, m.stage_saved(data.get("kind"), data.get("name")))
            if route == "restore/upload":
                return self._json(200, m.stage_upload(self.rfile, self._length()))
            if route == "restore/apply":
                data = body()
                self._note("restored a backup")
                return self._json(200, m.restore(data.get("token"), data.get("only")))
            if route == "update":
                data = body()
                self._note(f"started an update ({data.get('version') or ('previous' if data.get('previous') else 'newest')})")
                return self._json(200, m.start_update(data.get("version"), bool(data.get("previous"))))
        elif method == "PUT":
            if route.startswith("sequences/"):
                name = unquote(route[len("sequences/"):])
                data = body()
                self._note(f"saved sequence '{name}'")
                return self._json(200, u.save_sequence(name, data.get("sequence"), stamp=data.get("stamp")))
            if route.startswith("activators/"):
                name = unquote(route[len("activators/"):])
                data = body()
                self._note(f"changed activator '{name}'")
                return self._json(200, u.update_activator(name, data.get("sequence"), data.get("values"), data.get("reset")))
            if route.startswith("config/component/"):
                data = body()
                self._note(f"saved the settings of {route.rsplit('/', 1)[1]}")
                return self._json(200, c.save_component_config(route.rsplit("/", 1)[1], data.get("values") or {},
                                                               data.get("reset") or []))
            if route == "config/text":
                self._note("saved the config file")
                data = body()
                return self._json(200, c.save_config_text(str(data.get("text", "")), data.get("stamp")))
            if route == "sounds/upload":
                self._note(f"uploaded {q.get('file')} to {q.get('bank')}")
                return self._json(200, s.upload(q.get("bank"), q.get("file"), self._read_raw(60 * 1024 * 1024 + 1)))
            if route == "mouth":
                return self._json(200, s.save_mouth(q.get("bank"), q.get("file"), body().get("levels")))
        raise WebError("Not found.", 404)

    def _download(self, path):
        path = Path(path)
        size = path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with open(path, "rb") as handle:
            while chunk := handle.read(1 << 20):
                self.wfile.write(chunk)

    def _stream(self, since):
        """Server-sent events: each line of the log as it is written."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        bus = self.app.bus
        last = since
        try:
            while not self.app.stopping.is_set():
                lines, last_seen = bus.wait(last, 15)
                if lines:
                    for number, text in lines:
                        self.wfile.write(f"id: {number}\ndata: {json.dumps(text)}\n\n".encode())
                    last = lines[-1][0]
                else:
                    self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


def start_web(get_player, reloader):
    """Start the page for `run`. None when it is turned off; ConfigError-free: any problem is raised for the caller
    to print, and does not stop the machine."""
    settings = WebSettings()
    if not settings.enabled:
        print("Web page: off (web.enabled is false).")
        return None
    if settings.auth == "password" and not settings.password_hash:
        raise RuntimeError("web.auth is 'password' but no password is set. Run: goblin-speaks web-password")
    bus = logbus.LogBus()
    undo = logbus.install(bus)
    try:
        server = WebServer(settings, Controller(get_player, reloader), bus)
    except OSError as error:
        undo()
        raise RuntimeError(f"cannot listen on {settings.bind}:{settings.port} ({error})")
    server._undo_log = undo
    server.start()
    mode = "password required" if settings.auth == "password" else "NO PASSWORD: anyone on the network can use it"

    def announce():
        server.addresses = server.addresses or local_addresses()
        urls = [f"http://{a}:{server.port}" for a in server.addresses] or [f"http://localhost:{server.port}"]
        print(f"Web page: {', '.join(urls)}  ({mode})")
    threading.Thread(target=announce, daemon=True).start()
    return server
