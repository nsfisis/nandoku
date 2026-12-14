# Assembler.
#
# Usage: ruby asm.rb [--chunk N] SOURCE.masm > PROGRAM.magi
#
#   --chunk N    number of instructions the scheduler searches at once
#                (default 6; larger gives shorter code but is slower)
#
# Expands the source so that the three stacks always stay the same, and prints it in
# the standard notation. The assembly language is described in remarks.markdown.

require_relative "_magi"
require_relative "_scheduler"

# Builtin macros. The constants are the shortest ones found by optimizer.rb
BUILTIN = {
  "0" => "ONE ONE SUB",
  "-1" => "ONE ONE SUB ONE SUB",
  "2" => "ONE ONE ONE SUB ONE SUB SUB",
  "-2" => "ONE ONE SUB ONE SUB ONE SUB",
  "SWAP" => "2 ROT",
  "NEG" => "0 -2 ROT SUB",                       # [x] -> [0 x] -> [-x]
  "ADD" => "NEG SUB",
  # [... n] -> push a copy of the element at depth n (the top is depth 1)
  "PICK" => "DUP -1 SUB ROT DUP 3 ROT NEG 1 SUB ROT",
  # [... v n] -> replace the element at depth n with v
  "POKE" => "DUP -2 SUB ROT POP NEG ROT",
}.freeze

# Shortest sequences to push constants: shortest paths (Dijkstra) in the graph whose
# vertices are integers and whose edges are the moves below
#
#   x -> x-1      ONE SUB                              (2)
#   x -> x+k      DUP DUP SUB (ONE SUB)*k SUB          (2k+4)   push 0, subtract 1 k times, then subtract it
#   x -> 2x       DUP 0 -2 ROT SUB SUB                 (14)
#   x -> 2x+1     DUP 0 -2 ROT SUB ONE SUB SUB         (15)
#   x -> 2x-1     DUP 0 -2 ROT SUB SUB ONE SUB         (16)
#
# Starting points are 1 (ONE) and 0 (ONE ONE SUB)
module Constants
  RANGE = 2048
  STEP_UP = 48   # max k of x+k (doubling is cheaper beyond it)

  def self.table
    @table ||= begin
      dist = { 1 => [1, nil, %w[ONE]], 0 => [3, nil, %w[ONE ONE SUB]] }
      buckets = Hash.new { |h, k| h[k] = [] }   # vertices by cost (edge costs are small integers)
      buckets[1] << 1
      buckets[3] << 0
      done = {}
      cost = 0
      until buckets.empty?
        cost += 1 until buckets.key?(cost)
        xs = buckets.delete(cost)
        xs.each do |x|
          next if done[x] || dist[x][0] != cost
          done[x] = true
          relax = lambda do |y, c, ops|
            return if y.abs > RANGE * 2
            return if dist[y] && dist[y][0] <= cost + c
            dist[y] = [cost + c, x, ops]
            buckets[cost + c] << y
          end
          relax.call(x - 1, 2, %w[ONE SUB])
          (1..STEP_UP).each { |k| relax.call(x + k, 2 * k + 4, %w[DUP DUP SUB] + %w[ONE SUB] * k + %w[SUB]) }
          relax.call(2 * x, 14, %w[DUP 0 -2 ROT SUB SUB])
          relax.call(2 * x + 1, 15, %w[DUP 0 -2 ROT SUB ONE SUB SUB])
          relax.call(2 * x - 1, 16, %w[DUP 0 -2 ROT SUB SUB ONE SUB])
        end
      end
      dist
    end
  end

  # Instruction names to push n
  def self.ops(n)
    t = table
    raise "no way to push #{n}" unless t[n]
    path = []
    x = n
    while x
      path.unshift(t[x][2])
      x = t[x][1]
    end
    path.flatten
  end

  def self.cost(n)
    table[n][0]
  end
end

