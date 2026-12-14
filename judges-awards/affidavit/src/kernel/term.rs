//! CIC コア項(de Bruijn インデックス)。
//! 宇宙は `Sort(u32)`(0=Prop相当)。等式・データはすべて帰納型/定義で導入し、
//! コアには特別扱いを入れない(カーネルを小さく保つ)。

use std::rc::Rc;

pub type Name = String;

/// コア項。
#[derive(Clone, Debug)]
pub enum Term {
    /// de Bruijn 変数(0 = 最も内側の束縛)
    Var(usize),
    /// 宇宙 Sort(i):Sort(i+1)
    Sort(u32),
    /// 依存関数型 ∀(x:A).B。`Name` は表示用、変換判定では無視。
    Pi(Name, Rc<Term>, Rc<Term>),
    /// λ(x:A).t
    Lam(Name, Rc<Term>, Rc<Term>),
    /// 適用。3 つ目は自由変数の上界のキャッシュで、`Term::mk_app` だけが作れる。
    App(Rc<Term>, Rc<Term>, Fv),
    /// グローバル定数(定義/帰納型/コンストラクタ/再帰子)
    Const(Name),
}

use Term::*;

pub fn var(i: usize) -> Term {
    Var(i)
}
pub fn sort(u: u32) -> Term {
    Sort(u)
}
pub fn cst(s: &str) -> Term {
    Const(s.to_string())
}
pub fn pi(n: &str, a: Term, b: Term) -> Term {
    Pi(n.to_string(), Rc::new(a), Rc::new(b))
}
pub fn lam(n: &str, a: Term, b: Term) -> Term {
    Lam(n.to_string(), Rc::new(a), Rc::new(b))
}
pub fn app(f: Term, a: Term) -> Term {
    Term::mk_app(Rc::new(f), Rc::new(a))
}
/// 複数引数の適用 f a1 a2 ...
pub fn apps(f: Term, args: &[Term]) -> Term {
    args.iter().fold(f, |acc, a| app(acc, a.clone()))
}

/// App ノードの自由変数の上界。フィールドは非公開なので、このモジュールの外では
/// 値を作れない(= 偽の上界を持つ App は作れない)。
#[derive(Clone, Copy, Debug)]
pub struct Fv(usize);

impl Term {
    /// 適用ノードを作る(自由変数の上界をキャッシュする)。
    pub fn mk_app(f: Rc<Term>, x: Rc<Term>) -> Term {
        let b = f.fv_bound().max(x.fv_bound());
        App(f, x, Fv(b))
    }

    /// 自由変数の上界: すべての自由変数 k について k < 返り値。閉じた項なら 0。
    /// App はキャッシュ済みなので O(1)、Pi/Lam は本体を辿る。
    pub fn fv_bound(&self) -> usize {
        match self {
            Var(k) => k + 1,
            Sort(_) | Const(_) => 0,
            Pi(_, a, b) | Lam(_, a, b) => a.fv_bound().max(b.fv_bound().saturating_sub(1)),
            App(_, _, b) => b.0,
        }
    }

    /// de Bruijn シフト: `cutoff` 以上の自由変数を `d` だけずらす。
    /// 自由変数がすべて cutoff 未満の部分項は変わらないので作り直さない(共有する)。
    pub fn shift(&self, d: isize, c: usize) -> Term {
        if d == 0 || self.fv_bound() <= c {
            return self.clone();
        }
        match self {
            Var(k) => {
                if *k >= c {
                    Var((*k as isize + d) as usize)
                } else {
                    Var(*k)
                }
            }
            Sort(u) => Sort(*u),
            Const(s) => Const(s.clone()),
            Pi(n, a, b) => Pi(n.clone(), Rc::new(a.shift(d, c)), Rc::new(b.shift(d, c + 1))),
            Lam(n, a, b) => Lam(n.clone(), Rc::new(a.shift(d, c)), Rc::new(b.shift(d, c + 1))),
            App(f, x, _) => Term::mk_app(Rc::new(f.shift(d, c)), Rc::new(x.shift(d, c))),
        }
    }

    /// 束縛を1つ外す代入: 変数 `j` を `s` で置換し、それより外の変数を1つ減らす。
    /// β 簡約 `(λ.body) arg` は `body.subst(0, arg)`。
    /// 自由変数がすべて j 未満の部分項は変わらないので作り直さない(共有する)。
    pub fn subst(&self, j: usize, s: &Term) -> Term {
        if self.fv_bound() <= j {
            return self.clone();
        }
        match self {
            Var(k) => {
                if *k == j {
                    s.shift(j as isize, 0)
                } else if *k > j {
                    Var(*k - 1)
                } else {
                    Var(*k)
                }
            }
            Sort(u) => Sort(*u),
            Const(c) => Const(c.clone()),
            Pi(n, a, b) => Pi(n.clone(), Rc::new(a.subst(j, s)), Rc::new(b.subst(j + 1, s))),
            Lam(n, a, b) => Lam(n.clone(), Rc::new(a.subst(j, s)), Rc::new(b.subst(j + 1, s))),
            App(f, x, _) => Term::mk_app(Rc::new(f.subst(j, s)), Rc::new(x.subst(j, s))),
        }
    }

