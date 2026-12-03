# Opt-in native map aiming. Keep stock movement, menu navigation and animation.
module ImagoAim
  ENTER=0.40
  EXIT=0.25
  NAMES={2=>"down",4=>"left",6=>"right",8=>"up"}
  class << self
    attr_reader :held
    def sample
      @held=0;@analog_available=false
      return unless defined?(Input::Controller)
      # axes_left returns normalized floats; some builds prepend neutral pair
      # when disconnected. Prefer explicit raw axis snapshot when available.
      axes=if Input::Controller.respond_to?(:raw_axes)
        Input::Controller.raw_axes
      elsif Input::Controller.respond_to?(:axes_left)
        Input::Controller.axes_left
      end
      if axes && axes.length>=2
        @analog_available=true
        x,y=axes[0].to_f,axes[1].to_f
        magnitude=[x.abs,y.abs].max
        if magnitude>=(@last_held.to_i>0 ? EXIT : ENTER)
          @held=x.abs>y.abs ? (x<0 ? 4 : 6) : (y<0 ? 8 : 2)
        end
      end
      @last_held=@held
    rescue StandardError
      @held=0;@last_held=0;@analog_available=false
    end
    def movement
      return 0 if @held.to_i>0
      if defined?(Input::Controller) && Input::Controller.respond_to?(:pressex?)
        [[2,:DPAD_DOWN],[4,:DPAD_LEFT],[6,:DPAD_RIGHT],[8,:DPAD_UP]].each do |dir,key|
          return dir if Input::Controller.pressex?(key)
        end
        # When a controller axis snapshot exists, never fall through to a
        # logical direction potentially synthesized from that same stick.
        return 0 if @analog_available
      end
      Input.dir4
    rescue StandardError
      @analog_available ? 0 : Input.dir4
    end
    def selection(player)
      (NAMES[@held.to_i>0 ? @held : player.direction] || "down")+"."+(@held.to_i>0 ? "aim" : "here")
    end
  end
end
