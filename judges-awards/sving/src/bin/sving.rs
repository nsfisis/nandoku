// Sving -- the source code is one pen stroke; the shape of the stroke is the program.
//
//   sving [options] FILE.svg
//   sving [options] FILE.png      (a picture of the line)
//
#![allow(
    clippy::needless_range_loop,
    clippy::manual_range_contains,
    clippy::nonminimal_bool,
    clippy::manual_clamp,
    clippy::type_complexity
)]

use std::io::{self, BufReader, BufWriter, IsTerminal, Read, Write};
use std::process::exit;

use sving::ops::Error;
use sving::path::{self, Seg};
use sving::read::Reading;
use sving::vm::{End, VM};
use sving::{decode, exact, raster, render};

const USAGE: &str = "usage: sving [options] FILE.svg|FILE.png

  --show[=COLS]   draw the line as ASCII art on stderr (default 110 columns)
  --width COLS    width for --show
  --svg FILE      write the stroke back out as a clean SVG ('-' for stdout)
  --dump          print what was read, and where, on stderr
  --list          print just the instructions on stderr (the same for an SVG and a picture of it)
  --trace         print every executed instruction on stderr
  --no-run        read only
  --max-steps N   abort after N instructions
";

fn abort(msg: &str) -> ! {
    eprintln!("{}", msg);
    exit(1)
}

// Ctrl-C stops the run; what was printed is written out first.
#[cfg(unix)]
mod interrupt {
    use std::sync::atomic::{AtomicBool, Ordering};

    pub static HIT: AtomicBool = AtomicBool::new(false);

    extern "C" {
        fn signal(signum: i32, handler: usize) -> usize;
        fn siginterrupt(sig: i32, flag: i32) -> i32;
    }

    extern "C" fn on_interrupt(_: i32) {
        HIT.store(true, Ordering::SeqCst);
    }

    pub fn install() {
        unsafe {
            signal(2, on_interrupt as extern "C" fn(i32) as usize);
            siginterrupt(2, 1);
        }
    }

    pub fn hit() -> bool {
        HIT.load(Ordering::Relaxed)
    }

    // Nobody reads what is written any more (sving ... | head): the end, and
    // not a word, as of any other command
    pub fn broken_pipe() -> ! {
        extern "C" {
            fn raise(sig: i32) -> i32;
        }
        unsafe {
            signal(13, 0);
            raise(13);
        }
        std::process::exit(141)
    }
}

#[cfg(not(unix))]
mod interrupt {
    pub fn install() {}

    pub fn hit() -> bool {
        false
    }

    pub fn broken_pipe() -> ! {
        std::process::exit(141)
    }
}

/// standard output: written at once on a terminal, in blocks otherwise
struct Out<W: Write> {
    w: BufWriter<W>,
    tty: bool,
}

impl<W: Write> Write for Out<W> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        let n = self.w.write(buf)?;
        if self.tty {
            self.w.flush()?;
        }
        Ok(n)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.w.flush()
    }
}

struct Opts {
    width: i64,
    run: bool,
    show: bool,
    svg: Option<String>,
    dump: bool,
    list: bool,
    trace: bool,
    max_steps: Option<i64>,
}

fn main() {
    let mut opts =
        Opts { width: 110, run: true, show: false, svg: None, dump: false, list: false, trace: false, max_steps: None };
    let mut files: Vec<String> = Vec::new();
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--show" => opts.show = true,
            "--width" => opts.width = exact::to_i(args.next().unwrap_or_default().as_bytes()),
            "--svg" => opts.svg = args.next(),
            "--dump" => opts.dump = true,
            "--list" => opts.list = true,
            "--trace" => opts.trace = true,
            "--no-run" => opts.run = false,
            "--max-steps" => opts.max_steps = Some(exact::to_i(args.next().unwrap_or_default().as_bytes())),
            "-h" | "--help" => {
                print!("{}", USAGE);
                exit(0);
            }
            "-" => files.push(a),
            _ => {
                let cols = a.strip_prefix("--show=").filter(|d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()));
                if let Some(d) = cols {
                    opts.show = true;
                    opts.width = exact::to_i(d.as_bytes());
                } else if a.starts_with('-') {
                    abort(&format!("sving: unknown option {}", a));
                } else {
                    files.push(a);
                }
            }
        }
    }
    if files.is_empty() {
        abort("sving: no input file (use - for stdin)");
    }

    let mut src = Vec::new();
    let got = if files[0] == "-" {
        io::stdin().lock().read_to_end(&mut src).map(|_| ())
    } else {
        std::fs::read(&files[0]).map(|d| src = d)
    };
    if let Err(e) = got {
        abort(&format!("sving: {}: {}", files[0], e));
    }
    let mut segs: Option<Vec<Seg>> = None;
    let mut read = || -> Result<Reading, Error> {
        if raster::is_png(&src) {
            raster::read(&src)
        } else {
            let s = path::stroke(&src)?;
            let dec = decode::decode(&s, path::stroke_width(&src));
            segs = Some(s);
            dec
        }
    };
    let dec = match read() {
        Ok(d) => d,
        Err(e) => abort(&format!("sving: {}", e)),
    };

    if opts.show {
        eprintln!("{}", render::ascii(&dec, opts.width, true));
    }
    if let Some(to) = &opts.svg {
        let segs = match &segs {
            Some(s) => s,
            None => abort("sving: --svg writes back a curve, and a picture has none"),
        };
        let s = render::svg(segs, dec.unit, &[], Some(dec.width));
        if to == "-" {
            println!("{}", s);
        } else if let Err(e) = std::fs::write(to, s + "\n") {
            abort(&format!("sving: {}: {}", to, e));
        }
    }
    if opts.dump {
        eprintln!("{}", render::dump(&dec));
    }
    if opts.list {
        eprintln!("{}", render::list(&dec));
    }

    if !opts.run {
        exit(0);
    }

    let stdout = io::stdout();
    let tty = stdout.is_terminal();
    let mut out = Out { w: BufWriter::with_capacity(1 << 16, stdout.lock()), tty };
    let mut input = BufReader::new(io::stdin().lock());
    let mut err = BufWriter::new(io::stderr().lock());
    interrupt::install();
    let end = {
        let mut vm = VM::new(
            &dec.prog,
            &dec.partners,
            &mut input,
            &mut out,
            opts.max_steps,
            if opts.trace { Some(&mut err) } else { None },
        );
        vm.stop = Some(&interrupt::hit);
        vm.run()
    };
    let _ = err.flush();
    drop(err);
    let flushed = out.flush();
    let unwritten = |e: io::Error| -> ! {
        if e.kind() == io::ErrorKind::BrokenPipe {
            interrupt::broken_pipe();
        }
        abort(&format!("sving: {}", e))
    };
    match end {
        Ok(End::Done) => {}
        Ok(End::Stopped) => exit(130),
        Ok(End::Unwritten(e)) => unwritten(e),
        Err(e) => abort(&format!("sving: {}", e)),
    }
    if let Err(e) = flushed {
        unwritten(e);
    }
}
