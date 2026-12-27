# Drive the actual map13 client with a silent RGSS audio sink.
require_relative "../genesis/native_audio"
require_relative "../genesis/context_client"
module Audio
  def self.bgm_play(*args); end
  def self.bgm_stop; end
  def self.se_play(*args); end
end
client = ImagoContextClient.new(ARGV.fetch(0), *([true]*12))
STDOUT.sync = true
STDIN.each_line do |line|
  verb, target = line.split
  client.cancel unless verb == "choose"
  sent = case verb
         when "sync" then client.sync_map
         when "pulse" then client.pulse
         when "move" then client.move_map(target)
         when "menu", "look" then client.start(verb, target)
         when "choose" then client.choose(client.commands.index { |v| v.first == target })
         end
  raise "unavailable #{verb}" unless sent
  300.times do
    sleep 0.01
    client.poll
    break unless client.state == "waiting"
  end
  puts [client.state, client.revision, client.commands.map(&:first),
        client.message.tr("\n", " ")].join(" ")
end
