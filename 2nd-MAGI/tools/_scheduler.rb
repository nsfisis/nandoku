# Scheduler: builds the steps that make the three machines run instruction sequences.
#
# In each step only two machines' instructions can be chosen; the third is their XOR.
# The shortest steps are found by BFS over the (progress, junk) of the three machines.
# In each step, each machine does one of:
#
# * run the next instruction of its sequence (advance)
# * a lone OUT (vetoed, so it does nothing)
# * push junk: ONE pushes 1. When the top is known to be 1 (a junk 1, or the
#   instruction just advanced was ONE), DUP also pushes 1
# * combine two junks with SUB (the result is -1, 0 or 1)
# * drop junk: POP, or ROT pops it (n ROT does nothing for n = -1, 0, 1), or
#   a lone JZ drops two (its branch proposal loses the vote)
#
# A machine holding junk cannot advance. Done when all three have finished their
# sequences and hold no junk. Each machine runs only its sequence and junk pushes and
# drops, so the final stack is the same as running the sequence as is.
#
# OUT (needs unanimity) and JZ (voted by two machines) are not part of the search;
# the caller places them after aligning the three machines.
#
# Long sequences are cut into chunks, and all three machines are given the same chunk
# and searched together.

require_relative "_magi"

module Scheduler
  include Magi

  MAX_JUNK = 2      # max junk one machine holds at once
  CHUNK_SINGLE = 6  # chunk length when searching for one machine

  @chunk = 6        # chunk length when searching for three machines (asm.rb --chunk)
  class << self
    attr_writer :chunk
  end

  MOVES = (0..7).flat_map { |m| (0..7).map { |b| [[m, b], [m, b, m ^ b]] } }
                .reject { |code, ops| code == [OUT, OUT] || ops.count(JZ) > 1 }.freeze

  # Candidates of [new position, junk] when one machine runs op
  def self.advance(op, i, junk, prog)
    out = []
    out << [i, junk] if op == OUT
    out << [i + 1, []] if junk.empty? && i < prog.size && op == prog[i]
    if junk.size < MAX_JUNK
      out << [i, junk + [1]] if op == ONE
      out << [i, junk + [1]] if op == DUP && (junk.last == 1 || (junk.empty? && i > 0 && prog[i - 1] == ONE))
    end
    out << [i, junk[0...-1]] if !junk.empty? && (op == POP || op == ROT)
    if junk.size >= 2
      out << [i, junk[0...-2] + [junk[-2] - junk[-1]]] if op == SUB && (junk[-2] - junk[-1]).abs <= 1
      out << [i, junk[0...-2]] if op == JZ
    end
    out
  end

  # Junk states (sequences of -1/0/1 of length <= 2), numbered
  JUNKS = [[]] + [-1, 0, 1].map { |x| [x] } + [-1, 0, 1].product([-1, 0, 1]).freeze
  JUNK_ID = JUNKS.each_with_index.to_h.freeze

  # Transition table of one machine: table[i][j][op] = [[i2, j2], ...]
  def self.table_for(prog)
    (0..prog.size).map do |i|
      JUNKS.map do |junk|
        (0..7).map { |op| advance(op, i, junk, prog).map { |i2, j2| [i2, JUNK_ID[j2]] } }
      end
    end
  end

  # Shortest steps for each machine k to finish progs[k].
  # A state is (position, junk id) of the three machines packed into an integer
  def self.search(progs)
    tables = progs.map { |prog| table_for(prog) }
    pack = ->(i0, j0, i1, j1, i2, j2) { (((((i0 << 4 | j0) << 4) | i1) << 4 | j1) << 4 | i2) << 4 | j2 }
    start = pack.call(0, 0, 0, 0, 0, 0)
    goal = pack.call(progs[0].size, 0, progs[1].size, 0, progs[2].size, 0)
    return [] if start == goal
    parent = { start => nil }
    queue = [start]
    head = 0
    while head < queue.size
      state = queue[head]
      head += 1
      j2 = state & 15; i2 = (state >> 4) & 15
      j1 = (state >> 8) & 15; i1 = (state >> 12) & 15
      j0 = (state >> 16) & 15; i0 = (state >> 20) & 15
      t0 = tables[0][i0][j0]
      t1 = tables[1][i1][j1]
      t2 = tables[2][i2][j2]
      MOVES.each do |code, ops|
        c0 = t0[ops[0]]
        next if c0.empty?
        c1 = t1[ops[1]]
        next if c1.empty?
        c2 = t2[ops[2]]
        next if c2.empty?
        c0.each do |a|
          c1.each do |b|
            c2.each do |c|
              s2 = pack.call(a[0], a[1], b[0], b[1], c[0], c[1])
              next if parent.key?(s2)
              parent[s2] = [state, code]
              if s2 == goal
                path = []
                while parent[s2]
                  s2, code = parent[s2]
                  path << code
                end
                return path.reverse
              end
              queue << s2
            end
          end
        end
      end
    end
    raise ArgumentError, "cannot schedule #{progs.inspect}"
  end

  @cache = {}

  def self.search_cached(progs)
    @cache[progs] ||= search(progs)
  end

  # Steps to run prog on all three machines, then casper_extra on CASPER only.
  # prog must not contain OUT or JZ
  def self.segment(prog, casper_extra: [])
    raise ArgumentError, "OUT/JZ in segment" if prog.include?(OUT) || prog.include?(JZ)
    result = []
    prog.each_slice(@chunk) { |chunk| result.concat(search_cached([chunk, chunk, chunk])) }
    casper_extra.each_slice(CHUNK_SINGLE) { |chunk| result.concat(search_cached([[], [], chunk])) }
    result
  end

  # Steps to run prog on all three machines. OUT is placed in one step once they are aligned
  def self.unanimous(prog)
    result = []
    seg = []
    prog.each do |op|
      if op == OUT
        result.concat(segment(seg)) << [OUT, OUT]
        seg = []
      else
        seg << op
      end
    end
    result + segment(seg)
  end

  # Shortest no-op steps whose length has the given parity (excluding length 0)
  def self.shortest_nop(parity)
    start = [[], [], [], 0, false]
    parent = { start => nil }
    queue = [start]
    until queue.empty?
      state = queue.shift
      MOVES.each do |code, ops|
        cands = ops.each_with_index.map { |op, k| advance(op, 0, state[k], []) }
        next if cands.any?(&:empty?)
        cands[0].each do |a|
          cands[1].each do |b|
            cands[2].each do |c|
              s2 = [a[1], b[1], c[1], state[3] ^ 1, true]
              next if parent.key?(s2)
              parent[s2] = [state, code]
              if s2 == [[], [], [], parity, true]
                path = []
                while parent[s2]
                  s2, code = parent[s2]
                  path << code
                end
                return path.reverse
              end
              queue << s2
            end
          end
        end
      end
    end
  end

  NOP_EVEN = shortest_nop(0).freeze
  NOP_ODD = shortest_nop(1).freeze

  # No-op steps of length n, or nil if impossible
  def self.nop(n)
    if n.even?
      n % NOP_EVEN.size == 0 ? NOP_EVEN * (n / NOP_EVEN.size) : nil
    elsif n < NOP_ODD.size
      nil
    else
      NOP_ODD + nop(n - NOP_ODD.size)
    end
  end
end
