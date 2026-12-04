# Exercise the labelled TV profile and both logical trigger edges.
module Input
  A=:guest_a
  B=:guest_b
  C=:guest_c
  X=:guest_x
  Y=:guest_y
  class << self
    attr_accessor :pressed
    def trigger?(key);pressed.include?(key);end
  end
end
IMAGO_TV_LABELLED_FACE_BUTTONS = true
require_relative "polar_controls"
# On the current TV, the labelled A arrives as :guest_b, B as :guest_c.
{
  [:guest_b]=>:cancel, [:guest_c]=>:continue, [:guest_x]=>:inspect,
  [:guest_a]=>:expand, [:guest_y]=>nil, [:guest_b,:guest_c]=>:cancel, []=>nil,
}.each do |pressed,want|
  Input.pressed=pressed
  raise "TV face buttons: #{pressed}" unless ImagoControls.decision==want
end
puts "TV labelled face button profile passed"
