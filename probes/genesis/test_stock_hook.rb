# API-contract test of original adapter with narrow VX Ace interface doubles.
# Never presented as stock engine execution.
require "tmpdir"
require "minitest/autorun"
module Input
  X=:x;Y=:y;B=:b;C=:c
  class << self
    attr_accessor :key,:dir4
    def trigger?(key);@key==key;end
  end
end
module SceneManager
  class << self
    attr_accessor :called
    def call(scene);@called=scene;end
  end
end
class Window_Base;end
class Window_Command < Window_Base;end
class Scene_MenuBase;end
class Scene_Map
  attr_accessor :changed
  def update_scene;end
  def update;end
  def scene_changing?;!!@changed;end
end
class Game_Player
  attr_accessor :x,:y,:direction,:allowed,:moved,:transfer
  def initialize;@x=6;@y=5;@direction=6;@allowed=true;@moved=0;end
  def move_by_input;raise "unexpected stock fallback";end
  def movable?;true;end
  def moving?;false;end
  def transfer?;!!@transfer;end
  def passable?(x,y,d);@allowed;end
  def set_direction(d);@direction=d;end
  def move_straight(d)
    @moved+=1
    @x=$game_map.round_x_with_direction(@x,d)
    @y=$game_map.round_y_with_direction(@y,d)
  end
  def moveto(x,y);@x=x;@y=y;end
  def reserve_transfer(*args);@transfer=args;end
end
class EventDouble
  attr_reader :id
  def initialize(id);@id=id;end
  def normal_priority?;true;end
end
class MapDouble
  attr_accessor :map_id,:need_refresh,:events
  def initialize;@map_id=1;@events=[];end
  def round_x_with_direction(x,d);x+({4=>-1,6=>1}[d]||0);end
  def round_y_with_direction(y,d);y+({8=>-1,2=>1}[d]||0);end
  def events_xy(x,y);@events;end
  def interpreter;self;end
  def running?;false;end
  def busy?;false;end
end
require_relative "context_client"
require_relative "stock_context"
require_relative "stock_map"
IMAGO_EVENTS={[1,1]=>"door.bedroom",[1,2]=>"book",[2,1]=>"door.bedroom"}
class StockHookTest < Minitest::Test
  def setup
    @dir=Dir.mktmpdir
    @runtime="1"*32
    File.write(File.join(@dir,"runtime"),@runtime+"\n")
    $game_player=Game_Player.new;$game_map=MapDouble.new
    $game_message=$game_map;$game_self_switches={}
    @client=ImagoContextClient.new(@dir)
    ImagoApartment.install(@client)
    respond(1,1,"map","MAP 1 6 5 0 0 1")
    ImagoApartment.update($game_player)
    assert_equal "idle",@client.state
  end
  def teardown
    require "fileutils";FileUtils.remove_entry(@dir)
    ImagoApartment.client=nil;ImagoContext.client=nil;Input.key=nil
  end
  def respond(seq,rev,kind,*lines)
    File.write(File.join(@dir,"response"),"IMAGOC1 #{@runtime} #{seq} #{rev} #{kind}\n"+lines.join("\n")+"\n")
  end
  def test_native_step_is_not_applied_before_receipt
    $game_player.allowed=false
    ImagoApartment.step($game_player,6)
    assert_equal 1,@client.sequence
    $game_player.allowed=true
    ImagoApartment.step($game_player,6)
    assert_equal "waiting",@client.state
    assert_equal [6,5,0],[$game_player.x,$game_player.y,$game_player.moved]
    ImagoApartment.step($game_player,6)
    assert_equal 2,@client.sequence
    respond(2,2,"map","MAP 1 7 5 0 0 1")
    ImagoApartment.update($game_player)
    assert_equal [7,5,1],[$game_player.x,$game_player.y,$game_player.moved]
    ImagoApartment.update($game_player)
    assert_equal 1,$game_player.moved
  end
  def test_facing_and_projection
    $game_map.events=[EventDouble.new(1)]
    Input.key=Input::X
    Scene_Map.new.update_scene
    assert_equal Scene_ImagoContext,SceneManager.called
    assert_equal "door.bedroom",ImagoContext.pending_target
    assert_equal "look",ImagoContext.pending_mode
    ImagoApartment.project([2,5,5,1,0,0])
    assert_equal [2,5,5,6],$game_player.transfer
    assert_equal true,$game_self_switches[[1,1,"A"]]
    assert_equal true,$game_self_switches[[1,2,"A"]]
  end
  def test_opt_in_aim_and_tile_menu_response
    # The old stock fixture retains its controls; load the new opt-in
    # module only for this test.
    Input.const_set(:Controller,Module.new)
    controller=Input::Controller
    controller.define_singleton_method(:raw_axes){[0.8,0.0]}
    controller.define_singleton_method(:pressex?){|k|false}
    load File.expand_path("aim_controls.rb",File.dirname(__FILE__))
    Input.dir4=6
    $game_player.direction=2
    $game_player.move_by_input
    assert_equal 6,$game_player.direction
    assert_equal [6,5,0],[$game_player.x,$game_player.y,$game_player.moved]
    assert_equal 1,@client.sequence
    Input.key=Input::Y
    Scene_Map.new.update_scene
    assert_equal "tilemenu",ImagoContext.pending_mode
    assert_equal "right.aim",ImagoContext.pending_target
    @client.start(ImagoContext.pending_mode,ImagoContext.pending_target)
    respond(2,1,"menu","426f6f6b","take 54616b65","TARGET book")
    @client.poll
    assert_equal "book",@client.target
    assert_equal [["take","Take"]],@client.commands
    @client.choose(0)
    assert_match(/ take book\n\z/,File.read(File.join(@dir,"request")))
    respond(3,2,"message","54616b656e","MAP 1 6 5 0 0 0")
    @client.poll;@client.cancel
    controller.define_singleton_method(:raw_axes){[0.0,0.0]}
    Input.key=Input::X
    Scene_Map.new.update_scene
    assert_equal "survey",ImagoContext.pending_mode
    assert_equal "ray0.here",ImagoContext.pending_target
    @client.start("survey","ray0.here")
    respond(4,2,"look","446f6f72","44697374616e6365","SEENM door.bedroom 2300")
    @client.poll
    assert_equal({:id=>"door.bedroom",:distance_mm=>2300,:revision=>2},@client.last_observation)
  ensure
    Object.send(:remove_const,:ImagoAim) if defined?(ImagoAim)
    Input.send(:remove_const,:Controller) if Input.const_defined?(:Controller)
    Input.dir4=0
  end
  def test_rejected_and_inconsistent_moves
    ImagoApartment.step($game_player,6)
    respond(2,1,"error","4e6f","MAP 1 6 5 0 0 1")
    ImagoApartment.update($game_player)
    assert_equal 0,$game_player.moved
    refute ImagoApartment.blocked
    ImagoApartment.step($game_player,6)
    respond(3,2,"map","MAP 1 8 5 0 0 1")
    ImagoApartment.update($game_player)
    assert ImagoApartment.blocked
    assert_equal 0,$game_player.moved
  end
end
