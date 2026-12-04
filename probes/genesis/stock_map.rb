# Original adapter, loaded after stock_context.rb. No replacement movement loop.
module ImagoApartment
  DIRECTIONS={2=>"down",4=>"left",6=>"right",8=>"up"}
  PORTAL_INPUT_FRAMES=90
  class << self
    attr_accessor :client,:pending,:blocked
    def interrupt_movement;@interrupted=true;end
    def movement_interrupted?(direction)
      @interrupted=false if direction==0 && !Input.trigger?(ImagoControls::DAGGER)
      !!@interrupted
    end
    def extended?;@confirmed && @confirmed.size>=11;end
    def carrying?;@confirmed && @confirmed.size>=15;end
    def manipulation?;@confirmed && @confirmed.size>=17;end
    def live?;@confirmed && @confirmed.size>=22;end
    def supplies?;@confirmed && @confirmed.size>=31;end
    def refills?;@confirmed && @confirmed.size>=35;end
    def period?;@confirmed && @confirmed.size==42;end
    PERIOD_IDS=%w[water.glass neighbor.jug]
    PERIOD_SPRITES=%w[Glass GallonJug]
    PERIOD_FIXED=%w[apartment.door.1 apartment.door.2 apartment.door.3 apartment.door.4 stairs.exit lift.broken stairs.up]
    USE_NAMES=%w[None Eating Drinking Refilling]
    def using_item?;(@player_use_frames || 0)>0;end
    def player_use_pattern;using_item? ? [0,1,2,1][(@player_use_frames/5)%4] : nil;end
    SUPPLY_IDS=%w[wristwatch water.bottle food.packet]
    SUPPLY_SPRITES=%w[Wristwatch WaterBottle FoodPacket]
    def minute;live? ? @confirmed[17] : nil;end
    def grip_active?;!!@grip;end
    def grip_input(player,d)
      # The same A edge stands from furniture; it must not grab the chair
      # first and fence off the scene action that requests standing.
      if resting?
        @grip=nil
        return false
      end
      return false unless manipulation? && !hand_loaded?
      unless Input.press?(ImagoControls::DAGGER)
        @grip=nil;return false
      end
      if Input.trigger?(ImagoControls::DAGGER)
        id=ImagoContext.facing_target
        @grip=id=="chair" ? id : nil
      end
      if @grip && DIRECTIONS[d] && !@pending && !@blocked && @client.state=="idle" && player.movable? && !player.moving? && !player.transfer? && !$game_map.interpreter.running?
        @pending=[$game_map.map_id,player.x,player.y,d,true] if @client.slide_map(@grip,DIRECTIONS[d])
      end
      true
    end
    def hand_loaded?;carrying? && @confirmed[11]==1;end
    def drop_hand
      return false unless hand_loaded? && @client && !@pending && !@blocked
      @quick_action=@client.drop_hand
    end
    def stand_quick
      return false unless period? && resting? && @client && !@pending && !@blocked && !@quick_action
      @quick_action=@client.stand_quick
    end
    def resting?;extended? && @confirmed[6]>=2;end
    def crouched?;extended? && @confirmed[6]==1;end
    def seated?;extended? && @confirmed[6]==2;end
    def lying?;extended? && @confirmed[6]==3;end
    def apply_graphics
      return unless extended? && $game_map.map_id==@confirmed[0]
      names=%w[Resident ResidentCrouched ResidentSeated ResidentLying]
      graphic=hand_loaded? ? "$ImagoResidentCarrying" : "$Imago"+names[@confirmed[6]]
      if using_item?
        graphic="$ImagoResident"+USE_NAMES[@player_use]
        @player_use_frames-=1
      end
      $game_player.set_graphic(graphic,0) unless $game_player.character_name==graphic
      $game_map.events.each_value do |event|
        id=IMAGO_EVENTS[[$game_map.map_id,event.id]]
        if PERIOD_IDS.include?(id)
          i=PERIOD_IDS.index(id);shown=period? && @confirmed[35+i*3]==$game_map.map_id
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            nx,ny=@confirmed[36+i*3,2];event.moveto(nx,ny) if [event.x,event.y]!=[nx,ny]
            offset=nil
            if id=="water.glass" && defined?(IMAGO_COUNTER_GLASS) && $game_map.map_id==2 && [nx,ny]==IMAGO_COUNTER_GLASS[0,2]
              offset=IMAGO_COUNTER_GLASS[2,2]
            end
            event.instance_variable_set(:@imago_render_offset,offset)
            graphic="$Imago"+PERIOD_SPRITES[i]
            event.set_graphic(graphic,0) unless event.character_name==graphic
          else
            event.set_graphic("",0) unless event.character_name.empty?
          end
        elsif PERIOD_FIXED.include?(id)
          event.instance_variable_set(:@imago_hidden,!period?)
        elsif id=="terminal" && period?
          event.set_graphic("$ImagoTypewriter",0) unless event.character_name=="$ImagoTypewriter"
        elsif id=="water.dispenser"
          shown=refills? && @confirmed[31]==$game_map.map_id
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            nx,ny=@confirmed[32,2]
            event.moveto(nx,ny) if [event.x,event.y]!=[nx,ny]
            tilt=period? && ((using_item? && @player_use==3) || (refills? && @confirmed[34]==3))
            graphic=period? ? (tilt ? "$ImagoGlassJugTilted" : "$ImagoGlassJug") : "$ImagoWaterDispenser"
            event.set_graphic(graphic,0) unless event.character_name==graphic
          else
            event.set_graphic("",0) unless event.character_name.empty?
          end
        elsif SUPPLY_IDS.include?(id)
          index=SUPPLY_IDS.index(id)
          shown=supplies? && @confirmed[22+index*3]==$game_map.map_id
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            nx,ny=@confirmed[23+index*3,2]
            event.moveto(nx,ny) if [event.x,event.y]!=[nx,ny]
            graphic=period? && id=="water.bottle" ? "$ImagoThermos" : "$Imago"+SUPPLY_SPRITES[index]
            event.set_graphic(graphic,0) unless event.character_name==graphic
          else
            event.set_graphic("",0) unless event.character_name.empty?
          end
        elsif id=="neighbor.body" && live?
          shown=@confirmed[18]==$game_map.map_id
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            nx,ny=@confirmed[19]/1000.0,@confirmed[20]/1000.0
            tx,ty=nx.floor,ny.floor
            event.moveto(tx,ty) if [event.x,event.y]!=[tx,ty]
            previous=event.instance_variable_get(:@imago_display_position) || [nx,ny]
            dx=nx-previous[0];dy=ny-previous[1]
            walking=@confirmed[21]==0 && (dx.abs>0.001 || dy.abs>0.001)
            if walking
              event.set_direction(dx.abs>dy.abs ? (dx>0 ? 6 : 4) : (dy>0 ? 2 : 8))
              phase=(event.instance_variable_get(:@imago_walk_phase) || 0)+1
              event.instance_variable_set(:@imago_walk_phase,phase)
              event.instance_variable_set(:@imago_walk_pattern,[0,1,2,1][(phase/3)%4])
            else
              event.instance_variable_set(:@imago_walk_pattern,1)
            end
            display=[previous[0]+[[dx,0.10].min,-0.10].max,previous[1]+[[dy,0.10].min,-0.10].max]
            event.instance_variable_set(:@imago_display_position,display)
            ox,oy=(display[0]-tx)*32,(display[1]-ty)*32
            if period? && @confirmed[21]<=1 && defined?(ImagoPeriodFeet)
              ox+=ImagoPeriodFeet::X;oy+=ImagoPeriodFeet::Y
            end
            event.instance_variable_set(:@imago_render_offset,[ox,oy])
            graphic="$Imago"+%w[Person PersonCrouched PersonSeated PersonLying][@confirmed[21]]
            graphic="$ImagoPersonJug" if period? && @confirmed[41]==1 && @confirmed[21]==0
            if refills? && @confirmed[34]>0 && @npc_use_minute!=minute
              @npc_use_minute=minute;@npc_use=@confirmed[34];@npc_use_frames=40
            end
            if (@npc_use_frames || 0)>0 && @confirmed[34]==@npc_use
              graphic="$ImagoPerson"+USE_NAMES[@npc_use]
              event.instance_variable_set(:@imago_walk_pattern,[0,1,2,1][(@npc_use_frames/5)%4])
              @npc_use_frames-=1
            else
              @npc_use_frames=0
            end
            event.set_graphic(graphic,0) unless event.character_name==graphic
          else
            event.set_graphic("",0) unless event.character_name.empty?
            event.instance_variable_set(:@imago_display_position,nil)
            event.instance_variable_set(:@imago_render_offset,nil)
            event.instance_variable_set(:@imago_walk_pattern,nil)
          end
        elsif id=="book"
          shown=@confirmed[7]==$game_map.map_id && @confirmed[5]==1
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            event.moveto(@confirmed[8],@confirmed[9]) if [event.x,event.y]!=@confirmed[8,2]
            graphic=@confirmed[10]==1 ? "$ImagoBookRaised" : "$ImagoBook"
            event.set_graphic(graphic,0) unless event.character_name==graphic
            event.instance_variable_set(:@priority_type,@confirmed[10]==1 ? 2 : 1)
          else
            event.set_graphic("",0) unless event.character_name.empty?
          end
        elsif id=="crate"
          shown=carrying? && @confirmed[12]==$game_map.map_id
          event.instance_variable_set(:@imago_hidden,!shown)
          if shown
            event.moveto(@confirmed[13],@confirmed[14]) if [event.x,event.y]!=@confirmed[13,2]
            event.set_graphic("$ImagoCrate",0) unless event.character_name=="$ImagoCrate"
          else
            event.set_graphic("",0) unless event.character_name.empty?
          end
        elsif id=="chair" && manipulation? && $game_map.map_id==2
          event.moveto(@confirmed[15],@confirmed[16]) if [event.x,event.y]!=@confirmed[15,2]
          if period? && defined?(IMAGO_CHAIR_OFFSET)
            event.instance_variable_set(:@imago_render_offset,IMAGO_CHAIR_OFFSET)
          end
        elsif id=="table"
          event.instance_variable_set(:@priority_type,crouched? ? 2 : 1)
        end
      end
    end
    def install(client)
      @client=client;@blocked=false;@pending=nil;@confirmed=nil;@interrupted=false;@quick_action=false;@grip=nil;@pulse_frames=0;@player_use_frames=0;@npc_use_frames=0;@npc_use_minute=nil
      clear_portal_input
      ImagoContext.client=client
      ImagoContext.event_targets=IMAGO_EVENTS
      ImagoContext.on_result=lambda do |target,revision|
        ok=project(client.map_state)
        if ok && refills? && client.state=="message" && %w[eat drink refill pour_glass].include?(client.last_verb) && @player_use_revision!=revision
          @player_use_revision=revision;@player_use=client.last_verb=="pour_glass" ? 3 : %w[eat drink refill].index(client.last_verb)+1;@player_use_frames=40
        end
      end
      @client.sync_map
    end
    def project(state)
      unless state
        @blocked=true;return false
      end
      @confirmed=state
      mid,x,y,a,b,book=state
      # Native transfer and event state are projected from confirmed host state.
      IMAGO_EVENTS.each do |key,id|
        value=id=="door.bedroom" ? a==1 : id=="door.entrance" ? b==1 : id=="book" ? (extended? ? state[7]!=key[0] || book==0 : book==0 || key[0]!=1) : id=="crate" ? (!carrying? || state[12]!=key[0]) : id=="neighbor.body" ? (live? ? state[18]!=key[0] : key[0]!=2) : nil
        if SUPPLY_IDS.include?(id)
          value=!supplies? || state[22+SUPPLY_IDS.index(id)*3]!=key[0]
        end
        value=!refills? || state[31]!=key[0] if id=="water.dispenser"
        value=!period? || state[35+PERIOD_IDS.index(id)*3]!=key[0] if PERIOD_IDS.include?(id)
        value=!period? if PERIOD_FIXED.include?(id)
        $game_self_switches[[key[0],key[1],"A"]]=value unless value.nil?
      end
      $game_map.need_refresh=true
      if $game_map.map_id!=mid
        $game_player.reserve_transfer(mid,x,y,$game_player.direction)
      elsif $game_player.x!=x || $game_player.y!=y
        $game_player.moveto(x,y)
      end
      apply_graphics
      true
    end
    def portal_input_active?;!!@portal_input;end
    def clear_portal_input;@portal_input=nil;end
    def sample_portal_input(d)
      input=@portal_input
      return unless input
      # Capture at Input.update, even when Scene_Map does not run move_by_input.
      # Never retain an intent across modals, disconnect or uncertain outcomes.
      if !@client || @blocked || @client.state=="uncertain" || ImagoControls.decision ||
          (SceneManager.respond_to?(:scene) && !SceneManager.scene.is_a?(Scene_Map)) ||
          resting? || using_item? || $game_message.busy? || $game_map.interpreter.running? ||
          (defined?(ImagoAim) && (ImagoAim.blocked? || ImagoAim.ground? || ImagoAim.held.to_i>0))
        clear_portal_input
        return
      end
      if DIRECTIONS.key?(d) && input[:previous]!=d
        input[:direction] ||= d
      end
      input[:previous]=d
    end
    def portal_direction(player,d)
      # Keep the stock-only build working without the TV input sampler.
      sample_portal_input(d)
      input=@portal_input
      return d unless input
      arrived=[$game_map.map_id,player.x,player.y]==input[:destination]
      if !@pending && !player.transfer? && !arrived
        clear_portal_input
        return d
      end
      return d unless arrived && !@pending && !player.transfer? && player.movable? &&
        !player.moving? && @client.state=="idle"
      # Live input wins; otherwise submit one deferred edge normally.
      direction=DIRECTIONS.key?(d) ? d : input[:direction]
      return d unless direction
      clear_portal_input
      direction
    end
    def step(player,d)
      return if @blocked || !@client || @client.state!="idle" || @pending
      return if resting?
      return unless DIRECTIONS[d]
      player.set_direction(d)
      return unless live? || crouched? || player.passable?(player.x,player.y,d)
      if @client.move_map(DIRECTIONS[d])
        @pending=[$game_map.map_id,player.x,player.y,d]
        if period? && (destination=IMAGO_WALK_PORTALS[@pending])
          @portal_input={:destination=>destination,:previous=>d,:frames=>PORTAL_INPUT_FRAMES}
        end
      end
    end
    def update(player)
      return unless @client
      @pulse_frames+=1 if live?
      if @portal_input
        @portal_input[:frames]-=1
        clear_portal_input if @portal_input[:frames]<=0
      end
      @client.poll
      return if %w[waiting uncertain].include?(@client.state)
      if @quick_action
        @quick_action=false
        project(@client.map_state);@client.cancel
      elsif @pending
        mid,x,y,d,sliding=@pending;@pending=nil
        s=@client.map_state
        portal=period? && !sliding && IMAGO_WALK_PORTALS[[mid,x,y,d]]
        crossed=@client.state=="map" && s && portal && s[0,3]==portal &&
          $game_map.map_id==mid && [player.x,player.y]==[x,y]
        clear_portal_input if portal && !crossed
        if crossed
          project(s)
        elsif @client.state=="map" && s && s[0]==mid && $game_map.map_id==mid &&
          player.x==x && player.y==y && (sliding || live? || crouched? || player.passable?(x,y,d))
          nx=$game_map.round_x_with_direction(x,d);ny=$game_map.round_y_with_direction(y,d)
          if [s[1],s[2]]==[nx,ny]
            # Stock Game_Player#move_straight owns followers, animation, facing,
            # native events and step counters. No simulated parallel movement.
            if sliding || ((live? || crouched?) && !player.passable?(x,y,d))
              # Only a matching canonical receipt may override the standing tile mask.
              previous=player.through
              begin
                player.through=true;player.move_straight(d)
              ensure
                player.through=previous
              end
            else
              player.move_straight(d)
            end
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
      elsif live? && @client.state=="error"
        project(@client.map_state);@client.cancel
      elsif live? && @client.state=="idle" && @pulse_frames>=30 && !player.moving? && !player.transfer? && !$game_map.interpreter.running? && !@blocked && Input.dir4==0 && !(defined?(ImagoAim) && period? && (ImagoAim.ground? || ImagoAim.held.to_i>0)) && !ImagoControls.decision
        @pulse_frames=0 if @client.pulse
      end
    end
  end
