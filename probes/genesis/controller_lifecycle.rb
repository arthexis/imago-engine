# Controller hotplug guard. Poll the engine's current port, never cache a
# device handle or treat an idle controller as disconnected.
module ImagoControllerLifecycle
  KEYS=%w[DOWN LEFT RIGHT UP A B C X Y Z L R SHIFT CTRL ALT F5 F6 F7 F8 F9]
  class << self
    attr_reader :state,:generation
    def blocked?
      @state=="disconnected" || @state=="rearming"
    end
    def neutral?
      c=Input::Controller
      return false unless c.respond_to?(:raw_button_states) && c.respond_to?(:raw_axes)
      buttons=c.raw_button_states;axes=c.raw_axes
      return false unless buttons.is_a?(Array) && !buttons.empty? && buttons.size<=256 &&
        axes.is_a?(Array) && axes.size>=4 && axes.size<=32
      return false if buttons.any?{|v|v!=false}
      return false unless axes.first(4).all?{|v|v.is_a?(Numeric) && v.finite? && v.abs<=0.20}
      KEYS.none?{|key|Input.const_defined?(key) && Input.imago_lifecycle_press(Input.const_get(key))}
    rescue StandardError
      false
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
      ImagoControllerLifecycle.blocked? ? 0 : imago_lifecycle_dir4
    end
    def dir8
      ImagoControllerLifecycle.blocked? ? 0 : imago_lifecycle_dir8
    end
  end
end
