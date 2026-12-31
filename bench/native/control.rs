// Single-threaded, std-only benchmark control for the Blood client's I/O design.
// Only the Core NATS operations used by this benchmark are implemented.
use std::env;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::time::Instant;

const SUBJECT: &str = "bench.loop";

struct Client {
    rx: BufReader<TcpStream>,
    tx: Vec<u8>,
}

struct Message {
    subject: String,
    sid: u64,
    data: Vec<u8>,
}

impl Client {
    fn connect() -> Self {
        let socket = TcpStream::connect(env::var("NATS_ADDR").unwrap()).unwrap();
        socket.set_nodelay(true).unwrap();
        let mut c = Client {
            rx: BufReader::with_capacity(65536, socket),
            tx: Vec::with_capacity(32768),
        };
        assert!(c.line().starts_with("INFO "));
        c.tx.extend_from_slice(b"CONNECT {\"verbose\":false,\"pedantic\":false,\"lang\":\"rust\",\"version\":\"0.1.0\",\"protocol\":1}\r\nPING\r\n");
        c.send();
        assert_eq!(c.control(), "PONG");
        write!(c.tx, "SUB {SUBJECT} 1\r\nPING\r\n").unwrap();
        c.send();
        assert_eq!(c.control(), "PONG");
        c
    }

    fn send(&mut self) {
        if !self.tx.is_empty() {
            self.rx.get_mut().write_all(&self.tx).unwrap();
            self.tx.clear();
        }
    }

    fn line(&mut self) -> String {
        let mut line = String::new();
        self.rx.by_ref().take(16386).read_line(&mut line).unwrap();
        assert!(line.ends_with("\r\n"), "truncated or invalid frame");
        line.truncate(line.len() - 2);
        line
    }

    fn control(&mut self) -> String {
        loop {
            let line = self.line();
            match line.as_str() {
                "PING" => self.rx.get_mut().write_all(b"PONG\r\n").unwrap(),
                "+OK" => (),
                s if s.starts_with("INFO ") => (),
                s if s.starts_with("-ERR") => panic!("{s}"),
                _ => return line,
            }
        }
    }

    fn publish(&mut self, subject: &str, data: &[u8]) {
        assert!(!subject.is_empty() && subject.len() <= 512 && data.len() <= 1048576);
        assert!(
            subject
                .split('.')
                .all(|t| !t.is_empty()
                    && t.bytes().all(|b| b > 32 && !matches!(b, 127 | b'*' | b'>')))
        );
        write!(self.tx, "PUB {subject} {}\r\n", data.len()).unwrap();
        self.tx.extend_from_slice(data);
        self.tx.extend_from_slice(b"\r\n");
        if self.tx.len() >= 32768 {
            self.send();
        }
    }

    fn next(&mut self) -> Message {
        self.send();
        let line = self.control();
        let mut fields = line.split_ascii_whitespace();
        assert_eq!(fields.next(), Some("MSG"));
        let subject = fields.next().unwrap().to_owned();
        let sid = fields.next().unwrap().parse().unwrap();
        let size: usize = fields.next().unwrap().parse().unwrap();
        assert!(fields.next().is_none() && size <= 1048576);
        let mut data = vec![0; size];
        self.rx.read_exact(&mut data).unwrap();
        let mut trailer = [0; 2];
        self.rx.read_exact(&mut trailer).unwrap();
        assert_eq!(&trailer, b"\r\n");
        Message { subject, sid, data }
    }

    fn exchange(&mut self, data: &mut [u8], first: usize, count: usize) {
        for i in first..first + count {
            data[..8].copy_from_slice(&(i as u64).to_le_bytes());
            self.publish(SUBJECT, data);
        }
        for i in first..first + count {
            let msg = self.next();
            data[..8].copy_from_slice(&(i as u64).to_le_bytes());
            assert!(
                msg.sid == 1 && msg.subject == SUBJECT && msg.data == data,
                "invalid delivery at sequence {i}"
            );
        }
    }
}

fn main() {
    let mut args = env::args().skip(1);
    assert_eq!(args.next().as_deref(), Some("bench"));
    let mut number = || args.next().unwrap().parse::<usize>().unwrap();
    let (total, size, batch) = (number(), number(), number());
    assert!(
        (1..=100000000).contains(&total)
            && (8..=1048576).contains(&size)
            && (1..=4096).contains(&batch)
            && batch <= 1048576 / size
    );
    let mut conn = Client::connect();
    let mut data = vec![b'x'; size];
    for i in 0..(1024.min(1048576 / size) / batch + 1) {
        conn.exchange(&mut data, total + i * batch, batch);
    }
    let mut samples = Vec::with_capacity(if batch == 1 { total } else { 0 });
    let start = Instant::now();
    for first in (0..total).step_by(batch) {
        let count = batch.min(total - first);
        let before = (batch == 1).then(Instant::now);
        conn.exchange(&mut data, first, count);
        if let Some(t) = before {
            samples.push(t.elapsed().as_nanos() as u64);
        }
    }
    let elapsed = start.elapsed().as_nanos();
    let (p50, p99) = if batch == 1 {
        samples.sort_unstable();
        (samples[(total - 1) / 2], samples[(total * 99 - 1) / 100])
    } else {
        (0, 0)
    };
    println!("{total} {elapsed} {p50} {p99}");
}
