require "minitest/autorun"
module Input
  X=:x;Y=:y;DOWN=:down;A=:guest_a;B=:guest_b;C=:guest_c
  class << self
    attr_accessor :held,:triggers,:updates
    def update;@updates=(@updates||0)+1;:updated;end
    def press?(k);(@held||[]).include?(k);end
    def trigger?(k);(@triggers||[]).include?(k);end
    def repeat?(k);press?(k);end
    def dir4;press?(DOWN) ? 2 : 0;end
    def dir8;dir4;end
  end
  module Controller
    class << self
      attr_accessor :connected,:raw_button_states,:raw_axes,:dpad
      def connected?;@connected;end
      # The shipped WASI binding maps unknown symbols to slot zero.
      def pressex?(k);(k.is_a?(Integer) ? k : 0)==@dpad;end
    end
  end
end
IMAGO_TV_LABELLED_FACE_BUTTONS = true
require_relative "polar_controls"
require_relative "aim_controls"
require_relative "controller_lifecycle"
class ControllerLifecycleTest < Minitest::Test
  def setup
    [ImagoControllerLifecycle,ImagoAim].each do |mod|
      mod.instance_variables.each{|i|mod.remove_instance_variable(i)}
    end
    c=Input::Controller
    c.connected=nil;c.dpad=nil;c.raw_button_states=[];c.raw_axes=[]
    Input.held=[];Input.triggers=[]
  end

  def test_face_button_zero_opens_copa_without_becoming_down
    c=Input::Controller
    c.connected=true;c.raw_axes=[0,0,0,0,0,0]
    2.times{Input.update}
    assert_equal "ready",ImagoControllerLifecycle.state
    # On this labelled TV profile physical B arrives as RetroPad A:
    # controller slot zero and RGSS C. That is a Copa edge, not Down.
    c.dpad=0;Input.held=[Input::C];Input.triggers=[Input::C]
    assert_equal :continue,ImagoControls.decision
    assert_equal 0,Input.dir4
    ImagoAim.sample
    assert_equal 0,ImagoAim.movement
    Input.held=[];Input.triggers=[]
    {12=>2,13=>4,14=>6,11=>8}.each do |raw,direction|
      c.dpad=raw
      assert_equal direction,Input.dir4
      assert_equal direction,ImagoAim.movement
    end
  end

  def test_stationary_ray_and_diagonal_remember_facing_without_motion
    c=Input::Controller
    c.connected=true;c.raw_axes=[0,0,0,0,0,0]
    2.times{Input.update}
    player=Struct.new(:direction).new(2)
    def player.set_direction(value);self.direction=value;end
    c.raw_axes=[0.87,-0.50,0,0,0,0]
    ImagoAim.sample;ImagoAim.face(player)
    assert_in_delta 3300,ImagoAim.ray(player),3
    assert_equal 9,ImagoAim.direction(player)
    assert_equal 0,ImagoAim.movement
    c.raw_axes=[0,0,0,0,0,0];ImagoAim.sample
    assert_equal 9,ImagoAim.direction(player)
    c.dpad=12
    assert_equal 2,ImagoAim.movement
    ImagoAim.walking
    assert_nil ImagoAim.ray(player)
  end

  def test_floor_tap_chord_and_disconnect
    c=Input::Controller
    c.connected=true;c.raw_axes=[0,0,0,0,0,0]
    2.times{Input.update}
    c.dpad=7;ImagoAim.sample
    assert_nil ImagoAim.ground_look(nil)
    c.dpad=nil;ImagoAim.sample
    assert_equal "ground.here",ImagoAim.ground_look(nil)
    assert_nil ImagoAim.ground_look(nil)

    c.dpad=7;c.raw_axes=[-0.6,0.6,0,0,0,0];ImagoAim.sample
    assert_equal "ground.dl",ImagoAim.ground_look(:inspect)
    c.dpad=nil;ImagoAim.sample
    assert_nil ImagoAim.ground_look(nil)

    c.dpad=7;ImagoAim.sample
    c.connected=false;c.dpad=nil
    Input.update;ImagoAim.sample
    assert_nil ImagoAim.ground_look(nil)
  end

  def test_disconnect_reconnect_in_same_process
    c=Input::Controller
    c.connected=false;c.raw_button_states=[false,false];c.raw_axes=[0,0,0,0,0,0]
    Input.held=[];Input.triggers=[]
    assert_equal :updated,Input.update
    assert_equal "unreported",ImagoControllerLifecycle.state
    # Some virtual ports cannot report physical presence; do not disable
    # preexisting logical controls in that case.
    Input.held=[Input::DOWN];Input.update
    assert_equal 2,Input.dir4
    c.connected=true;Input.held=[]
    Input.update
    assert_equal "rearming",ImagoControllerLifecycle.state
    Input.update
    assert_equal "ready",ImagoControllerLifecycle.state
    assert_equal 1,ImagoControllerLifecycle.generation
    c.raw_axes=[0.9,0.0,0,0,0,0];ImagoAim.sample
    assert_equal 6,ImagoAim.held
    # Stale hardware data must not cause motion/actions after unplug.
    c.connected=false;c.dpad=12;c.raw_button_states=[true,false]
    Input.held=[Input::DOWN,Input::Y];Input.triggers=[Input::Y]
    Input.update
    assert_equal "disconnected",ImagoControllerLifecycle.state
    refute Input.trigger?(Input::Y)
    refute Input.repeat?(Input::DOWN)
    assert_equal 0,Input.dir4
    ImagoAim.sample
    assert_equal 0,ImagoAim.held
    assert_equal 0,ImagoAim.movement
    # Reconnection while a button remains held does not rearm.
    c.connected=true;Input.update
    assert_equal "rearming",ImagoControllerLifecycle.state
    assert_equal 2,ImagoControllerLifecycle.generation
    3.times{Input.update}
    refute Input.press?(Input::Y)
    c.raw_axes=[0,0,0,0,0,0];c.raw_button_states=[false,false];c.dpad=nil
    Input.held=[];Input.triggers=[]
    Input.update
    assert_equal "rearming",ImagoControllerLifecycle.state
    Input.update
    assert_equal "ready",ImagoControllerLifecycle.state
    # Same process accepts fresh input again, not a replay.
    Input.held=[Input::Y];Input.triggers=[Input::Y];c.raw_button_states=[true,false]
    Input.update
    assert Input.trigger?(Input::Y)
    c.raw_axes=[0.8,0.6,0,0,0,0]
    ImagoAim.sample
    assert_equal 3,ImagoAim.held
    assert_equal 0,ImagoAim.movement
    assert_operator Input.updates,:>=,10
  end
end
