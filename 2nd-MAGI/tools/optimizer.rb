# Superoptimizer: finds the shortest instruction sequence for one machine by brute force.
#
# Usage: ruby optimizer.rb [-n MAXLEN] OPS
#
# OPS is instruction names, pseudo-instructions ADD and NEG, and integers (push it),
# joined with + (e.g. ONE+ONE+SUB).
# Only ONE DUP ROT POP SUB are used. The builtin macros of asm.rb were found with this.
#
#   ruby optimizer.rb 2        # shortest sequence to push 2
#   ruby optimizer.rb NEG      # shortest sequence to negate the top

require_relative "_magi"
require_relative "_search"

include Magi

OPS = [ONE, DUP, ROT, POP, SUB].freeze

def search(target, maxlen, nsamples: 40, seed: 1)
  base = Search.samples(nsamples, Random.new(seed), maxdepth: 8)
  goal = base.map { |st| Search.run_ops(target, st) }
  return [] if base == goal
  frontier = { base => [] }
  seen = { base => true }
  maxlen.times do
    nxt = {}
    frontier.each do |state, path|
      OPS.each do |op|
        s2 = state.map { |st| Search.apply(op, st) }
        return path + [op] if s2 == goal
        next if seen[s2] || s2.any? { |st| st[0].size > 14 }
        seen[s2] = true
        nxt[s2] = path + [op]
      end
    end
    frontier = nxt
  end
  nil
end

def verify(path, target, trials: 20000, seed: 2)
  Search.samples(trials, Random.new(seed), maxdepth: 12, lo: -30, hi: 30).all? do |st|
    Search.run_ops(path, st) == Search.run_ops(target, st)
  end
end

maxlen = 10
if ARGV[0] == "-n"
  ARGV.shift
  maxlen = ARGV.shift.to_i
end
if ARGV.size != 1
  $stderr.puts "usage: ruby optimizer.rb [-n MAXLEN] OPS"
  exit 2
end
target = Search.parse_ops(ARGV[0])
path = search(target, maxlen)
if path.nil?
  puts "not found"
  exit 1
end
puts path.map { |op| NAMES[op] }.join(" ") + (verify(path, target) ? "  OK" : "  FAILED VERIFICATION")
