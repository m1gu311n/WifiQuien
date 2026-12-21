//! Servidor HTTP mínimo para la red local (agente de avisos). Una petición por conexión, con límites de
//! tamaño, de tiempo y de conexiones a la vez.

use std::io::{BufRead, BufReader, Read, Write};
use std::net::{IpAddr, TcpListener, TcpStream};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::time::{Duration, Instant};

const MAX_HEAD: usize = 8192;
const MAX_CONNECTIONS: usize = 16;
const TIMEOUT: Duration = Duration::from_secs(5);

#[derive(Debug)]
pub struct Req {
    pub peer: IpAddr,
    pub method: String,
    pub path: String,
    pub headers: Vec<(String, String)>,
    pub body: Vec<u8>,
}

impl Req {
    pub fn header(&self, name: &str) -> &str {
        self.headers.iter().find(|(k, _)| k.eq_ignore_ascii_case(name)).map_or("", |(_, v)| v)
    }
}

/// Código y cuerpo JSON.
pub type Answer = (u16, serde_json::Value);
pub type Handler = Arc<dyn Fn(&Req) -> Answer + Send + Sync>;

/// Respuesta con cualquier tipo de contenido y cabeceras de más (el panel web del gateway).
pub struct Response {
    pub code: u16,
    pub content_type: &'static str,
    pub body: Vec<u8>,
    pub headers: Vec<(&'static str, &'static str)>,
}

impl From<Answer> for Response {
    fn from((code, body): Answer) -> Self {
        Self { code, content_type: "application/json; charset=utf-8", body: body.to_string().into_bytes(), headers: vec![] }
    }
}

pub type RawHandler = Arc<dyn Fn(&Req) -> Response + Send + Sync>;

pub struct Server {
    stop: Arc<AtomicBool>,
    thread: Option<std::thread::JoinHandle<()>>,
    pub port: u16,
}

/// Lee hasta `limit` bytes sin dejar que un cliente lento retenga el hilo más de lo debido.
struct Deadline<'a>(&'a TcpStream, Instant);

impl Read for Deadline<'_> {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        let left = self.1.saturating_duration_since(Instant::now());
        if left.is_zero() {
            return Err(std::io::ErrorKind::TimedOut.into());
        }
        self.0.set_read_timeout(Some(left))?;
        self.0.read(buf)
    }
}

fn read_request(s: &TcpStream, peer: IpAddr, max_body: usize) -> Result<Req, u16> {
    let mut r = BufReader::new(Deadline(s, Instant::now() + TIMEOUT));
    let mut head = vec![];
    loop {
        let before = head.len();
        let n = (&mut r).take((MAX_HEAD - before) as u64).read_until(b'\n', &mut head).map_err(|_| 400u16)?;
        if n == 0 {
            return Err(if before >= MAX_HEAD { 431 } else { 400 });
        }
        if matches!(&head[before..], b"\r\n" | b"\n") {
            break;
        }
    }
    let head = String::from_utf8(head).map_err(|_| 400u16)?;
    let mut lines = head.lines();
    let mut first = lines.next().unwrap_or("").split(' ');
    let (Some(method), Some(path), Some(v)) = (first.next(), first.next(), first.next()) else { return Err(400) };
    if !v.starts_with("HTTP/1.") {
        return Err(400);
    }
    let headers: Vec<(String, String)> =
        lines.filter_map(|l| l.split_once(':')).map(|(k, v)| (k.trim().to_string(), v.trim().to_string())).collect();
    let mut req = Req { peer, method: method.into(), path: path.into(), headers, body: vec![] };
    if !req.header("Transfer-Encoding").is_empty() {
        return Err(411);
    }
    let len: usize = match req.header("Content-Length") {
        "" => 0,
        n => n.parse().map_err(|_| 400u16)?,
    };
    if len > max_body {
        return Err(413);
    }
    req.body = vec![0; len];
    r.read_exact(&mut req.body).map_err(|_| 400u16)?;
    Ok(req)
}

