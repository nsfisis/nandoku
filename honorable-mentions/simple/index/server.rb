# 穴の空いた METADATA を規則として読む index サーバ。server.py と同じ言語、同じ .metadata、同じ wheel。
# 使い方:  ruby server.rb PORT RULES.metadata [REQ.log]
# gem は使わない。HTTP は TCPServer の上に手で書き、wheel(zip)も手で組む。
require "socket"
require "zlib"
require "digest"
require "base64"

PORT  = Integer(ARGV[0])
RULES = File.read(ARGV[1])
LOG   = ARGV[2] && File.open(ARGV[2], "w")
SCRIPT = <<~'SH'   # Script: が作るコマンド。Python ではなく sh
#!/bin/sh
# 出力: インストール済みパッケージの METADATA から Print: を名前順に拾う。それだけ。
for d in $(ls -d "$(dirname "$0")"/../lib/python*/site-packages/*.dist-info | sort); do
  sed -n 's/^Print: //p' "$d/METADATA"
done
SH

def norm(n) n.gsub(/[-_.]+/, "-").downcase end

# ---- 規則 -------------------------------------------------------------
STANZAS = RULES.lines.reject { |l| l.start_with?("#") }.join
  .strip.split(/\n\s*\n/).map { |st|
    st.lines.reject { |l| l.strip.empty? }.map { |l| k, v = l.split(":", 2); [k.strip, v.strip] }
  }
HOLE = /(\{\w+(?::[\d.]+)?\})/

def pattern(p, name: true)
  Regexp.new(p.split(HOLE).map { |s|
    s.start_with?("{") ? "(?<#{s[1..-2].split(":")[0]}>.*?)" : Regexp.escape(name ? norm(s) : s)
  }.join + "\\z")
end
def fill(t, env) t.gsub(/\{([^}]*)\}/) { env[$1.split(":")[0]] } end
def versions(vpat)
  m = vpat.match(/\{(\w+):(\d+)\.\.(\d+)\}/)
  return [vpat] unless m
  (m[2].to_i..m[3].to_i).flat_map { |i| versions(vpat.sub(m[0], i.to_s)) }
end

# ---- デフォルトパッケージ(表。計算はここにしか無い) -----------------------
def builtin(name)
  if (m = name.match(/\A(add|sub)-eq-(\d+)-(\d+)-(\d+)\z/))
    a, b, c = m[2..4].map(&:to_i)
    return (m[1] == "add" ? a + b : a - b) == c ? [["Name", name]] : nil
  end
  m = name.match(/\A(add|sub)-(\d+)-(\d+)(?:-then-(.+))?\z/)
  return nil unless m
  r = m[1] == "add" ? m[2].to_i + m[3].to_i : m[2].to_i - m[3].to_i
  return nil if r < 0
  st = [["Name", name], ["Version", r.to_s]]
  st << ["Requires-Dist", "#{m[4]}_#{r}"] if m[4]
  st
end

def lookup(name, ver = nil)
  if (b = builtin(name))
    return (ver.nil? || ver == (b.to_h["Version"] || "1.0.0")) ? b : nil
  end
  best = nil
  STANZAS.each do |st|
    pat = st.to_h["Name"]
    next unless (m = pattern(pat).match(name))
    spec = pat.gsub(HOLE, "").length
    best = [spec, st, m.named_captures] if best.nil? || spec > best[0]
  end
  return nil unless best
  _, st, env = best
  return st if ver.nil?
  m = pattern(st.to_h["Version"] || "1.0.0", name: false).match(ver)
  return nil unless m
  env = env.merge(m.named_captures)
  st.map { |k, v| [k, fill(v, env)] }
end

# ---- wheel = zip。圧縮なし、時刻は 1980-01-01 に固定(同じ名前・同じ版は同じバイト列) ----
def zip(files)
  local, central, off = +"".b, +"".b, 0
  files.each do |path, body|
    body = body.b; crc = Zlib.crc32(body)
    head = [20, 0, 0, 0, 0x21, crc, body.size, body.size, path.bytesize, 0].pack("vvvvvVVVvv")
    local   << "PK\x03\x04".b << head << path << body
    central << "PK\x01\x02".b << [20 | (3 << 8), 20, 0, 0, 0, 0x21, crc, body.size, body.size,
                                   path.bytesize, 0, 0, 0, 0, (path.include?("/scripts/") ? 0o100755 : 0o100600) << 16, off].pack("vvvvvvVVVvvvvvVV") << path
    off += 30 + path.bytesize + body.size
  end
  local << central << "PK\x05\x06".b << [0, 0, files.size, files.size, central.size, off, 0].pack("vvvvVVv")
end

def wheel(name, fields)
  ver = fields.to_h["Version"] || "1.0.0"
  meta = ["Metadata-Version: 2.1", "Name: #{name}", "Version: #{ver}"] +
         fields.reject { |k, _| %w[Name Version Script].include?(k) }.map { |k, v| "#{k}: #{v}" }
  scripts = fields.select { |k, _| k == "Script" }.map(&:last)
  base = "#{name.tr("-", "_")}-#{ver}"; d = "#{base}.dist-info"
  files = scripts.map { |sc| ["#{base}.data/scripts/#{sc}", SCRIPT] }
  files << ["#{d}/METADATA", meta.join("\n") + "\n\n"]
  files << ["#{d}/WHEEL", "Wheel-Version: 1.0\nGenerator: x\nRoot-Is-Purelib: true\nTag: py3-none-any\n"]
  record = files.map { |pth, b| "#{pth},sha256=#{Base64.urlsafe_encode64(Digest::SHA256.digest(b)).delete("=")},#{b.bytesize}\n" }.join + "#{d}/RECORD,,\n"
  zip(files + [["#{d}/RECORD", record]])
end

# ---- HTTP(GET と HEAD だけ) ------------------------------------------------
def respond(path)
  if (m = path.match(%r{\Asimple/([^/]+)/?\z}))
    name = norm(m[1])
    if LOG then LOG.puts(name); LOG.flush end
    f = lookup(name)
    return nil unless f
    vers = versions(f.to_h["Version"] || "1.0.0")
    fn = name.tr("-", "_")
    links = vers.map { |v| %(<a href="/f/#{fn}-#{v}-py3-none-any.whl">#{fn}-#{v}-py3-none-any.whl</a>) }.join
    ["text/html", "<!DOCTYPE html><html><body>#{links}</body></html>"]
  elsif path.start_with?("f/") && path.end_with?("-py3-none-any.whl")
    fn, ver = path[2...-"-py3-none-any.whl".size].split(/-(?=[^-]*\z)/, 2)
    name = fn.tr("_", "-")
    f = lookup(name, ver)
    return nil unless f
    ["application/octet-stream", wheel(name, f)]
  end
end

server = TCPServer.new("127.0.0.1", PORT)
loop do
  Thread.start(server.accept) do |c|
    begin
      while (line = c.gets)
        method, target, = line.split(" ")
        break unless method
        nil while (h = c.gets) && h != "\r\n" && h != "\n"     # ヘッダは読み捨てる
        ct, body = respond(target.to_s.sub(%r{\A/}, "").sub(/\?.*\z/, ""))
        if body
          c.write "HTTP/1.1 200 OK\r\nContent-Type: #{ct}\r\nContent-Length: #{body.bytesize}\r\nConnection: close\r\n\r\n"
          c.write body unless method == "HEAD"
        else
          c.write "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        end
        break
      end
    rescue IOError, Errno::EPIPE, Errno::ECONNRESET
    ensure
      c.close
    end
  end
end
