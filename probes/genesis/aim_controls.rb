# The analogue stick aims while stationary. Walking remains cardinal.
module ImagoAim
  ENTER=0.40
  EXIT=0.25
  OCTANTS=[6,3,2,1,4,7,8,9].freeze
  NAMES={1=>"dl",2=>"down",3=>"dr",4=>"left",6=>"right",7=>"ul",8=>"up",9=>"ur"}.freeze
  DELTAS={1=>[-1,1],2=>[0,1],3=>[1,1],4=>[-1,0],6=>[1,0],7=>[-1,-1],8=>[0,-1],9=>[1,-1]}.freeze
  class << self
    attr_reader :held, :bearing
    def blocked?
      defined?(ImagoControllerLifecycle) && ImagoControllerLifecycle.blocked?
    end
    def lab?
      defined?(ImagoTVLabInput) && ImagoTVLabInput.active?
    end
    def ground?
      return false if blocked?
      return ImagoTVLabInput.ground? if lab?
      defined?(Input::Controller) && Input::Controller.respond_to?(:pressex?) && Input::Controller.pressex?(7) # SDL LEFTSTICK
    rescue StandardError
      false
    end
    def sample
      @held=0;@bearing=nil;@analog_available=false
      if blocked?
        clear;return
      end
      if defined?(Input::Controller) && !lab?
        c=Input::Controller
        axes=c.respond_to?(:raw_axes) ? c.raw_axes : c.respond_to?(:axes_left) ? c.axes_left : nil
        if axes.is_a?(Array) && axes.size>=2 && axes[0,2].all?{|v|v.is_a?(Numeric) && v.finite? && v.abs<=1.1}
          @analog_available=true
          x,y=axes[0,2]
          if Math.sqrt(x*x+y*y)>=(@last_held.to_i>0 ? EXIT : ENTER)
            @bearing=(Math.atan2(y,x)*1800/Math::PI).round % 3600
            @held=OCTANTS[((@bearing+225)/450)%8]
          end
        end
      end
      @last_held=@held
      @ground_release=nil
      if ground?
        @ground_target=@held>0 ? NAMES[@held] : "here" unless @ground_down
        @ground_target=NAMES[@held] if @held>0 && @ground_target
        @ground_down=true
      elsif @ground_down
        @ground_release=@ground_target
        @ground_target=nil;@ground_down=false
      end
    rescue StandardError
      clear
    end
    def clear
      @held=0;@bearing=nil;@last_held=0;@analog_available=false
      @ground_down=false;@ground_target=nil;@ground_release=nil
      walking
    end
    def ground_look(decision)
      if @ground_down && decision==:inspect
        target=@ground_target || "here"
        @ground_target=nil
        return "ground."+target
      end
      target=@ground_release
      @ground_release=nil
      target && "ground."+target
    end
    def movement
      return 0 if blocked? || ground? || @ground_release || @held.to_i>0
      return Input.dir4 if lab? || !@analog_available
      return ImagoControllerLifecycle.raw_direction if defined?(ImagoControllerLifecycle)
      0
    end
    def face(player)
      return unless @held.to_i>0
      @facing_player=player;@facing=@held;@facing_bearing=@bearing
      if (step=DELTAS[@held])
        x,y=step
        cardinal=if x==0 || (y!=0 && Math.sin(@bearing*Math::PI/1800).abs>0.7072)
          y>0 ? 2 : 8
        else
          x>0 ? 6 : 4
        end
        player.set_direction(cardinal)
        @stock_direction=cardinal
      end
    end
    def walking
      @facing_player=nil;@facing=nil;@facing_bearing=nil
    end
    def direction(player)
      @facing_player.equal?(player) && player.direction==@stock_direction ? @facing : player.direction
    end
    def ray(player)
      @facing_player.equal?(player) && player.direction==@stock_direction ? @facing_bearing : nil
    end
  end
end
