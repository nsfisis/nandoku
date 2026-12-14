# Third party notices

The reference implementation imports the external `z3-solver` package, pinned to 5.1.0.0 in `requirements.txt`. The installed distribution declares `MIT License` in its package metadata and identifies https://github.com/Z3Prover/z3 as its home page. Z3 is copyright Microsoft Corporation. Z3's source and native library are not vendored in this archive; installation obtains the dependency separately.

Upstream project and licensing information:

- https://github.com/Z3Prover/z3
- https://github.com/Z3Prover/z3/blob/master/LICENSE.txt

Python and Ubuntu are execution environments installed separately; they are not included in this archive. The Dockerfile refers to the external Ubuntu 24.04 image and installs Python and Z3 at build time.
