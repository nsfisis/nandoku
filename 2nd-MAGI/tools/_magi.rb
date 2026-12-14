# Common utility
module Magi
  NAMES = %w[OUT ONE DUP ROT POP IN JZ SUB].freeze
  OUT, ONE, DUP, ROT, POP, IN, JZ, SUB = 0, 1, 2, 3, 4, 5, 6, 7

  ALPHABET_M = ".+=@_,?-"
  ALPHABET_B = ";*&%^$!~"

  # Format MAGI program
  def self.format(program)
    text = program.map { |m, b| ALPHABET_M[m] + ALPHABET_B[b] }.join
    text.scan(/.{1,64}/).map { "#{it}\n" }.join
  end

  # Perform ROT
  def self.rot(s, n)
    d = s.size
    return if d == 0

    if n >= 0
      k = n.clamp(1, d)
      s.push(s.delete_at(d - k))
    else
      k = (-n).clamp(1, d)
      s.insert(d - k, s.pop)
    end
  end
end
