# Runs instructions on one machine and parses target operations. Used by optimizer.rb.
#
# An operation is instruction names joined with + (e.g. ONE+ONE+SUB); "-" is empty.
# Pseudo-instructions ADD and NEG, and integers (push it) are also allowed.

require_relative "_magi"

module Search
  include Magi

  # Run one instruction on one machine. st = [stack, input position]
  def self.apply(op, st)
    s = st[0].dup
    cur = st[1]
    pop = -> { s.empty? ? 0 : s.pop }
    case op
    when ONE then s.push(1)
    when DUP
      c = pop.call
      s.push(c, c)
    when ROT then Magi.rot(s, pop.call)
    when POP then pop.call
    when IN
      s.push(1000 + cur)  # marks the i-th input byte
      cur += 1
    when JZ
      pop.call
      pop.call
    when SUB
      c = pop.call
      b = pop.call
      s.push(b - c)
    # pseudo-instructions for writing targets (never used as moves)
    when "ADD"
      c = pop.call
      b = pop.call
      s.push(b + c)
    when "NEG" then s.push(-pop.call)
    when Array then s.push(op[1])  # ["PUSH", n]
    end
    [s, cur]
  end

  def self.run_ops(ops, st)
    ops.each { |op| st = apply(op, st) }
    st
  end

  def self.samples(n, rng, maxdepth: 7, lo: -9, hi: 9)
    out = [[[], 0]]
    (1..maxdepth).each { |d| out << [Array.new(d) { rng.rand(lo..hi) }, 0] }
    out << [Array.new(rng.rand(0..maxdepth)) { rng.rand(lo..hi) }, 0] while out.size < n
    out
  end

  # Parse instruction names, pseudo-instructions and integers joined with +
  def self.parse_ops(s)
    return [] if s == "-"
    s.split("+").map do |x|
      if x =~ /\A-?\d+\z/ then ["PUSH", x.to_i]
      elsif %w[ADD NEG].include?(x.upcase) then x.upcase
      else NAMES.index(x.upcase) or abort "optimizer: unknown op #{x}"
      end
    end
  end
end
