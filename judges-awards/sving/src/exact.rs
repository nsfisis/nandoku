// Sums, sorting, number formatting and random numbers, done in one fixed way.
//
// What the pen draws, and what is read from a drawing, must not depend on
// the machine or on the library at hand: a drawing is checked by reading it
// back, and the examples are compared byte for byte.  So the routines whose
// results depend on HOW they are computed are written out here:
//
//   * sums of floats are added with Kahan-Babuska compensation;
//   * max / min keep the FIRST of equal elements;
//   * sorting by a numeric key is an introsort, which is not stable;
//   * numbers are written with %.2f and %g, and read, by the rules below;
//   * random numbers are the Mersenne Twister's.

// ---- sum ---------------------------------------------------------------------

/// The sum of floats, with compensation.
pub fn sum<I: IntoIterator<Item = f64>>(it: I) -> f64 {
    let mut f = 0.0f64;
    let mut c = 0.0f64;
    for x in it {
        if f.is_nan() {
            continue;
        }
        if x.is_nan() {
            f = x;
            continue;
        }
        if x.is_infinite() {
            if f.is_infinite() && x.is_sign_negative() != f.is_sign_negative() {
                f = f64::NAN;
            } else {
                f = x;
            }
            continue;
        }
        if f.is_infinite() {
            continue;
        }
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    f + c
}

// ---- max, min ------------------------------------------------------------------

/// [a, b].max
#[inline]
pub fn max2(a: f64, b: f64) -> f64 {
    if b > a {
        b
    } else {
        a
    }
}

/// [a, b].min
#[inline]
pub fn min2(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

/// The greatest (the first of equals; None for an empty array)
pub fn max<I: IntoIterator<Item = f64>>(it: I) -> Option<f64> {
    let mut it = it.into_iter();
    let mut r = it.next()?;
    for v in it {
        if v > r {
            r = v;
        }
    }
    Some(r)
}

/// The least (the first of equals; None for an empty array)
pub fn min<I: IntoIterator<Item = f64>>(it: I) -> Option<f64> {
    let mut it = it.into_iter();
    let mut r = it.next()?;
    for v in it {
        if v < r {
            r = v;
        }
    }
    Some(r)
}

// ---- sort_by -------------------------------------------------------------------
// Sorting by a key, where every key is a float or a small integer: the
// [key, element] pairs are sorted with an introsort.  Up to 16 elements
// that is an insertion sort (stable); beyond, equal keys may change places.

fn insertion_sort<K: PartialOrd + Copy>(a: &mut [(K, usize)], begin: isize, end: isize) {
    if end - begin < 2 {
        return;
    }
    let mut index = begin + 1;
    while index < end {
        let tmp = a[index as usize];
        let mut j = index;
        let mut k = index;
        if tmp.0 < a[begin as usize].0 {
            while begin < j {
                k -= 1;
                a[j as usize] = a[k as usize];
                j = k;
            }
        } else {
            loop {
                k -= 1;
                if !(tmp.0 < a[k as usize].0) {
                    break;
                }
                a[j as usize] = a[k as usize];
                j = k;
            }
        }
        a[j as usize] = tmp;
        index += 1;
    }
}

fn heap_down<K: PartialOrd + Copy>(a: &mut [(K, usize)], begin: isize, mut offset: usize, len: usize) {
    let b = begin as usize;
    let tmp = a[b + offset];
    loop {
        let mut c = (offset << 1) + 1;
        if c > len {
            break;
        }
        if c < len && a[b + c].0 < a[b + c + 1].0 {
            c += 1;
        }
        if !(tmp.0 < a[b + c].0) {
            break;
        }
        a[b + offset] = a[b + c];
        offset = c;
    }
    a[b + offset] = tmp;
}

fn heap_sort<K: PartialOrd + Copy>(a: &mut [(K, usize)], begin: isize, end: isize) {
    let n = (end - begin) as usize;
    if n < 2 {
        return;
    }
    let mut offset = n >> 1;
    while offset > 0 {
        offset -= 1;
        heap_down(a, begin, offset, n - 1);
    }
    let mut offset = n - 1;
    while offset > 0 {
        a.swap(begin as usize, begin as usize + offset);
        offset -= 1;
        heap_down(a, begin, 0, offset);
    }
}

fn med3<K: PartialOrd + Copy>(a: K, b: K, c: K) -> K {
    if a < b {
        if b < c {
            b
        } else if c < a {
            a
        } else {
            c
        }
    } else if c < b {
        b
    } else if a < c {
        a
    } else {
        c
    }
}

fn quicksort_intro<K: PartialOrd + Copy>(a: &mut [(K, usize)], begin: isize, end: isize, d: usize) {
    if end - begin <= 16 {
        insertion_sort(a, begin, end);
        return;
    }
    if d == 0 {
        heap_sort(a, begin, end);
        return;
    }
    let x = med3(a[begin as usize].0, a[(begin + ((end - begin) >> 1)) as usize].0, a[(end - 1) as usize].0);
    let mut i = begin;
    let mut j = end - 1;
    loop {
        while a[i as usize].0 < x {
            i += 1;
        }
        while x < a[j as usize].0 {
            j -= 1;
        }
        if i <= j {
            a.swap(i as usize, j as usize);
            i += 1;
            j -= 1;
        }
        if !(i <= j) {
            break;
        }
    }
    j += 1;
    if end - j > 1 {
        quicksort_intro(a, j, end, d - 1);
    }
    if i - begin > 1 {
        quicksort_intro(a, begin, i, d - 1);
    }
}

/// The order in which elements with these keys are put: the
/// indices of the elements, sorted.
pub fn sort_by_order<K: PartialOrd + Copy>(keys: &[K]) -> Vec<usize> {
    let mut a: Vec<(K, usize)> = keys.iter().copied().zip(0..).collect();
    let n = a.len();
    if n > 1 {
        let sorted = (1..n).all(|i| !(a[i - 1].0 > a[i].0));
        if !sorted {
            let d = (usize::BITS - n.leading_zeros() - 1) as usize;
            quicksort_intro(&mut a, 0, n as isize, d << 1);
        }
    }
    a.into_iter().map(|(_, i)| i).collect()
}

/// v.sort_by! { |e| key(e) } with numeric keys
pub fn sort_by<T, K: PartialOrd + Copy, F: Fn(&T) -> K>(v: &mut Vec<T>, key: F) {
    let keys: Vec<K> = v.iter().map(|e| key(e)).collect();
    let order = sort_by_order(&keys);
    let mut old: Vec<Option<T>> = std::mem::take(v).into_iter().map(Some).collect();
    for i in order {
        v.push(old[i].take().unwrap());
    }
}

// ---- format ----------------------------------------------------------------------

// Floats are formatted after David Gay's dtoa, changed in one place.  dtoa first tries to make the digits with floating
// point arithmetic; when what is left after the last digit is so near to a
// half that this cannot tell which side of it the number is on, Gay's code
// goes and works it out exactly.  Here it is rounded half to even there and then.
// So a number a few units in the last place off a tie is rounded as a tie:
// format('%.2f', 2.675) is "2.68", though 2.675 is a little less than 2.675.
// Everywhere else the digits are the correctly rounded ones.

#[derive(PartialEq)]
enum Round {
    Exact,    // the correctly rounded digits
    HalfDown, // taken for a tie: the digits cut short, as they are
    HalfUp,   // taken for a tie: the digits cut short, and one added to the last
}

const TENS: [f64; 23] = [
    1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12, 1e13, 1e14, 1e15, 1e16, 1e17, 1e18, 1e19, 1e20,
    1e21, 1e22,
];
const BIGTENS: [f64; 5] = [1e16, 1e32, 1e64, 1e128, 1e256];

/// What dtoa's attempt with floating point arithmetic comes to, for d > 0:
/// mode 2 is ndigits digits in all, mode 3 ndigits of them past the point.
fn dtoa_quick(d: f64, mode: i32, ndigits: i32) -> Round {
    let bits = d.to_bits();
    let mut i = ((bits >> 52) & 0x7ff) as i32;
    if i == 0 {
        return Round::Exact; // (too small to be written with 14 digits)
    }
    let d2 = f64::from_bits((bits & 0x000f_ffff_ffff_ffff) | 0x3ff0_0000_0000_0000);
    i -= 1023;
    let ds = (d2 - 1.5) * 0.289529654602168 + 0.1760912590558 + i as f64 * 0.301029995663981;
    let mut k = ds as i32;
    if ds < 0.0 && ds != k as f64 {
        k -= 1; // want k = floor(ds)
    }
    let mut k_check = true;
    if (0..=22).contains(&k) {
        if d < TENS[k as usize] {
            k -= 1;
        }
        k_check = false;
    }
    let (mut ilim, ilim1) = if mode == 2 {
        let n = if ndigits <= 0 { 1 } else { ndigits };
        (n, n)
    } else {
        (ndigits + k + 1, ndigits + k)
    };
    if !(0..=14).contains(&ilim) {
        return Round::Exact;
    }

    // Try to get by with floating-point arithmetic.
    let mut d = d;
    let mut i = 0usize;
    let mut ieps = 2; // conservative
    if k > 0 {
        let mut ds = TENS[(k & 0xf) as usize];
        let mut j = k >> 4;
        if j & 0x10 != 0 {
            // prevent overflows
            j &= 0x10 - 1;
            d /= BIGTENS[4];
            ieps += 1;
        }
        while j != 0 {
            if j & 1 != 0 {
                ieps += 1;
                ds *= BIGTENS[i];
            }
            j >>= 1;
            i += 1;
        }
        d /= ds;
    } else if k != 0 {
        let j1 = -k;
        d *= TENS[(j1 & 0xf) as usize];
        let mut j = j1 >> 4;
        while j != 0 {
            if j & 1 != 0 {
                ieps += 1;
                d *= BIGTENS[i];
            }
            j >>= 1;
            i += 1;
        }
    }
    if k_check && d < 1.0 && ilim > 0 {
        if ilim1 <= 0 {
            return Round::Exact;
        }
        ilim = ilim1;
        d *= 10.0;
        ieps += 1;
    }
    let mut eps = ieps as f64 * d + 7.0;
    eps = f64::from_bits(eps.to_bits().wrapping_sub(52 << 52));
    if ilim == 0 {
        return Round::Exact;
    }
    // Generate ilim digits, then fix them up.
    eps *= TENS[(ilim - 1) as usize];
    let mut i = 1;
    loop {
        let l = d as i64;
        d -= l as f64;
        if d == 0.0 {
            ilim = i;
        }
        if i == ilim {
            if d > 0.5 + eps || d < 0.5 - eps {
                return Round::Exact;
            }
            return if l & 1 != 0 { Round::HalfUp } else { Round::HalfDown };
        }
        i += 1;
        d *= 10.0;
    }
}

/// The digits of d > 0, all of them: d is 0.DIGITS times ten to the power
/// that is returned with them.
fn all_digits(d: f64) -> (Vec<u8>, i32) {
    let s = format!("{:.800e}", d);
    let (mant, exp) = s.split_once('e').unwrap();
    let digits: Vec<u8> = mant.bytes().filter(|b| b.is_ascii_digit()).map(|b| b - b'0').collect();
    (digits, exp.parse::<i32>().unwrap() + 1)
}

/// The first n digits of d, the last one put up by one if asked
fn cut_digits(d: f64, n: usize, up: bool) -> (Vec<u8>, i32) {
    let (mut digits, mut decpt) = all_digits(d);
    digits.resize(n.max(digits.len()), 0);
    digits.truncate(n);
    if up {
        let mut i = n;
        loop {
            if i == 0 {
                digits.insert(0, 1);
                digits.pop();
                decpt += 1;
                break;
            }
            i -= 1;
            if digits[i] == 9 {
                digits[i] = 0;
            } else {
                digits[i] += 1;
                break;
            }
        }
    }
    (digits, decpt)
}

/// format("%.{prec}f", v)
pub fn fmt_f(v: f64, prec: usize) -> String {
    if v.is_nan() {
        return "NaN".to_string();
    }
    if v.is_infinite() {
        return if v < 0.0 { "-Inf".to_string() } else { "Inf".to_string() };
    }
    let how = if v == 0.0 { Round::Exact } else { dtoa_quick(v.abs(), 3, prec as i32) };
    if how == Round::Exact {
        return format!("{:.*}", prec, v);
    }
    let (_, decpt) = all_digits(v.abs());
    let n = decpt + prec as i32; // (at least 1: the digits were made)
    let (digits, decpt) = cut_digits(v.abs(), n.max(1) as usize, how == Round::HalfUp);
    let mut out = String::new();
    if v < 0.0 {
        out.push('-');
    }
    if decpt <= 0 {
        out.push('0');
    } else {
        for k in 0..decpt as usize {
            out.push((b'0' + digits.get(k).copied().unwrap_or(0)) as char);
        }
    }
    if prec > 0 {
        out.push('.');
        for k in 0..prec as i32 {
            let at = decpt + k;
            let dg = if at < 0 { 0 } else { digits.get(at as usize).copied().unwrap_or(0) };
            out.push((b'0' + dg) as char);
        }
    }
    out
}

/// format('%g', v)
pub fn fmt_g(v: f64) -> String {
    if v.is_nan() {
        return "NaN".to_string();
    }
    if v.is_infinite() {
        return if v < 0.0 { "-Inf".to_string() } else { "Inf".to_string() };
    }
    if v == 0.0 {
        return if v.is_sign_negative() { "-0".to_string() } else { "0".to_string() };
    }
    let p = 6usize;
    // the six digits, and where the point is
    let how = dtoa_quick(v.abs(), 2, p as i32);
    let (digits, decpt) = if how == Round::Exact {
        let e = format!("{:.*e}", p - 1, v.abs());
        let (mant, exp) = e.split_once('e').unwrap();
        let digits: Vec<u8> = mant.bytes().filter(|b| b.is_ascii_digit()).map(|b| b - b'0').collect();
        (digits, exp.parse::<i32>().unwrap() + 1)
    } else {
        cut_digits(v.abs(), p, how == Round::HalfUp)
    };
    let mut digits: Vec<u8> = digits;
    // (the noughts at the end are not written -- but where dtoa took the
    // number for a tie, left the last digit as it was, and then found the
    // number to be more than the tie after all, it forgets to take them off)
    // (nor does it take them off a whole number)
    let kept = how == Round::HalfDown && {
        let (all, _) = all_digits(v.abs());
        let rest = &all[p.min(all.len())..];
        (v.fract() == 0.0 && decpt - 1 <= 14)
            || (!rest.is_empty() && (rest[0] > 5 || (rest[0] == 5 && rest[1..].iter().any(|&d| d != 0))))
    };
    while !kept && digits.len() > 1 && *digits.last().unwrap() == 0 {
        digits.pop();
    }
    let x = decpt - 1;
    let ch = |d: &u8| (b'0' + d) as char;
    let mut out = String::new();
    if v < 0.0 {
        out.push('-');
    }
    if x < -4 || x >= p as i32 {
        out.push(ch(&digits[0]));
        if digits.len() > 1 {
            out.push('.');
            out.extend(digits[1..].iter().map(ch));
        }
        out.push_str(&format!("e{}{:02}", if x < 0 { '-' } else { '+' }, x.abs()));
    } else if decpt <= 0 {
        out.push_str("0.");
        for _ in 0..(-decpt) {
            out.push('0');
        }
        out.extend(digits.iter().map(ch));
    } else {
        for k in 0..decpt as usize {
            out.push(digits.get(k).map(ch).unwrap_or('0'));
        }
        if digits.len() > decpt as usize {
            out.push('.');
            out.extend(digits[decpt as usize..].iter().map(ch));
        }
    }
    out
}

/// A text in quotes, with escapes, for messages
pub fn inspect(s: &str) -> String {
    let mut out = String::from("\"");
    let cs: Vec<char> = s.chars().collect();
    for (i, &c) in cs.iter().enumerate() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\t' => out.push_str("\\t"),
            '\r' => out.push_str("\\r"),
            '\x0c' => out.push_str("\\f"),
            '\x0b' => out.push_str("\\v"),
            '\x08' => out.push_str("\\b"),
            '\x07' => out.push_str("\\a"),
            '\x1b' => out.push_str("\\e"),
            '#' => {
                if matches!(cs.get(i + 1), Some('{') | Some('$') | Some('@')) {
                    out.push_str("\\#");
                } else {
                    out.push('#');
                }
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => out.push_str(&format!("\\x{:02X}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

// ---- to_f, to_i ------------------------------------------------------------------

fn is_space(b: u8) -> bool {
    matches!(b, b' ' | b'\t' | b'\n' | b'\x0b' | b'\x0c' | b'\r')
}

/// the number the text starts with, 0.0 if it starts with none
pub fn to_f(s: &[u8]) -> f64 {
    let mut i = 0;
    while i < s.len() && is_space(s[i]) {
        i += 1;
    }
    let mut t = String::new();
    if i < s.len() && (s[i] == b'-' || s[i] == b'+') {
        t.push(s[i] as char);
        i += 1;
    }
    // digits, with single underscores between them
    let digits = |i: &mut usize, t: &mut String| -> usize {
        let mut n = 0;
        while *i < s.len() {
            if s[*i].is_ascii_digit() {
                t.push(s[*i] as char);
                *i += 1;
                n += 1;
            } else if s[*i] == b'_' && n > 0 && *i + 1 < s.len() && s[*i + 1].is_ascii_digit() {
                *i += 1;
            } else {
                break;
            }
        }
        n
    };
    let n = digits(&mut i, &mut t);
    if n == 0 {
        // (".5" is 0.5)
        if !(i + 1 < s.len() && s[i] == b'.' && s[i + 1].is_ascii_digit()) {
            return 0.0;
        }
        t.push('0');
    }
    if i + 1 < s.len() && s[i] == b'.' && s[i + 1].is_ascii_digit() {
        t.push('.');
        i += 1;
        digits(&mut i, &mut t);
    } else if n > 0 && i + 1 < s.len() && s[i] == b'.' && (s[i + 1] == b'e' || s[i + 1] == b'E') {
        i += 1; // ("1.e5" is 1e5)
    }
    if i < s.len() && (s[i] == b'e' || s[i] == b'E') {
        let mut j = i + 1;
        let mut e = String::from("e");
        if j < s.len() && (s[j] == b'-' || s[j] == b'+') {
            e.push(s[j] as char);
            j += 1;
        }
        if j < s.len() && s[j].is_ascii_digit() {
            digits(&mut j, &mut e);
            t.push_str(&e);
        }
    }
    t.parse::<f64>().unwrap_or(0.0)
}

/// the integer the text starts with, 0 if it starts with none
pub fn to_i(s: &[u8]) -> i64 {
    let mut i = 0;
    while i < s.len() && is_space(s[i]) {
        i += 1;
    }
    let mut neg = false;
    if i < s.len() && (s[i] == b'-' || s[i] == b'+') {
        neg = s[i] == b'-';
        i += 1;
    }
    let mut v: i64 = 0;
    let mut n = 0;
    while i < s.len() {
        if s[i].is_ascii_digit() {
            v = v.saturating_mul(10).saturating_add((s[i] - b'0') as i64);
            n += 1;
            i += 1;
        } else if s[i] == b'_' && n > 0 && i + 1 < s.len() && s[i + 1].is_ascii_digit() {
            i += 1;
        } else {
            break;
        }
    }
    if neg {
        -v
    } else {
        v
    }
}

// ---- Random --------------------------------------------------------------------
// The Mersenne Twister MT19937, seeded from an integer by init_by_array.

const N: usize = 624;
const M: usize = 397;

pub struct Random {
    state: [u32; N],
    next: usize,
    left: i32,
}

impl Random {
    /// Random.new(seed)
    pub fn new(seed: i64) -> Random {
        let mut r = Random { state: [0; N], next: N, left: 1 };
        // the seed in 32-bit words, the least significant first
        let a = seed.unsigned_abs();
        let buf = [a as u32, (a >> 32) as u32];
        let mut len = if buf[1] != 0 { 2 } else { 1 };
        if len == 1 {
            r.init_genrand(buf[0]);
        } else {
            if buf[len - 1] == 1 {
                len -= 1; // (the leading-zero guard)
            }
            r.init_by_array(&buf[..len]);
        }
        r
    }

    fn init_genrand(&mut self, s: u32) {
        self.state[0] = s;
        for j in 1..N {
            self.state[j] =
                1812433253u32.wrapping_mul(self.state[j - 1] ^ (self.state[j - 1] >> 30)).wrapping_add(j as u32);
        }
        self.left = 1;
        self.next = N;
    }

    fn init_by_array(&mut self, key: &[u32]) {
        self.init_genrand(19650218);
        let mut i = 1;
        let mut j = 0;
        let mut k = if N > key.len() { N } else { key.len() };
        while k > 0 {
            self.state[i] = (self.state[i] ^ (self.state[i - 1] ^ (self.state[i - 1] >> 30)).wrapping_mul(1664525))
                .wrapping_add(key[j])
                .wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= N {
                self.state[0] = self.state[N - 1];
                i = 1;
            }
            if j >= key.len() {
                j = 0;
            }
            k -= 1;
        }
        k = N - 1;
        while k > 0 {
            self.state[i] = (self.state[i] ^ (self.state[i - 1] ^ (self.state[i - 1] >> 30)).wrapping_mul(1566083941))
                .wrapping_sub(i as u32);
            i += 1;
            if i >= N {
                self.state[0] = self.state[N - 1];
                i = 1;
            }
            k -= 1;
        }
        self.state[0] = 0x8000_0000;
    }

    fn next_state(&mut self) {
        fn twist(u: u32, v: u32) -> u32 {
            (((u & 0x8000_0000) | (v & 0x7fff_ffff)) >> 1) ^ (if v & 1 != 0 { 0x9908_b0df } else { 0 })
        }
        self.left = N as i32;
        self.next = 0;
        let s = &mut self.state;
        for p in 0..(N - M) {
            s[p] = s[p + M] ^ twist(s[p], s[p + 1]);
        }
        for p in (N - M)..(N - 1) {
            s[p] = s[p + M - N] ^ twist(s[p], s[p + 1]);
        }
        s[N - 1] = s[M - 1] ^ twist(s[N - 1], s[0]);
    }

    pub fn int32(&mut self) -> u32 {
        self.left -= 1;
        if self.left <= 0 {
            self.next_state();
        }
        let mut y = self.state[self.next];
        self.next += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c_5680;
        y ^= (y << 15) & 0xefc6_0000;
        y ^= y >> 18;
        y
    }

    /// a number in [0, 1], with 53 bits
    fn real_inclusive(&mut self) -> f64 {
        let a = self.int32();
        let b = self.int32();
        let m: u128 = (1u128 << 53) | 1;
        let x: u128 = ((a as u128) << 32) | b as u128;
        let r = ((x.wrapping_mul(m)) >> 64) as u64 as f64;
        r * (1.0 / 9007199254740992.0)
    }

    /// rng.rand(lo..hi) on floats
    pub fn rand_range(&mut self, lo: f64, hi: f64) -> f64 {
        let max = hi - lo;
        if max > 0.0 {
            let r = self.real_inclusive();
            r * max + lo
        } else {
            0.0 + lo
        }
    }
}
