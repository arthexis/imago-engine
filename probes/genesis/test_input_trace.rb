require "tmpdir"
require "minitest/autorun"
module Graphics
  def self.frame_count; 42; end
end
module Input
  X=:X;Y=:Y;LEFT=:LEFT
  class << self
    attr_accessor :pressed,:triggers,:updates
    def update;@updates=(@updates||0)+1;:original;end
    def press?(k);(@pressed||[]).include?(k);end
    def trigger?(k);(@triggers||[]).include?(k);end
    def dir4;0;end
    def dir8;0;end
  end
  module Controller
    class << self
      attr_accessor :states
      def raw_button_states;@states||[];end
    end
  end
end
class InputTraceTest < Minitest::Test
  def test_edges_and_no_interference
    Dir.mktmpdir do |dir|
      Dir.chdir(dir) do
        Dir.mkdir("ImagoContext")
        require_relative "input_trace"
        Input.pressed=[];Input.triggers=[];Input::Controller.states=[false,false]
        assert_equal :original,Input.update
        Input.pressed=[:Y,:LEFT];Input.triggers=[:Y,:LEFT];Input::Controller.states=[false,true]
        Input.update
        Input.triggers=[];Input.update
        Input.pressed=[:LEFT];Input::Controller.states=[false,false]
        Input.update
        Input.pressed=[];Input.update
        log=File.readlines("ImagoContext/input-trace.tsv").reject{|l|l.start_with?("#")||l.start_with?("time_ms")}.map{|l|l.chomp.split("\t")}
        assert_equal 6,log.size
        assert_equal [["logical","LEFT","press"],["logical","Y","press"],["raw","1","press"],["logical","Y","release"],["raw","1","release"],["logical","LEFT","release"]],log.map{|r|r[7,3]}
        assert_equal [2,2,2,4,4,5],log.map{|r|r[1].to_i}
        assert_equal 5,Input.updates
        assert log.select{|r|r[9]=="release"}.all?{|r|r[10].to_i>=0}
      end
    end
  end
end
