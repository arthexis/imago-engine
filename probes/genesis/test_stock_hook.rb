# API-contract test of original adapter with narrow VX Ace interface doubles.
# Never presented as stock engine execution.
require "tmpdir"
require "minitest/autorun"
module Input
  X=:x;Y=:y;B=:b;C=:c
  class << self
    attr_accessor :key,:dir4
    def trigger?(key);Array(@key).include?(key);end
    def press?(key);Array(@key).include?(key);end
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
  attr_accessor :x,:y,:direction,:allowed,:moved,:transfer,:through,:graphic
  def initialize;@x=6;@y=5;@direction=6;@allowed=true;@moved=0;end
  def move_by_input;raise "unexpected stock fallback";end
  def movable?;true;end
  def moving?;false;end
  def transfer?;!!@transfer;end
  def passable?(x,y,d);@allowed;end
  def set_graphic(name,index);@graphic=name;end
  def character_name;@graphic || "";end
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
module Audio
  class << self
    attr_accessor :calls
    def bgm_play(*args);(@calls||=[])<<[:bgm,*args];end
    def bgm_stop;(@calls||=[])<<[:stop];end
    def se_play(*args);(@calls||=[])<<[:se,*args];end
  end
end
require_relative "native_audio"
require_relative "context_client"
require_relative "polar_controls"
require_relative "stock_context"
require_relative "stock_map"
IMAGO_EVENTS={[1,1]=>"door.bedroom",[1,2]=>"book",[2,1]=>"door.bedroom"}
IMAGO_WALK_PORTALS={[1,8,5,6]=>[2,5,5]}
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
    ImagoApartment.client=nil;ImagoContext.client=nil;Input.key=nil;Input.dir4=nil
  end
  def respond(seq,rev,kind,*lines)
    File.write(File.join(@dir,"response"),"IMAGOC1 #{@runtime} #{seq} #{rev} #{kind}\n"+lines.join("\n")+"\n")
  end
  def map13_player(mid,x,y)
    # Base/stance/book, load/seat, NPC, supplies, dispenser, period items.
    fields=[mid,x,y,1,0,1,0,1,7,5,0,0,3,6,6,8,4,540,0,0,0,0]
    "MAP "+(fields+[0]*20).join(" ")
  end
  def approach_bedroom_portal
    $game_map.events={}
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true,true,true,true)
    ImagoApartment.install(@client)
    respond(1,1,"map",map13_player(1,8,5),"AUDIO apartment none")
    ImagoApartment.update($game_player)
    $game_player.allowed=false
    ImagoApartment.step($game_player,6)
    assert_match(/move right/,File.read(File.join(@dir,"request")))
    assert_nil $game_player.transfer
  end
  def test_doorway_transfers_only_after_matching_receipt
    approach_bedroom_portal
    respond(2,2,"map",map13_player(2,5,5),"AUDIO apartment step")
    ImagoApartment.update($game_player)
    assert_equal [2,5,5,6],$game_player.transfer
    assert_equal 0,$game_player.moved
    refute ImagoApartment.blocked
  end
  def test_doorway_rejects_other_cross_map_receipt
    approach_bedroom_portal
    respond(2,2,"map",map13_player(3,5,5),"AUDIO apartment step")
    ImagoApartment.update($game_player)
    assert_nil $game_player.transfer
    assert ImagoApartment.blocked
  end
  def confirm_bedroom_transfer
    respond(2,2,"map",map13_player(2,5,5),"AUDIO apartment step")
    ImagoApartment.update($game_player)
  end
  def finish_bedroom_transfer
    $game_map.map_id=2
    $game_player.moveto(5,5)
    $game_player.transfer=nil
    $game_player.allowed=true
  end
  def direction_frame(d)
    Input.dir4=d
    $game_player.move_by_input
  end
  def test_portal_buffers_one_new_tap_across_transfer_and_in_flight_pulse
    approach_bedroom_portal
    ImagoApartment.sample_portal_input(0)
    confirm_bedroom_transfer
    # Transfer frames sample and release hardware without calling player movement.
    [6,0,8,0].each{|d|ImagoApartment.sample_portal_input(d)}
    assert_equal 2,@client.sequence
    finish_bedroom_transfer
    assert @client.pulse
    direction_frame(0)
    assert_equal 3,@client.sequence
    respond(3,3,"map",map13_player(2,5,5),"AUDIO apartment none")
    ImagoApartment.update($game_player)
    direction_frame(0)
    assert_match(/move right/,File.read(File.join(@dir,"request")))
    assert_equal 0,$game_player.moved
    respond(4,4,"map",map13_player(2,6,5),"AUDIO apartment step")
    ImagoApartment.update($game_player)
    direction_frame(0)
    assert_equal 4,@client.sequence
    assert_equal [6,5,1],[$game_player.x,$game_player.y,$game_player.moved]
  end
  def test_portal_does_not_buffer_original_held_direction
    approach_bedroom_portal
    confirm_bedroom_transfer
    direction_frame(6)
    direction_frame(0)
    finish_bedroom_transfer
    direction_frame(0)
    assert_equal 2,@client.sequence
  end
  def test_portal_discards_direction_when_context_input_arrives
    approach_bedroom_portal
    direction_frame(0)
    confirm_bedroom_transfer
    direction_frame(6)
    Input.key=ImagoControls::THREAD
    direction_frame(0)
    Input.key=nil
    finish_bedroom_transfer
    direction_frame(0)
    assert_equal 2,@client.sequence
  end
  def test_portal_discards_direction_when_transition_expires
    approach_bedroom_portal
    direction_frame(0)
    confirm_bedroom_transfer
    direction_frame(6)
    direction_frame(0)
    ImagoApartment::PORTAL_INPUT_FRAMES.times{ImagoApartment.update($game_player)}
    finish_bedroom_transfer
    direction_frame(0)
    assert_equal 2,@client.sequence
  end
  def test_map13_period_projection
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true,true,true,true)
    @client.sync_map
    assert_match(/sync map13/,File.read(File.join(@dir,"request")))
    respond(1,3,"map","MAP 2 8 5 0 0 1 0 1 7 5 0 0 1 7 6 8 4 540 0 0 0 0 0 0 0 2 8 6 2 8 7 2 7 6 0 2 8 6 0 0 0 0","AUDIO domestic none")
    @client.poll
    assert_equal 42,@client.map_state.size
    assert_equal [2,8,6,0,0,0,0],@client.map_state[35,7]
    @client.cancel;@client.start("menu","door.entrance")
    respond(2,3,"menu","446f6f72","visit_request 416e73776572","AUDIO domestic menu")
    @client.poll;assert @client.choose(0)
    assert_match(/visit_request door.entrance/,File.read(File.join(@dir,"request")))
    respond(3,3,"menu","57617465723f","visit_invite 436f6d6520696e","visit_fetch 4665746368","visit_refuse 4e6f","AUDIO domestic menu")
    @client.poll;assert @client.choose(1)
    assert_match(/visit_fetch door.entrance/,File.read(File.join(@dir,"request")))
  end
  def test_map12_memory_navigation
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true,true,true)
    @client.start("menu","inner")
    respond(1,3,"menu","496e6e6572","memories 4d656d6f72696573","AUDIO domestic menu")
    @client.poll;assert @client.choose(0)
    assert_match(/menu memories/,File.read(File.join(@dir,"request")))
    respond(2,3,"menu","4d656d6f72696573","memory:0 596f","memory:1 537461697273","AUDIO domestic menu")
    @client.poll;assert @client.memory_select(1,true)
    assert_match(/memory_peek memory.1/,File.read(File.join(@dir,"request")))
    respond(3,3,"look","537461697273","53746570732e","AUDIO domestic look")
    @client.poll;assert @client.return_memories
    respond(4,3,"menu","4d656d6f72696573","memory:0 596f","memory:1 537461697273","AUDIO domestic menu")
    @client.poll;assert @client.choose(1)
    assert_match(/memory_recall memory.1/,File.read(File.join(@dir,"request")))
  end
  def test_map11_refill_projection
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true,true)
    @client.sync_map
    assert_match(/sync map11/,File.read(File.join(@dir,"request")))
    respond(1,3,"map","MAP 3 6 5 0 0 1 0 1 7 5 0 0 3 6 6 8 4 1319 0 0 0 0 0 0 0 0 0 0 0 0 0 3 6 4 0","AUDIO transit none")
    @client.poll
    assert_equal 35,@client.map_state.size
    assert_equal [3,6,4,0],@client.map_state[31,4]
    @client.cancel
    assert @client.pulse
    assert_match(/pulse map11/,File.read(File.join(@dir,"request")))
  end
  def test_map10_supplies_projection
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true)
    @client.sync_map
    assert_match(/sync map10/,File.read(File.join(@dir,"request")))
    respond(1,3,"map","MAP 2 8 5 0 0 1 0 1 7 5 0 0 3 6 6 8 4 1319 2 7000 6500 0 0 0 0 2 8 6 2 8 7","AUDIO domestic none")
    @client.poll
    assert_equal 31,@client.map_state.size
    assert_equal [0,0,0,2,8,6,2,8,7],@client.map_state[22,9]
    @client.cancel
    assert @client.pulse
    assert_match(/pulse map10/,File.read(File.join(@dir,"request")))
  end
  def test_map9_live_projection
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true)
    @client.sync_map
    assert_match(/sync map9/,File.read(File.join(@dir,"request")))
    respond(1,2,"map","MAP 2 8 5 0 0 1 0 1 7 5 0 0 3 6 6 8 4 1319 2 7000 6500 0","AUDIO domestic none")
    @client.poll
    assert_equal 22,@client.map_state.size
    assert_equal [1319,2,7000,6500,0],@client.map_state[17,5]
    @client.cancel
    assert @client.pulse
    assert_match(/pulse map9/,File.read(File.join(@dir,"request")))
    respond(2,3,"map","MAP 2 8 5 0 0 1 0 1 7 5 0 0 3 6 6 8 4 1320 0 0 0 0","AUDIO domestic none")
    @client.poll
    assert_equal [1320,0,0,0,0],@client.map_state[17,5]
  end
  def test_map8_slide_protocol
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true)
    @client.sync_map
    assert_match(/sync map8/,File.read(File.join(@dir,"request")))
    respond(1,1,"map","MAP 2 8 5 0 0 1 0 1 7 5 0 0 3 6 6 8 4","AUDIO domestic none")
    @client.poll
    assert_equal 17,@client.map_state.size
    @client.cancel
    assert @client.slide_map("chair","up")
    assert_match(/slide chair:up/,File.read(File.join(@dir,"request")))
    respond(2,2,"map","MAP 2 8 4 0 0 1 0 1 7 5 0 0 3 6 6 8 3","AUDIO domestic step")
    @client.poll
    assert_equal [8,3],@client.map_state[15,2]
  end
  def test_map7_inventory_and_release
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true)
    ImagoApartment.install(@client)
    respond(1,1,"map","MAP 1 6 5 0 0 1 0 1 7 5 0 0 3 6 6","AUDIO restful none")
    @client.poll
    assert_equal 15,@client.map_state.size
    @client.cancel
    @client.start("menu","inner")
    respond(2,1,"menu","496e6e6572","inventory 496e76656e746f7279","AUDIO restful menu")
    @client.poll;assert @client.choose(0)
    assert_match(/menu inventory/,File.read(File.join(@dir,"request")))
    respond(3,1,"menu","496e76656e746f7279","item:book 426f6f6b","AUDIO restful menu")
    @client.poll;assert @client.choose(0)
    assert_match(/menu book/,File.read(File.join(@dir,"request")))
    respond(4,1,"menu","426f6f6b","drop_auto 44726f70","AUDIO restful menu")
    @client.poll;assert @client.choose(0)
    assert_match(/drop_auto book/,File.read(File.join(@dir,"request")))
    respond(5,2,"message","44726f707065642e","MAP 1 6 5 0 0 1 0 1 7 5 0 1 0 0 0","AUDIO restful place")
    @client.poll;@client.cancel
    assert @client.drop_hand
    assert_match(/drop_held self/,File.read(File.join(@dir,"request")))
  end
  def test_polarity_and_inner_navigation
    assert_equal Input::C,ImagoControls::DAGGER
    assert_equal Input::B,ImagoControls::CUP
    Input.key=Input::B
    Scene_Map.new.update_scene
    assert_equal "inner",ImagoContext.pending_target
    assert_equal "menu",ImagoContext.pending_mode
    @client=ImagoContextClient.new(@dir,true)
    @client.start("menu","inner")
    respond(1,1,"menu","496e6e6572","posture 506f7374757265","inventory 496e76656e746f7279")
    @client.poll
    assert_equal "menu",@client.state
    assert @client.choose(0)
    assert_match(/menu self/,File.read(File.join(@dir,"request")))
    refute @client.cancel
    Input.key=Input::C
    assert_equal :cancel,ImagoControls.decision
    Input.key=[Input::B,Input::C,Input::Y]
    assert_equal :cancel,ImagoControls.decision
    Input.key=[Input::B,Input::Y]
    assert_equal :expand,ImagoControls.decision
    assert_match(/Open this door/,ImagoControls.description("open"))
  end
  def test_dagger_stops_repeat_movement_until_neutral
    Input.dir4=6;Input.key=Input::C
    $game_player.move_by_input
    assert_equal 1,@client.sequence
    Input.key=nil
    $game_player.move_by_input
    assert_equal 1,@client.sequence
    Input.dir4=0;$game_player.move_by_input
    Input.dir4=6;$game_player.move_by_input
    assert_equal 2,@client.sequence
    assert_equal "waiting",@client.state
  end
  def test_overlay_sequential_thread_and_neutral
    @client=ImagoContextClient.new(@dir,true,true,true,true,true)
    @client.start("menu","neighbor.body")
    respond(1,1,"menu","4e65696768626f72","talk 54616c6b","AUDIO domestic menu")
    @client.poll;assert @client.choose(0)
    beat=["4e65696768626f72","537461697273206e69676874","WORDS 537461697273 6e69676874","AUDIO domestic talk"]
    respond(2,2,"dialogue",*beat)
    @client.poll
    assert_equal 0,@client.focus
    assert @client.focus_word(-1)
    assert_equal 2,@client.focus
    assert @client.focus_word(1)
    assert_equal 0,@client.focus
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_thread active\.0/,File.read(File.join(@dir,"request")))
    respond(3,2,"detail","537461697273","4120636c75652e","WORDS -","AUDIO domestic menu")
    @client.poll
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_next active/,File.read(File.join(@dir,"request")))
    respond(4,2,"dialogue",*beat)
    @client.poll
    assert @client.resumed_dialogue
    assert_equal 1,@client.focus
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_thread active\.1/,File.read(File.join(@dir,"request")))
    respond(5,2,"detail","4e69676874","4120636c75652e","WORDS -","AUDIO domestic menu")
    @client.poll
    assert @client.dialogue_action(:continue)
    respond(6,2,"dialogue",*beat)
    @client.poll
    assert_equal 2,@client.focus
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_next active/,File.read(File.join(@dir,"request")))
    respond(7,2,"dialogue","4e65696768626f72","4279652e","WORDS -","AUDIO domestic none")
    @client.poll
    assert_equal 0,@client.focus
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_next active/,File.read(File.join(@dir,"request")))
  end
  def test_multiple_dialogue_focus
    @client=ImagoContextClient.new(@dir,true,true,true,true)
    @client.start("menu","neighbor.body")
    respond(1,1,"menu","4e65696768626f72","talk 54616c6b","AUDIO domestic menu")
    @client.poll;assert @client.choose(0)
    respond(2,2,"dialogue","4e65696768626f72","537461697273206e69676874","WORDS 537461697273 6e69676874","AUDIO domestic talk")
    @client.poll
    assert_equal ["Stairs","night"],@client.words
    assert @client.focus_word(1)
    assert_equal 1,@client.focus
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_thread active\.1/,File.read(File.join(@dir,"request")))
  end
  def test_dialogue_nested_decisions
    @client=ImagoContextClient.new(@dir,true,true,true)
    @client.start("menu","neighbor.body")
    respond(1,1,"menu","4e65696768626f72","talk 54616c6b","AUDIO domestic menu")
    @client.poll;assert @client.choose(0)
    respond(2,2,"dialogue","4e65696768626f72","5374616972733f","WORD 537461697273","AUDIO domestic talk")
    @client.poll
    assert_equal "Stairs",@client.word
    assert @client.dialogue_action(:expand)
    assert_match(/dialogue_thread active/,File.read(File.join(@dir,"request")))
    respond(3,2,"detail","537461697273","4120636c75652e","AUDIO domestic menu")
    @client.poll;assert_equal "detail",@client.state
    refute @client.dialogue_action(:expand)
    assert @client.dialogue_action(:continue)
    assert_match(/dialogue_next active/,File.read(File.join(@dir,"request")))
    respond(4,2,"dialogue","4e65696768626f72","5374616972733f","WORD 537461697273","AUDIO domestic none")
    @client.poll;assert_equal "dialogue",@client.state
    assert @client.dialogue_action(:cancel)
    respond(5,2,"ended","446f6e652e","AUDIO domestic none")
    @client.poll;assert_equal "ended",@client.state
  end
  def test_audio_receipts_and_unchanged_music
    $game_map.events={}
    Audio.calls=[]
    @client=ImagoContextClient.new(@dir,true,true)
    ImagoApartment.install(@client)
    assert_match(/sync map3/,File.read(File.join(@dir,"request")))
    respond(1,1,"map","MAP 1 6 5 0 0 1 0 1 7 5 0","AUDIO restful none")
    ImagoApartment.update($game_player)
    assert_equal [[:bgm,"Audio/BGM/Imago_restful",48,100]],Audio.calls
    ImagoApartment.step($game_player,6)
    respond(2,2,"map","MAP 1 7 5 0 0 1 0 1 7 5 0","AUDIO restful step")
    ImagoApartment.update($game_player)
    ImagoApartment.update($game_player)
    assert_equal 2,Audio.calls.size
    assert_equal [:se,"Audio/SE/Imago_step",28,100],Audio.calls.last
    assert ImagoAudio.apply("domestic","transition")
    assert_equal [:bgm,"Audio/BGM/Imago_domestic",48,100],Audio.calls[-2]
    refute ImagoAudio.apply("../bad","step")
    Audio.calls=[]
    assert ImagoAudio.apply("apartment","transition")
    assert ImagoAudio.apply("apartment","step")
    assert ImagoAudio.apply("apartment","knock")
    assert_equal [[:bgm,"Audio/BGM/Imago_apartment",48,100]],Audio.calls.select{|c|c[0]==:bgm}
    assert ImagoAudio.apply("transit","transition")
    assert_equal [:bgm,"Audio/BGM/Imago_transit",48,100],Audio.calls[-2]
  end
  def test_extended_posture_receipt
    $game_map.events={}
    @client=ImagoContextClient.new(@dir,true)
    ImagoApartment.install(@client)
    respond(1,1,"map","MAP 1 6 5 0 0 1 1 1 7 5 0")
    ImagoApartment.update($game_player)
    assert ImagoApartment.crouched?
    assert_equal "$ImagoResidentCrouched",$game_player.graphic
    $game_player.allowed=false
    ImagoApartment.step($game_player,6)
    respond(2,2,"map","MAP 1 7 5 0 0 1 1 1 7 5 0")
    ImagoApartment.update($game_player)
    assert_equal [7,5,1],[$game_player.x,$game_player.y,$game_player.moved]
    refute $game_player.through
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
  def assert_dagger_stands_from(stance, mid, x, y, chair=false)
    $game_map.map_id=mid
    $game_map.events={}
    @client=ImagoContextClient.new(@dir,true,true,true,true,true,true,true,true,true,true,true,true)
    ImagoApartment.install(@client)
    if chair
      ImagoContext.event_targets=IMAGO_EVENTS.merge([mid,88]=>"chair")
      $game_map.define_singleton_method(:events_xy) { |ex,ey| [EventDouble.new(88)] }
    end
    fields=map13_player(mid,x,y).split
    fields[7]=stance.to_s
    respond(1,1,"map",fields.join(" "),"AUDIO apartment none")
    ImagoApartment.update($game_player)
    assert ImagoApartment.resting?
    assert_equal "chair",ImagoContext.facing_target if chair
    Input.dir4=0
    Input.key=ImagoControls::DAGGER
    # Stock Scene_Map runs Game_Player input before updating scene actions.
    $game_player.move_by_input
    refute ImagoApartment.grip_active?
    Scene_Map.new.update_scene
    assert_match(/stand self/,File.read(File.join(@dir,"request")))
    assert ImagoApartment.resting?, "do not change posture until the engine confirms"
    respond(2,2,"message","5374616e64207570",map13_player(mid,x,y+1),"AUDIO apartment fabric")
    ImagoApartment.update($game_player)
    refute ImagoApartment.resting?
    assert_equal [x,y+1],[$game_player.x,$game_player.y]
    if chair
      Input.key=nil
      $game_player.move_by_input
      Input.key=ImagoControls::DAGGER
      $game_player.move_by_input
      assert ImagoApartment.grip_active?, "a new A press still grips the chair when standing"
    end
  end
  def test_dagger_stands_from_lie;assert_dagger_stands_from(3,1,6,4);end
  def test_dagger_stands_from_seat;assert_dagger_stands_from(2,2,7,4,true);end
  def test_y_confirms_only_a_thread_menu
    w=Window_ImagoContextCommands.allocate
    def w.open?;true;end
    def w.active;true;end
    def w.process_ok;:confirmed;end
    def w.call_handler(key);key;end
    Input.key=ImagoControls::THREAD
    assert_equal :expand,w.process_handling
    w.instance_variable_set(:@thread_confirms,true)
    assert_equal :confirmed,w.process_handling
    Input.key=ImagoControls::CUP
    assert_equal :confirmed,w.process_handling
    Input.key=ImagoControls::VEIL
    assert_equal :inspect,w.process_handling
    Input.key=[ImagoControls::DAGGER,ImagoControls::THREAD]
    assert_equal :cancel,ImagoContext.menu_decision(true)
  end
  def test_diagonal_facing_uses_the_adjacent_cell
    require_relative "aim_controls"
    $game_map.events={}
    $game_map.define_singleton_method(:events_xy) { |x,y| [x,y]==[7,4] ? [EventDouble.new(1)] : [] }
    projected=map13_player(1,6,5).split.drop(1).map(&:to_i)
    ImagoApartment.project(projected)
    ImagoAim.instance_variable_set(:@held,9)
    ImagoAim.instance_variable_set(:@bearing,3150)
    ImagoAim.face($game_player)
    assert_equal "door.bedroom",ImagoContext.facing_target
    assert_equal [6,5],[$game_player.x,$game_player.y]
  ensure
    ImagoAim.clear if defined?(ImagoAim)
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
  def test_hilo_uses_the_facing_target_for_a_menu
    $game_map.events=[EventDouble.new(1)]
    Input.key=ImagoControls::THREAD
    Scene_Map.new.update_scene
    assert_equal Scene_ImagoContext,SceneManager.called
    assert_equal "door.bedroom",ImagoContext.pending_target
    assert_equal "menu",ImagoContext.pending_mode
    assert_equal [6,5,0],[$game_player.x,$game_player.y,$game_player.moved]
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
