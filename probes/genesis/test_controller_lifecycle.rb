require "minitest/autorun"
module Input
  X=:x;Y=:y;DOWN=:down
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
      def pressex?(k);k==@dpad;end
    end
  end
end
require_relative "aim_controls"
require_relative "controller_lifecycle"
class ControllerLifecycleTest < Minitest::Test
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
    c.connected=false;c.dpad=:DPAD_DOWN;c.raw_button_states=[true,false]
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
