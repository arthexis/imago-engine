require "minitest/autorun"
module Input
  class << self
    attr_accessor :dir4
  end
  module Controller
    class << self
      attr_accessor :raw_axes,:dpad
      def pressex?(key);key==@dpad;end
    end
  end
end
require_relative "aim_controls"
class AimTest < Minitest::Test
  Player=Struct.new(:direction)
  def test_aim_not_movement_and_release
    Input.dir4=6
    Input::Controller.raw_axes=[0.1,0.0];ImagoAim.sample
    assert_equal 0,ImagoAim.held
    assert_equal 0,ImagoAim.movement
    assert_equal "left.here",ImagoAim.selection(Player.new(4))
    Input::Controller.raw_axes=[0.8,0.1];ImagoAim.sample
    assert_equal 6,ImagoAim.held
    assert_equal 0,ImagoAim.movement
    assert_equal "right.aim",ImagoAim.selection(Player.new(4))
    Input::Controller.raw_axes=[0.3,0];ImagoAim.sample
    assert_equal 6,ImagoAim.held
    Input::Controller.raw_axes=[0.1,0];ImagoAim.sample
    assert_equal 0,ImagoAim.held
    assert_equal "right.here",ImagoAim.selection(Player.new(6))
    Input::Controller.raw_axes=[0.8,0.6];ImagoAim.sample
    assert_equal 3,ImagoAim.held
    assert_equal "downright.aim",ImagoAim.selection(Player.new(6))
    assert_equal "ray369.aim",ImagoAim.selection(Player.new(6),true)
    Input::Controller.raw_axes=[0,0];ImagoAim.sample
    Input::Controller.dpad=:DPAD_UP
    assert_equal 8,ImagoAim.movement
  end
end
