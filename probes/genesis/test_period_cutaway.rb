# Exercise the native viewport wrapper with the two actual stock contracts:
# the bitmap arguments are mandatory; legacy maps forward them unchanged.
class Game_Map
  attr_reader :display_x,:display_y,:map_id
  def initialize(name)
    @parallax_name=name;@display_x=1.25;@display_y=7.75;@map_id=name[-1].to_i
  end
  def parallax_ox(bitmap);[:original_x,bitmap];end
  def parallax_oy(bitmap);[:original_y,bitmap];end
end
class Game_Event
  def initialize(map,id);@map_id=map;@id=id;end
  def screen_x;100;end
  def screen_y;200;end
end
class Game_Player
  def screen_x;100;end
  def screen_y;200;end
  def screen_z;100;end
end
module ImagoApartment
  def self.period?;@period;end
  def self.resting?;@resting;end
  def self.lying?;@lying;end
  def self.seated?;@seated;end
  def self.seat;@period=true;@resting=true;@lying=false;@seated=true;end
  def self.state(period,resting,lying=false);@period=period;@resting=resting;@lying=lying;end
end
IMAGO_CAMERA_X = {1=>-80,2=>48,3=>208}
IMAGO_SEAT_OFFSET = [6,-24]
IMAGO_LYING_OFFSET = [16,-7]
IMAGO_FIXED_OFFSETS = {[2,3]=>[-4,8]}
require_relative "period_cutaway"
bitmap=Object.new
scene=Game_Map.new("ImagoCutaway3")
raise "period viewport x" unless scene.parallax_ox(bitmap)==40
raise "period viewport y" unless scene.parallax_oy(bitmap)==248
other=Game_Map.new("ExistingBackground")
raise "stock x delegation" unless other.parallax_ox(bitmap)==[:original_x,bitmap]
raise "stock y delegation" unless other.parallax_oy(bitmap)==[:original_y,bitmap]
$game_map=Game_Map.new("ImagoCutaway2")
e=Game_Event.new(2,3);raise "fixed anchor" unless [e.screen_x,e.screen_y]==[144,208]
e=Game_Event.new(2,4);raise "dynamic anchor" unless [e.screen_x,e.screen_y]==[148,200]
puts "Period viewport contracts passed"

p=Game_Player.new
ImagoApartment.state(true,false)
raise "standing collision anchor" unless [p.screen_x,p.screen_y]==[142,187]
ImagoApartment.state(true,true)
raise "resting anchor preserved" unless [p.screen_x,p.screen_y]==[148,200]
ImagoApartment.state(false,false)
$game_map=other
raise "legacy player anchor preserved" unless [p.screen_x,p.screen_y]==[100,200]
ImagoApartment.state(true,true,true)
$game_map=Game_Map.new("ImagoCutaway2")
raise "mattress-relative pose" unless [p.screen_x,p.screen_y,p.screen_z]==[164,193,101]
ImagoApartment.state(false,true,true)
$game_map=other
raise "legacy pose unchanged" unless [p.screen_x,p.screen_y,p.screen_z]==[100,200,100]
$game_map=Game_Map.new("ImagoCutaway2")
ImagoApartment.seat
raise "seated pose maps to seat centre above chair" unless [p.screen_x,p.screen_y,p.screen_z]==[154,176,101]