end
class Game_Player
  alias imago_apartment_move_by_input move_by_input
  def move_by_input
    return imago_apartment_move_by_input unless ImagoApartment.client
    return if ImagoApartment.using_item?
    aiming=defined?(ImagoAim) && ImagoApartment.period?
    d=aiming ? ImagoAim.movement : Input.dir4
    d=ImagoApartment.portal_direction(self,d)
    if aiming
      ImagoAim.walking if d>0
      ImagoAim.face(self) if ImagoAim.held.to_i>0 && !moving? && !transfer? && movable?
    end
    return if ImagoApartment.grip_input(self,d)
    ImagoApartment.interrupt_movement if Input.trigger?(ImagoControls::DAGGER)
    return if ImagoApartment.movement_interrupted?(d)
    return if !movable? || $game_map.interpreter.running? || ImagoApartment.blocked || transfer?
    ImagoApartment.step(self,d) if d>0
  end
end
class Scene_Map
  alias imago_apartment_update update
  def update
    ImagoApartment.update($game_player) if ImagoApartment.client
    imago_apartment_update
    ImagoApartment.clear_portal_input if scene_changing?
    ImagoApartment.apply_graphics if ImagoApartment.client && ImagoApartment.extended?
  end
  alias imago_apartment_update_scene update_scene
  def update_scene
    # No new contextual request or normal menu while a step is uncertain.
    return if ImagoApartment.client && (ImagoApartment.blocked || ImagoApartment.pending || ImagoApartment.grip_active? || ImagoApartment.using_item? ||
      %w[waiting uncertain].include?(ImagoApartment.client.state))
    imago_apartment_update_scene
  end
end

# Keep integer event cells for stock targeting; render the confirmed metric
# NPC position with a fractional visual offset. No client-side physical AI.
if defined?(Game_Event)
  class Game_Event
    alias imago_live_pattern pattern
    def pattern;@imago_walk_pattern.nil? ? imago_live_pattern : @imago_walk_pattern;end
    alias imago_live_screen_x screen_x
    alias imago_live_screen_y screen_y
    def screen_x;imago_live_screen_x+(@imago_render_offset ? @imago_render_offset[0].round : 0);end
    def screen_y;imago_live_screen_y+(@imago_render_offset ? @imago_render_offset[1].round : 0);end
  end
end

if Game_Player.method_defined?(:pattern)
  class Game_Player
    alias imago_use_pattern pattern
    def pattern;ImagoApartment.player_use_pattern || imago_use_pattern;end
  end
end
