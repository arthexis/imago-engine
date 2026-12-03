# Opt-in stationary aiming. Native movement remains cardinal.
module ImagoAim
  ENTER=0.40
  EXIT=0.25
  # Screen-coordinate bearing: 0 right, 90 down, 180 left, 270 up.
  OCTANTS=[6,3,2,1,4,7,8,9]
  NAMES={1=>"downleft",2=>"down",3=>"downright",4=>"left",6=>"right",7=>"upleft",8=>"up",9=>"upright"}
  CARDINAL={1=>2,3=>4,7=>6,9=>8}
  ANGLES={2=>900,4=>1800,6=>0,8=>2700}
  class << self
    attr_reader :held,:bearing
    def sample
      @held=0;@analog_available=false;@bearing=nil
      if defined?(ImagoControllerLifecycle) && ImagoControllerLifecycle.blocked?
        @last_held=0;return
      end
      return unless defined?(Input::Controller)
      axes=if Input::Controller.respond_to?(:raw_axes)
        Input::Controller.raw_axes
      elsif Input::Controller.respond_to?(:axes_left)
        Input::Controller.axes_left
      end
      if axes && axes.length>=2
        @analog_available=true
        x,y=axes[0].to_f,axes[1].to_f
        magnitude=Math.sqrt(x*x+y*y)
        if magnitude>=(@last_held.to_i>0 ? EXIT : ENTER)
          @bearing=(Math.atan2(y,x)*1800/Math::PI).round % 3600
          @held=OCTANTS[((@bearing+225)/450)%8]
        end
      end
      @last_held=@held
    rescue StandardError
      @held=0;@last_held=0;@analog_available=false;@bearing=nil
    end
    def movement
      return 0 if @held.to_i>0 || (defined?(ImagoControllerLifecycle) && ImagoControllerLifecycle.blocked?)
      if defined?(Input::Controller) && Input::Controller.respond_to?(:pressex?)
        [[2,:DPAD_DOWN],[4,:DPAD_LEFT],[6,:DPAD_RIGHT],[8,:DPAD_UP]].each do |dir,key|
          return dir if Input::Controller.pressex?(key)
        end
        return 0 if @analog_available
      end
      Input.dir4
    rescue StandardError
      @analog_available ? 0 : Input.dir4
    end
    def face(player)
      return unless @held.to_i>0
      @facing_player=player;@facing=@held;@facing_bearing=@bearing
      @stock_direction=CARDINAL[@held] || @held
      player.set_direction(@stock_direction) if player.direction!=@stock_direction
    end
    def walking
      @facing_player=nil;@facing=nil;@facing_bearing=nil
    end
    def direction(player)
      @facing_player.equal?(player) && player.direction==@stock_direction ? @facing : player.direction
    end
    def selection(player,look=false)
      mode=@held.to_i>0 ? "aim" : "here"
      dir=@held.to_i>0 ? @held : direction(player)
      if look
        angle=@held.to_i>0 ? @bearing : (direction(player)==@facing && @facing_player.equal?(player) ? @facing_bearing : ANGLES[player.direction])
        return "ray#{angle || 900}.#{mode}"
      end
      (NAMES[dir] || "down")+"."+mode
    end
  end
end

# Keep VX Ace's 4-row sprite convention. Only the rendering bitmap changes
# for a diagonal pose; no invalid direction enters the stock movement engine.
if defined?(Sprite_Character)
  class Sprite_Character
    alias imago_aim_src_rect update_src_rect
    def update_src_rect
      if @character.equal?($game_player) && @character_name=="$ImagoResident"
        diagonal=ImagoAim::CARDINAL.has_key?(ImagoAim.direction(@character))
        name=diagonal ? "$ImagoResidentDiagonal" : "$ImagoResident"
        b=Cache.character(name)
        self.bitmap=b unless self.bitmap.equal?(b)
      end
      imago_aim_src_rect
    end
  end
end
