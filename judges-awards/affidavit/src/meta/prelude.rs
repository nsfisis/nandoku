//! システム提供の標準環境(prelude)。等式 Eq/refl/J と cong/trans、Nat と plus/times、
//! List(Nat 要素)と head。これらはすべてカーネルで型検査される。


use crate::kernel::check::check;
use crate::kernel::env::{Decl, Env};
use crate::kernel::inductive::{declare, install_equality, NCtorDecl, NIndDecl};
use crate::kernel::nterm::*;

pub(crate) fn def(env: &mut Env, name: &str, ty: NTerm, body: NTerm) {
    let tyt = ty.lower();
    let bt = body.lower();
    check(env, &mut Vec::new(), &bt, &tyt)
        .unwrap_or_else(|e| panic!("prelude def `{}` failed:\n{}", name, e));
    env.insert(name, Decl::Def { ty: tyt, body: bt });
}

/// Eq A x y
pub fn eqt(a: NTerm, x: NTerm, y: NTerm) -> NTerm {
    napps(nconst("Eq"), vec![a, x, y])
}
/// 自然数リテラル
pub fn nat(n: u64) -> NTerm {
    let mut t = nconst("O");
    for _ in 0..n {
        t = napp(nconst("S"), t);
    }
    t
}

/// 標準環境を構築する。
pub fn base_env() -> Env {
    let mut env = Env::new();
    install_equality(&mut env);

    // --- Nat ---
    declare(
        &mut env,
        &NIndDecl {
            name: "Nat".into(),
            sort: 0,
            ctors: vec![
                NCtorDecl {
                    name: "O".into(),
                    args: vec![],
                },
                NCtorDecl {
                    name: "S".into(),
                    args: vec![("n".into(), nconst("Nat"))],
                },
            ],
        },
    )
    .expect("Nat");

    // plus m n = Nat_rec (λ_.Nat) n (λk ih. S ih) m
    def(
        &mut env,
        "plus",
        npi("m", nconst("Nat"), npi("n", nconst("Nat"), nconst("Nat"))),
        nlam(
            "m",
            nconst("Nat"),
            nlam(
                "n",
                nconst("Nat"),
                napps(
                    nconst("Nat_rec"),
                    vec![
                        nlam("_", nconst("Nat"), nconst("Nat")),
                        nv("n"),
                        nlam(
                            "k",
                            nconst("Nat"),
                            nlam("ih", nconst("Nat"), napp(nconst("S"), nv("ih"))),
                        ),
                        nv("m"),
                    ],
                ),
            ),
        ),
    );

    // times m n = Nat_rec (λ_.Nat) O (λk ih. plus n ih) m  (= m*n)
    def(
        &mut env,
        "times",
        npi("m", nconst("Nat"), npi("n", nconst("Nat"), nconst("Nat"))),
        nlam(
            "m",
            nconst("Nat"),
            nlam(
                "n",
                nconst("Nat"),
                napps(
                    nconst("Nat_rec"),
                    vec![
                        nlam("_", nconst("Nat"), nconst("Nat")),
                        nconst("O"),
                        nlam(
                            "k",
                            nconst("Nat"),
                            nlam(
                                "ih",
                                nconst("Nat"),
                                napps(nconst("plus"), vec![nv("n"), nv("ih")]),
                            ),
                        ),
                        nv("m"),
                    ],
                ),
            ),
        ),
    );

    // --- 等式補題 ---
    // cong A B f a b e : Eq B (f a) (f b)
    def(
        &mut env,
        "cong",
        npi(
            "A",
            nsort(0),
            npi(
                "B",
                nsort(0),
                npi(
                    "f",
                    arr(nv("A"), nv("B")),
                    npi(
                        "a",
                        nv("A"),
                        npi(
                            "b",
                            nv("A"),
                            arr(
                                eqt(nv("A"), nv("a"), nv("b")),
                                eqt(nv("B"), napp(nv("f"), nv("a")), napp(nv("f"), nv("b"))),
                            ),
                        ),
                    ),
                ),
            ),
        ),
        nlam(
            "A",
            nsort(0),
            nlam(
                "B",
                nsort(0),
                nlam(
                    "f",
                    arr(nv("A"), nv("B")),
                    nlam(
                        "a",
                        nv("A"),
                        nlam(
                            "b",
                            nv("A"),
                            nlam(
                                "e",
                                eqt(nv("A"), nv("a"), nv("b")),
                                napps(
                                    nconst("J"),
                                    vec![
                                        nv("A"),
                                        nv("a"),
                                        nlam(
                                            "b2",
                                            nv("A"),
                                            nlam(
                                                "_",
                                                eqt(nv("A"), nv("a"), nv("b2")),
                                                eqt(
                                                    nv("B"),
                                                    napp(nv("f"), nv("a")),
                                                    napp(nv("f"), nv("b2")),
                                                ),
                                            ),
                                        ),
                                        napps(nconst("refl"), vec![nv("B"), napp(nv("f"), nv("a"))]),
                                        nv("b"),
                                        nv("e"),
                                    ],
                                ),
                            ),
                        ),
                    ),
                ),
            ),
        ),
    );

    // trans A a b c : Eq A a b → Eq A b c → Eq A a c
    def(
        &mut env,
        "trans",
        npi(
            "A",
            nsort(0),
            npi(
                "a",
                nv("A"),
                npi(
                    "b",
                    nv("A"),
                    npi(
                        "c",
                        nv("A"),
                        arr(
                            eqt(nv("A"), nv("a"), nv("b")),
                            arr(eqt(nv("A"), nv("b"), nv("c")), eqt(nv("A"), nv("a"), nv("c"))),
                        ),
                    ),
                ),
            ),
        ),
        nlam(
            "A",
            nsort(0),
            nlam(
                "a",
                nv("A"),
                nlam(
                    "b",
                    nv("A"),
                    nlam(
                        "c",
                        nv("A"),
                        nlam(
                            "e1",
                            eqt(nv("A"), nv("a"), nv("b")),
                            nlam(
                                "e2",
                                eqt(nv("A"), nv("b"), nv("c")),
                                napps(
                                    nconst("J"),
                                    vec![
                                        nv("A"),
                                        nv("b"),
                                        nlam(
                                            "c2",
                                            nv("A"),
                                            nlam(
                                                "_",
                                                eqt(nv("A"), nv("b"), nv("c2")),
                                                eqt(nv("A"), nv("a"), nv("c2")),
                                            ),
                                        ),
                                        nv("e1"),
                                        nv("c"),
                                        nv("e2"),
                                    ],
                                ),
                            ),
                        ),
                    ),
                ),
            ),
        ),
    );

    // --- List(Nat 要素) ---
    declare(
        &mut env,
        &NIndDecl {
            name: "List".into(),
            sort: 0,
            ctors: vec![
                NCtorDecl {
                    name: "nil".into(),
                    args: vec![],
                },
                NCtorDecl {
                    name: "cons".into(),
                    args: vec![
                        ("h".into(), nconst("Nat")),
                        ("t".into(), nconst("List")),
                    ],
                },
            ],
        },
    )
    .expect("List");

    // head l = List_rec (λ_.Nat) O (λx t ih. x) l
    def(
        &mut env,
        "head",
        npi("l", nconst("List"), nconst("Nat")),
        nlam(
            "l",
            nconst("List"),
            napps(
                nconst("List_rec"),
                vec![
                    nlam("_", nconst("List"), nconst("Nat")),
                    nconst("O"),
                    nlam(
                        "x",
                        nconst("Nat"),
                        nlam("t", nconst("List"), nlam("ih", nconst("Nat"), nv("x"))),
                    ),
                    nv("l"),
                ],
            ),
        ),
    );

    env
}