class Assembler
  include Magi
  def initialize(chunk: nil)
    @macros = BUILTIN.transform_values(&:split)
    @nlabel = 0
    Scheduler.chunk = chunk if chunk
  end

  # Instruction codes to push n.
  #
  # Small |n| uses the shortest combination of moves found by Dijkstra (see Constants).
  # Large |n| is halved until it is in range, then doubled back (x - (-x)) per binary digit
  def push(n)
    return expand([n.to_s]) if @macros.key?(n.to_s)
    return expand(Constants.ops(n)) if n.abs <= Constants::RANGE
    double = "DUP 0 -2 ROT SUB"
    if n.even?
      push(n / 2) + expand((double + " SUB").split)                      # 2x = x - (-x)
    elsif n > 0
      push((n - 1) / 2) + expand((double + " ONE SUB SUB").split)        # 2x+1 = x - (-x-1)
    else
      push((n + 1) / 2) + expand((double + " SUB ONE SUB").split)        # 2x-1 = (x - (-x)) - 1
    end
  end

  # Instructions (without branches and labels) to instruction codes
  def expand(toks, depth = 0)
    raise "macro recursion too deep" if depth > 50
    out = []
    i = 0
    while i < toks.size
      tok = toks[i]
      key = tok.upcase
      nxt = toks[i + 1]&.upcase
      if tok =~ /\A-?\d+\z/ && nxt == "ADD" && tok.to_i < 0 && -tok.to_i * 2 < Constants.cost(tok.to_i) + 1
        out.concat(expand(%w[ONE SUB] * -tok.to_i))        # repeating ONE SUB is cheaper for small n
        i += 1
      elsif tok =~ /\A\d+\z/ && nxt == "SUB" && tok.to_i * 2 < Constants.cost(tok.to_i) + 1
        out.concat(expand(%w[ONE SUB] * tok.to_i))
        i += 1
      elsif tok =~ /\A-?\d+\z/ && nxt == "ADD"
        out.concat(push(-tok.to_i), expand(%w[SUB]))      # n ADD -> (-n) SUB
        i += 1
      elsif tok =~ /\A\d+\z/ && tok.to_i >= 1 && nxt == "PICK"
        k = tok.to_i                                      # cheaper sequence for constant depth
        out.concat(expand(k == 1 ? %w[DUP] : %W[#{k} ROT DUP #{-(k + 1)} ROT]))
        i += 1
      elsif tok =~ /\A\d+\z/ && tok.to_i >= 1 && nxt == "POKE"
        k = tok.to_i                                      # [.. x_k .. x_1 v] -> replace x_k with v
        out.concat(expand(k == 1 ? %w[2 ROT POP] : %W[#{k + 1} ROT POP #{-k} ROT]))
        i += 1
      elsif NAMES.include?(key) && key != "JZ"
        out << NAMES.index(key)
      elsif (body = @macros[tok] || @macros[key])
        out.concat(expand(body, depth + 1))
      elsif tok =~ /\A-?\d+\z/
        out.concat(push(tok.to_i))
      else
        raise "unknown instruction: #{tok}"
      end
      i += 1
    end
    out
  end

  # Expand macros (which may contain branches and labels) textually, renaming @name per expansion
  def expand_text(toks, depth = 0)
    raise "macro recursion too deep" if depth > 50
    toks.flat_map do |tok|
      body = @macros[tok] || @macros[tok.upcase]
      if body && body.any? { |t| t.start_with?("@") || t.end_with?(":") || %w[JZ JNZ JMP].include?(t.upcase) }
        @nlabel += 1
        n = @nlabel
        expand_text(body.map { |t| t.gsub(/@(\w+)/) { "#{$1}$#{n}" } }, depth + 1)
      else
        [tok]
      end
    end
  end

  # Split into items of [instructions / branch, target], taking macro definitions.
  # A run of instructions in a line between branches and labels is one item
  def parse(text)
    items = []
    text.each_line do |line|
      code = line.split("#", 2)[0].split
      if code[0] == "macro"
        raise "bad macro definition: #{line}" if code.size < 3
        @macros[code[1]] = code[2..]
        next
      end
      code = expand_text(code)
      plain = []
      flush = lambda do
        unless plain.empty?
          items << [plain.join(" "), nil]
          plain = []
        end
      end
      until code.empty?
        tok = code.shift
        op = tok.upcase
        if %w[JZ JNZ JMP].include?(op)
          flush.call
          raise "#{tok} needs a label" if code.empty?
          arg = code.shift
          case op
          when "JZ" then items << ["JZ", arg]
          when "JMP" then items << ["0", nil] << ["JZ", arg]
          else
            # JNZ name = JZ skip; JMP name; skip:
            @nlabel += 1
            skip = ".jnz#{@nlabel}"
            items << ["JZ", skip] << ["0", nil] << ["JZ", arg] << ["#{skip}:", nil]
          end
        elsif tok.end_with?(":")
          flush.call
          items << [tok, nil]
        else
          plain << tok
        end
      end
      flush.call
    end
    items
  end

  # Push the distance dist, let CASPER alone drop the condition and the distance,
  # then JZ on the other two machines
  def branch(dist)
    Scheduler.segment(push(dist), casper_extra: [POP, POP]) + [[JZ, JZ]]
  end

  # Returns the steps of the whole program
  def assemble(text)
    items = parse(text)
    labels = items.select { |tok, _| tok.end_with?(":") }.to_h { |tok, _| [tok[0...-1], 0] }
    code_of = {}
    width = {}
    # The code pushing a distance varies in length with the distance, so repeat until
    # the addresses settle. Branch lengths change freely in the first few rounds; after
    # that they never shrink and the rest is padded with no-ops (monotone, so it stops)
    1000.times do |rounds|
      steps = []
      addr = 0
      new = labels.dup
      items.each_with_index do |(tok, arg), i|
        if tok.end_with?(":")
          new[tok[0...-1]] = addr
          next
        end
        if arg
          raise "unknown label: #{arg}" unless labels.key?(arg)
          w = rounds >= 3 ? width[i] : branch(labels[arg] - addr).size
          code = nil
          loop do
            # JZ is the last step of a branch; the distance is relative to it
            code = branch(labels[arg] - (addr + w - 1))
            break if code.size == w
            if code.size < w && (pad = Scheduler.nop(w - code.size))
              code = code[0...-1] + pad + code[-1..]
              break
            end
            w += 1
          end
          width[i] = w
        else
          code = (code_of[tok] ||= Scheduler.unanimous(expand(tok.split)))
        end
        steps.concat(code)
        addr += code.size
      end
      return steps if new == labels
      labels = new
    end
    raise "addresses did not converge"
  end
end

chunk = nil
usage = "usage: ruby asm.rb [--chunk N] SOURCE.masm > PROGRAM.magi"
while ARGV.first&.start_with?("-")
  case ARGV.shift
  when "--chunk" then chunk = ARGV.shift.to_i
  else
    $stderr.puts usage
    exit 2
  end
end
if ARGV.size != 1
  $stderr.puts usage
  exit 2
end
print Magi.format(Assembler.new(chunk: chunk).assemble(File.read(ARGV[0])))
