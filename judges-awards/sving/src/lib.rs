// Sving -- the source code is one pen stroke; the shape of the stroke
// is the program.
//
//   ops.rs     the instruction table
//   path.rs    SVG path parsing / emitting
//   decode.rs  geometry; the trail of the pen, from a curve
//   raster.rs  the trail of the pen, from a picture (PNG)
//   read.rs    reading a trail
//   vm.rs      the machine
//   render.rs  listings, ASCII art, SVG
//   draw.rs    the pen
//   exact.rs   sums, sorting, number formatting and random numbers, done in
//              one fixed way
// (The geometry is written out expression for expression, as it was worked
// out on paper; where clippy would have it written another way, it stays.)
#![allow(
    clippy::needless_range_loop,
    clippy::manual_range_contains,
    clippy::neg_cmp_op_on_partial_ord,
    clippy::nonminimal_bool,
    clippy::int_plus_one,
    clippy::manual_div_ceil,
    clippy::type_complexity,
    clippy::needless_late_init,
    clippy::manual_clamp,
    clippy::redundant_closure,
    clippy::approx_constant,
    clippy::too_many_arguments
)]

pub mod decode;
pub mod draw;
pub mod ops;
pub mod path;
pub mod raster;
pub mod exact;
pub mod read;
pub mod render;
pub mod vm;
