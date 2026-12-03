# Original adapter, loaded after stock_context.rb. No replacement movement loop.
module ImagoApartment
  DIRECTIONS={2=>"down",4=>"left",6=>"right",8=>"up"}
  class << self
    attr_accessor :client,:pending,:blocked
    attr_reader :posture
    def install(client)
      @client=client;@blocked=false;@pending=nil;@posture=0
      ImagoContext.client=client
      ImagoContext.event_targets=IMAGO_EVENTS
      ImagoContext.on_result=lambda{|target,revision|project(client.map_state)}
      @client.sync_map
    end
    def project(state)
      unless state
        @blocked=true;return false
      end
      mid,x,y,a,b,book,pose=state
      @posture=pose||0
      # Native transfer and event state are projected from confirmed host state.
      IMAGO_EVENTS.each do |key,id|
        value=id=="door.bedroom" ? a==1 : id=="door.entrance" ? b==1 : id=="book" ? book==0 : nil
        $game_self_switches[[key[0],key[1],"A"]]=value unless value.nil?
      end
      $game_map.need_refresh=true
      if $game_map.map_id!=mid
        $game_player.reserve_transfer(mid,x,y,$game_player.direction)
      elsif $game_player.x!=x || $game_player.y!=y
        $game_player.moveto(x,y)
      end
      true
    end
    def step(player,d)
      return if @blocked || !@client || @client.state!="idle" || @pending
      return if [2,3].include?(@posture)
      return unless DIRECTIONS[d]
      player.set_direction(d)
      return unless player.passable?(player.x,player.y,d)
      @pending=[$game_map.map_id,player.x,player.y,d] if @client.move_map(DIRECTIONS[d])
    end
    def update(player)
      return unless @client
      @client.poll
      return if %w[waiting uncertain].include?(@client.state)
      if @pending
        mid,x,y,d=@pending;@pending=nil
        s=@client.map_state
        if @client.state=="map" && s && s[0]==mid && $game_map.map_id==mid &&
          player.x==x && player.y==y && player.passable?(x,y,d)
          nx=$game_map.round_x_with_direction(x,d);ny=$game_map.round_y_with_direction(y,d)
          if [s[1],s[2]]==[nx,ny]
            # Stock Game_Player#move_straight owns followers, animation, facing,
            # native events and step counters. No simulated parallel movement.
            player.move_straight(d)
            if [player.x,player.y]==[nx,ny]
              project(s)
            else
              @blocked=true
            end
          else
            @blocked=true
          end
        elsif @client.state=="error" && s && s[0,3]==[mid,x,y]
          # Rejected step: keep native position, refresh confirmed event state.
          project(s)
        else
          @blocked=true
        end
        @client.cancel
      elsif @client.state=="map"
        project(@client.map_state);@client.cancel
      end
    end
  end
end
class Game_Player
  alias imago_apartment_move_by_input move_by_input
  def move_by_input
    return imago_apartment_move_by_input unless ImagoApartment.client
    return if !movable? || $game_map.interpreter.running? || ImagoApartment.blocked || transfer?
    if defined?(ImagoAim)
      ImagoAim.sample
      if ImagoAim.held.to_i>0
        ImagoAim.face(self)
        return
      end
      # Context commands win over simultaneous walking.
      return if ImagoAim.ground? || Input.trigger?(ImagoContext::LOOK_KEY) || Input.trigger?(ImagoContext::INTERACT_KEY) || ImagoAim.raw_trigger?(3)
      d=ImagoAim.movement
    else
      d=Input.dir4
    end
    if d>0
      ImagoAim.walking if defined?(ImagoAim)
      ImagoApartment.step(self,d)
    end
  end
end
class Scene_Map
  alias imago_apartment_update update
  def update
    ImagoApartment.update($game_player) if ImagoApartment.client
    imago_apartment_update
  end
  alias imago_apartment_update_scene update_scene
  def update_scene
    # No new contextual request or normal menu while a step is uncertain.
    return if ImagoApartment.client && (ImagoApartment.blocked || ImagoApartment.pending ||
      %w[waiting uncertain].include?(ImagoApartment.client.state))
    imago_apartment_update_scene
  end
end
