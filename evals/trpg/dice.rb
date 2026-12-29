# 判定の書式を、本物の BCDice に読ませる。BCDice は同梱していない。
#   git clone https://github.com/bcdice/BCDice && cd BCDice && bundle install && bundle exec rake racc
#   python3 evals/trpg/dice.py | ruby -I BCDice/lib evals/trpg/dice.rb
require "bcdice"
require "bcdice/game_system"
require "json"

bad = 0
rows = JSON.parse($stdin.read)
rows.each do |id, line, want|
  result = BCDice.game_system_class(id)&.eval(line)
  ok = want == "読めない" ? result.nil? : result && (want == "成否" ? result.success? || result.failure? : true)
  bad += 1 unless ok
  puts "#{ok ? 'ok' : 'NG'}  #{id}  #{line}  #{result&.text&.tr("\n", ' ')}" if !ok || ARGV.include?("-v")
end
puts "#{rows.size}行のうち、食い違い #{bad}"
exit(bad.zero? ? 0 : 1)
