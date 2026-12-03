# Semantic input names, independent of RGSS's historical A/B/C labels.
# Preserve the already-configured Look/Interact guest bindings. The device
# adapter maps physical buttons to these guest keys (see controller acceptance).
module ImagoControls
  VEIL=Input::X       # physical X: observe
  THREAD=Input::Y     # physical Y: possibilities
  DAGGER=Input::C     # physical A: interrupt / cancel
  CUP=Input::B        # physical B: internal / continue

  NAVIGATION=%w[posture inventory].freeze
  class << self
    def decision
      # An interruption wins over any simultaneous affirmative input.
      return :cancel if Input.trigger?(DAGGER)
      return :expand if Input.trigger?(THREAD)
      return :inspect if Input.trigger?(VEIL)
      return :continue if Input.trigger?(CUP)
      nil
    end
    def navigates?(verb);NAVIGATION.include?(verb);end
  end
end
