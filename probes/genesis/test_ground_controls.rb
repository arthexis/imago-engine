require "minitest/autorun"
module Input
  X=:x;Y=:y
  class << self
    attr_accessor :key
    def trigger?(k);k==@key;end
  end
  module Controller
    class << self
      attr_accessor :raw_axes,:l3,:raw_trigger
      def pressex?(k);k==7 && @l3;end
      def triggerex?(k);k==@raw_trigger;end
    end
  end
end
module ImagoContext
  LOOK_KEY=Input::X;INTERACT_KEY=Input::Y
end
require_relative "aim_controls"
class GroundControlsTest < Minitest::Test
  def test_modifier_and_aliased_y
    c=Input::Controller
    c.raw_axes=[0,0];c.l3=true;Input.key=Input::Y
    ImagoAim.sample
    assert_nil ImagoAim.command
    assert_equal 0,ImagoAim.movement
    c.l3=false;Input.key=nil
    ImagoAim.sample
    assert_equal "groundlook",ImagoAim.command
    assert_nil ImagoAim.command
    c.l3=true;c.raw_axes=[0.8,0.6];Input.key=Input::X
    ImagoAim.sample
    assert_equal "groundlook",ImagoAim.command
    assert_equal "downright.aim",ImagoAim.ground_selection(Struct.new(:direction).new(6))
    Input.key=nil;c.raw_trigger=3
    assert_equal "groundmenu",ImagoAim.command
    c.l3=false;c.raw_trigger=nil;c.raw_axes=[0,0]
    ImagoAim.sample
    assert_nil ImagoAim.command
    Input.key=Input::Y
    assert_equal "menu",ImagoAim.command
  end
end
