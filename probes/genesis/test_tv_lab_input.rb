require "minitest/autorun"
require "tmpdir"
module Input
  DOWN=:down;LEFT=:left;RIGHT=:right;UP=:up;X=:x;Y=:y;B=:b;C=:c
  class << self
    def update;:updated;end
    def press?(k);false;end
    def trigger?(k);false;end
    def repeat?(k);false;end
    def dir4;0;end
    def dir8;0;end
  end
end
require_relative "polar_controls"
module SceneManager;def self.scene;nil;end;end
module Graphics;def self.frame_count;42;end;end
require_relative "tv_lab_input"
module ImagoApartment
  class << self
    attr_reader :samples
    def portal_input_active?;true;end
    def sample_portal_input(direction);(@samples||=[])<<direction;end
  end
end
class TVLabInputTest < Minitest::Test
  def test_bounded_input_and_release
    Dir.mktmpdir do |d|
      ImagoTVLabInput.send(:remove_const,:ROOT)
      ImagoTVLabInput.const_set(:ROOT,d)
      launch="a"*32
      File.write(File.join(d,"lab-input"),"IMAGOC-TV INPUT #{launch} 1 RIGHT 3\n")
      Input.update;assert_equal 0,Input.dir4
      File.write(File.join(d,"approved"),launch)
      assert_equal :updated,Input.update
      assert_equal 6,Input.dir4;assert Input.trigger?(Input::RIGHT)
      Input.update;assert Input.press?(Input::RIGHT);refute Input.trigger?(Input::RIGHT)
      Input.update;assert_equal 6,Input.dir4
      Input.update;assert_equal 0,Input.dir4
      assert_equal [6,6,6,0],ImagoApartment.samples.last(4)
      12.times{Input.update}
      assert_match(/IMAGOC-TV ACK #{launch} 1 Unknown 0 0 0 unknown 42/,File.read(File.join(d,"lab-receipt")))
      Input.update;assert_equal 0,Input.dir4
      File.write(File.join(d,"lab-input"),"IMAGOC-TV INPUT #{launch} 2 X 1\n")
      Input.update;assert Input.trigger?(Input::X)
      Input.update;refute Input.press?(Input::X)
      12.times{Input.update}
      File.write(File.join(d,"lab-input"),"IMAGOC-TV INPUT #{launch} 3 L3 1\n")
      Input.update;assert ImagoTVLabInput.ground?
      refute Input.trigger?(Input::Y)
      Input.update;refute ImagoTVLabInput.ground?
      12.times{Input.update}
      assert_match(/IMAGOC-TV ACK #{launch} 3 Unknown/,File.read(File.join(d,"lab-receipt")))
    end
  end
end