    /// β: `(λ.self) arg`
    pub fn open(&self, arg: &Term) -> Term {
        self.subst(0, arg)
    }
}

/// スパイン分解: `f a1 a2 ...` を `(f, [a1,a2,...])` に。
pub fn spine(t: &Term) -> (Term, Vec<Term>) {
    let mut args = Vec::new();
    let mut cur = t.clone();
    while let App(f, a, _) = cur {
        args.push((*a).clone());
        cur = (*f).clone();
    }
    args.reverse();
    (cur, args)
}

/// 人間可読表示(de Bruijn のまま、デバッグ用)。
pub fn show(t: &Term) -> String {
    match t {
        Var(k) => format!("#{}", k),
        Sort(u) => format!("Sort{}", u),
        Const(s) => s.clone(),
        Pi(n, a, b) => format!("Π({}:{}).{}", n, show(a), show(b)),
        Lam(n, a, b) => format!("λ({}:{}).{}", n, show(a), show(b)),
        App(_, _, _) => {
            let (h, args) = spine(t);
            let mut s = format!("({}", show(&h));
            for a in &args {
                s.push(' ');
                s.push_str(&show(a));
            }
            s.push(')');
            s
        }
    }
}

#[cfg(test)]
mod tests {
    //! 自由変数の上界による共有(shift/subst の早期 return)が、素朴な実装と同じ結果になることの確認。
    use super::*;

    fn naive_shift(t: &Term, d: isize, c: usize) -> Term {
        match t {
            Var(k) => Var(if *k >= c { (*k as isize + d) as usize } else { *k }),
            Sort(u) => Sort(*u),
            Const(s) => Const(s.clone()),
            Pi(n, a, b) => Pi(n.clone(), Rc::new(naive_shift(a, d, c)), Rc::new(naive_shift(b, d, c + 1))),
            Lam(n, a, b) => Lam(n.clone(), Rc::new(naive_shift(a, d, c)), Rc::new(naive_shift(b, d, c + 1))),
            App(f, x, _) => Term::mk_app(Rc::new(naive_shift(f, d, c)), Rc::new(naive_shift(x, d, c))),
        }
    }

    fn naive_subst(t: &Term, j: usize, s: &Term) -> Term {
        match t {
            Var(k) if *k == j => naive_shift(s, j as isize, 0),
            Var(k) => Var(if *k > j { *k - 1 } else { *k }),
            Sort(u) => Sort(*u),
            Const(c) => Const(c.clone()),
            Pi(n, a, b) => Pi(n.clone(), Rc::new(naive_subst(a, j, s)), Rc::new(naive_subst(b, j + 1, s))),
            Lam(n, a, b) => Lam(n.clone(), Rc::new(naive_subst(a, j, s)), Rc::new(naive_subst(b, j + 1, s))),
            App(f, x, _) => Term::mk_app(Rc::new(naive_subst(f, j, s)), Rc::new(naive_subst(x, j, s))),
        }
    }

    /// 真の自由変数の上界(キャッシュを使わない)
    fn true_bound(t: &Term) -> usize {
        match t {
            Var(k) => k + 1,
            Sort(_) | Const(_) => 0,
            Pi(_, a, b) | Lam(_, a, b) => true_bound(a).max(true_bound(b).saturating_sub(1)),
            App(f, x, _) => true_bound(f).max(true_bound(x)),
        }
    }

    struct Rng(u64);
    impl Rng {
        fn next(&mut self, n: u64) -> u64 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.0 >> 33) % n
        }
    }

    fn gen(r: &mut Rng, depth: usize, size: u32) -> Term {
        if size == 0 {
            return match r.next(3) {
                0 => Var(r.next(depth as u64 + 3) as usize),
                1 => Const("c".into()),
                _ => Sort(0),
            };
        }
        match r.next(4) {
            0 => pi("x", gen(r, depth, size / 2), gen(r, depth + 1, size / 2)),
            1 => lam("x", gen(r, depth, size / 2), gen(r, depth + 1, size / 2)),
            _ => app(gen(r, depth, size / 2), gen(r, depth, size / 2)),
        }
    }

    #[test]
    fn sharing_agrees_with_naive_substitution() {
        let mut r = Rng(12345);
        for _ in 0..20000 {
            let t = gen(&mut r, 0, 16);
            let s = gen(&mut r, 0, 8);
            assert_eq!(t.fv_bound(), true_bound(&t), "cached bound of {}", show(&t));
            let j = r.next(4) as usize;
            assert_eq!(show(&t.subst(j, &s)), show(&naive_subst(&t, j, &s)), "subst {} {} {}", show(&t), j, show(&s));
            let d = r.next(5) as isize - 1;
            let c = r.next(4) as usize;
            if d >= 0 || t.fv_bound() == 0 || true_bound(&t) <= c {
                assert_eq!(show(&t.shift(d, c)), show(&naive_shift(&t, d, c)), "shift {} {} {}", show(&t), d, c);
            }
        }
    }
}
