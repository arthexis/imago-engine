# Controller hotplug guard. Poll the engine's current port, never cache a
# device handle or treat an idle controller as disconnected.
module ImagoControllerLifecycle
  # mkxp-z's libretro/WASI binding interprets symbols as RGSS keys, not
  # SDL controller button names; an unknown :DPAD_DOWN becomes slot 0 (A).
  # These are the stable SDL GameController indices, not RetroPad IDs.
  RAW_DIRECTIONS=[[2,12],[4,13],[6,14],[8,11]].freeze
  KEYS=%w[DOWN LEFT RIGHT UP A B C X Y Z L R SHIFT CTRL ALT F5 F6 F7 F8 F9]
  class << self
    attr_reader :state,:generation
    def blocked?
      @state=="disconnected" || @state=="rearming"
    end
    def neutral?
      c=Input::Controller
      buttons=c.respond_to?(:raw_button_states) ? c.raw_button_states : []
      axes=c.respond_to?(:raw_axes) ? c.raw_axes : []
      return false if buttons.is_a?(Array) && buttons.any?{|v|v!=false && v!=0}
      return false if axes.is_a?(Array) && axes.first(4).any?{|v|!v.is_a?(Numeric) || !v.finite? || v.abs>0.20}
      return false if Input.imago_lifecycle_dir4!=0 || raw_direction!=0
      KEYS.none?{|key|Input.const_defined?(key) && Input.imago_lifecycle_press(Input.const_get(key))}
    rescue StandardError
      false
    end
    def raw_direction
      return 0 unless defined?(Input::Controller) && Input::Controller.respond_to?(:pressex?)
      RAW_DIRECTIONS.each do |d,k|
        return d if Input::Controller.pressex?(k)
      end
      0
    rescue StandardError
      0
    end
    def update
      @generation||=0
      unless defined?(Input::Controller) && Input::Controller.respond_to?(:connected?)
        @state||="unreported";return
      end
      connected=Input::Controller.connected?
      if connected==false
        # Some libretro ports never report physical hotplug; preserve the
        # existing logical/virtual input path until a real connection has
        # actually been observed. Once observed, a lost port is fenced.
        @state=@seen_connected ? "disconnected" : "unreported"
        @neutral=0
      elsif connected==true
        if !@seen_connected || @state=="disconnected" || @state=="unreported"
          @seen_connected=true;@generation+=1
          @state="rearming";@neutral=0
        end
        if @state=="rearming"
          @neutral=neutral? ? @neutral+1 : 0
          @state="ready" if @neutral>=2
        end
      else
        unavailable
      end
    rescue StandardError
      unavailable
    end
    def unavailable
      @neutral=0
      @state=@seen_connected ? "disconnected" : "unreported"
    end
  end
end

# The stock windows as well as the map use this gate. Continue Input.update
# and the scene/transport loop while disconnected; never replay input.
module Input
  class << self
    alias imago_lifecycle_update update
    alias imago_lifecycle_press press?
    alias imago_lifecycle_trigger trigger?
    alias imago_lifecycle_repeat repeat?
    alias imago_lifecycle_dir4 dir4
    alias imago_lifecycle_dir8 dir8
    def update
      result=imago_lifecycle_update
      ImagoControllerLifecycle.update
      result
    end
    def press?(key)
      !ImagoControllerLifecycle.blocked? && imago_lifecycle_press(key)
    end
    def trigger?(key)
      !ImagoControllerLifecycle.blocked? && imago_lifecycle_trigger(key)
    end
    def repeat?(key)
      !ImagoControllerLifecycle.blocked? && imago_lifecycle_repeat(key)
    end
    def dir4
      return 0 if ImagoControllerLifecycle.blocked?
      d=ImagoControllerLifecycle.raw_direction
      d==0 ? imago_lifecycle_dir4 : d
    end
    def dir8
      ImagoControllerLifecycle.blocked? ? 0 : imago_lifecycle_dir8
    end
  end
end