fn respond(mut s: &TcpStream, r: Response) {
    let reason = match r.code {
        200 => "OK",
        400 => "Bad Request",
        401 => "Unauthorized",
        403 => "Forbidden",
        404 => "Not Found",
        411 => "Length Required",
        413 => "Payload Too Large",
        429 => "Too Many Requests",
        431 => "Request Header Fields Too Large",
        500 => "Internal Server Error",
        _ => "Error",
    };
    let mut head = format!(
        "HTTP/1.1 {} {reason}\r\nContent-Type: {}\r\nContent-Length: {}\r\nConnection: close\r\n",
        r.code,
        r.content_type,
        r.body.len()
    );
    for (k, v) in &r.headers {
        head.push_str(&format!("{k}: {v}\r\n"));
    }
    head.push_str("\r\n");
    let _ = s.set_write_timeout(Some(TIMEOUT));
    let _ = s.write_all(head.as_bytes()).and_then(|_| s.write_all(&r.body));
    let _ = s.flush();
}

impl Server {
    pub fn start(addr: (&str, u16), max_body: usize, handler: Handler) -> std::io::Result<Self> {
        Self::start_raw(addr, max_body, Arc::new(move |r| handler(r).into()))
    }

    pub fn start_raw(addr: (&str, u16), max_body: usize, handler: RawHandler) -> std::io::Result<Self> {
        let listener = TcpListener::bind(addr)?;
        // sin bloqueo, para poder pararlo: en cada vuelta se mira si hay que salir
        listener.set_nonblocking(true)?;
        let port = listener.local_addr()?.port();
        let stop = Arc::new(AtomicBool::new(false));
        let (flag, active) = (stop.clone(), Arc::new(AtomicUsize::new(0)));
        let thread = std::thread::spawn(move || {
            while !flag.load(Ordering::Relaxed) {
                let Ok((s, peer)) = listener.accept() else {
                    std::thread::sleep(Duration::from_millis(80));
                    continue;
                };
                if active.load(Ordering::Relaxed) >= MAX_CONNECTIONS || s.set_nonblocking(false).is_err() {
                    continue;
                }
                active.fetch_add(1, Ordering::Relaxed);
                let (handler, active) = (handler.clone(), active.clone());
                std::thread::spawn(move || {
                    struct Done(Arc<AtomicUsize>);
                    impl Drop for Done {
                        fn drop(&mut self) {
                            self.0.fetch_sub(1, Ordering::Relaxed);
                        }
                    }
                    let _done = Done(active);
                    let answer = match read_request(&s, peer.ip(), max_body) {
                        Ok(r) => handler(&r),
                        Err(code) => (code, serde_json::json!({"error": "Petición no válida."})).into(),
                    };
                    respond(&s, answer);
                });
            }
        });
        Ok(Self { stop, thread: Some(thread), port })
    }
}

impl Drop for Server {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn raw(port: u16, data: &[u8]) -> String {
        let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
        s.write_all(data).unwrap();
        let _ = s.shutdown(std::net::Shutdown::Write);
        let mut out = String::new();
        let _ = s.read_to_string(&mut out);
        out
    }

    #[test]
    fn serves_and_limits() {
        let h: Handler = Arc::new(|r| (200, serde_json::json!({"m": r.method, "p": r.path, "n": r.body.len(), "h": r.header("x-a")})));
        let srv = Server::start(("127.0.0.1", 0), 10, h).unwrap();
        let ok = raw(srv.port, b"POST /a HTTP/1.1\r\nX-A: b\r\nContent-Length: 3\r\n\r\nabc");
        assert!(ok.starts_with("HTTP/1.1 200") && ok.contains(r#""n":3"#) && ok.contains(r#""h":"b""#), "{ok}");
        assert!(raw(srv.port, b"POST /a HTTP/1.1\r\nContent-Length: 11\r\n\r\n").starts_with("HTTP/1.1 413"));
        assert!(raw(srv.port, b"POST /a HTTP/1.1\r\nContent-Length: 5\r\n\r\nab").starts_with("HTTP/1.1 400"));
        assert!(raw(srv.port, b"basura\r\n\r\n").starts_with("HTTP/1.1 400"));
        let port = srv.port;
        drop(srv);
        assert!(TcpListener::bind(("127.0.0.1", port)).is_ok(), "el puerto queda libre");
    }
}
