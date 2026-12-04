# Load after stock VX Ace scripts and context_client.rb, before Main.
# Project-specific opt-in event mapping and mailbox binding are explicit.
module ImagoContext
  LOOK_KEY=ImagoControls::VEIL
  INTERACT_KEY=ImagoControls::THREAD
  class << self
    attr_accessor :client,:event_targets,:pending_mode,:pending_target,:on_result
    def menu_decision(thread_confirms)
      decision=ImagoControls.decision
      thread_confirms && decision==:expand ? :continue : decision
    end
    def facing_target
      return nil unless @client && @event_targets
      return nil if $game_player.moving? || $game_map.interpreter.running? || $game_message.busy?
      player=$game_player
      if defined?(ImagoAim) && ImagoApartment.period? && (d=ImagoAim::DELTAS[ImagoAim.direction(player)])
        x,y=player.x+d[0],player.y+d[1]
      else
        x=$game_map.round_x_with_direction(player.x,player.direction)
        y=$game_map.round_y_with_direction(player.y,player.direction)
      end
      targets=$game_map.events_xy(x,y).select{|e| (e.normal_priority? || %w[book table crate wristwatch water.bottle food.packet water.glass neighbor.jug water.dispenser].include?(@event_targets[[$game_map.map_id,e.id]])) && !e.instance_variable_get(:@erased) && !e.instance_variable_get(:@imago_hidden)}
      ids=targets.map{|e|@event_targets[[$game_map.map_id,e.id]]}.compact.uniq
      # Small through-events (e.g. a book on the floor) may share the player tile.
      # Facing targets have priority; ambiguous targets are never guessed.
      if ids.empty?
        local=$game_map.events_xy($game_player.x,$game_player.y).select{|e| (e.normal_priority? || %w[book table crate wristwatch water.bottle food.packet water.glass neighbor.jug water.dispenser].include?(@event_targets[[$game_map.map_id,e.id]])) && e.through && !e.instance_variable_get(:@erased) && !e.instance_variable_get(:@imago_hidden)}
        ids=local.map{|e|@event_targets[[$game_map.map_id,e.id]]}.compact.uniq
      end
      ids.size==1 ? ids.first : nil
    end
  end
end

class Window_ImagoContextCommands < Window_Command
  def initialize(entries,thread_confirms=false)
    @entries=entries;@thread_confirms=thread_confirms
    super(0,0)
  end
  def window_width; @entries.any?{|e|e[0].start_with?("visit_")} ? 320 : 200; end
  def visible_line_number;[item_max,8].min;end
  def make_command_list
    @entries.each{|entry|add_command(entry[1],entry[0].to_sym)}
    add_command("Cancel",:cancel)
  end
  # Keep stock cursor movement, but never let stock C/B invert the polarities.
  def process_handling
    return unless open? && active
    case ImagoContext.menu_decision(@thread_confirms)
    when :cancel
      Sound.play_cancel;call_handler(:cancel)
    when :continue
      process_ok
    when :expand
      call_handler(:expand)
    when :inspect
      call_handler(:inspect)
    end
  end
end

class Window_ImagoContextText < Window_Base
  def initialize(title,message,words=[],focus=0)
    super(0,Graphics.height-144,Graphics.width,144)
    @words=Array(words);@focus=focus
    # Literal text; do not invoke draw_text_ex escape processing.
    lines=[]
    message.split("\n").each do |paragraph|
      line=""
      paragraph.split(/\s+/).each do |word|
        test=line.empty? ? word : line+" "+word
        if !line.empty? && text_size(test).width>contents.width
          lines << line;line=word
        else
          line=test
        end
      end
      lines << line
    end
    draw_text(0,0,contents.width,line_height,title) unless title.empty?
    @lines=lines;@offset=0;@title=title;draw_page
  end
  def draw_page
    contents.clear
    y=0
    unless @title.empty?
      draw_text(0,y,contents.width,line_height,@title);y+=line_height
    end
    count=[(contents.height-y)/line_height,1].max
    (@lines[@offset,count] || []).each do |line|
      unless @words.empty?
        x=0
        # Literal segments only. Never interpret text as RGSS escape codes.
        line.scan(/\s+|\S+/).each do |part|
          token=part.gsub(/\A[^A-Za-z0-9_]+|[^A-Za-z0-9_]+\z/,"")
          index=@words.index(token)
          change_color(index.nil? ? normal_color : index==@focus ? Color.new(255,216,126) : Color.new(190,150,79))
          w=text_size(part).width
          draw_text(x,y,w+4,line_height,part)
          contents.fill_rect(x,y+line_height-2,w,1,Color.new(255,216,126)) if index==@focus && !@words.empty?
          x+=w
        end
        change_color(normal_color)
      else
        draw_text(0,y,contents.width,line_height,line)
      end
      y+=line_height
    end
  end
  def focus_word(index)
    @focus=index
    # Keep the selected narrative term visible even across wrapped pages.
    word=@words[index]
    line=@lines.index{|s|s.split(/[^A-Za-z0-9_]+/).include?(word)} if word
    if line
      count=[(contents.height-(@title.empty? ? 0 : line_height))/line_height,1].max
      @offset=(line/count)*count unless line>=@offset && line<@offset+count
    end
    draw_page
  end
  def advance
    count=[(contents.height-(@title.empty? ? 0 : line_height))/line_height,1].max
    return false if @offset+count>=@lines.size
    @offset+=count;draw_page;true
  end
end

class Window_ImagoContextNote < Window_Base
  def initialize(title,message)
    # A separate upper panel leaves the original dialogue visible below.
    width=[Graphics.width-32,480].min
    height=[Graphics.height-152,160].min
    super(Graphics.width-width-8,8,width,height)
    self.z=250
    contents.font.size=18
    draw_text(0,0,contents.width,line_height,title)
    words=message.split(/\s+/)
    lines=[];line=""
    words.each do |word|
      trial=line.empty? ? word : line+" "+word
      if !line.empty? && text_size(trial).width>contents.width
        lines<<line;line=word
      else
        line=trial
      end
    end
    lines<<line unless line.empty?
    # Single panel, never scroll. The host bounds authored note length.
    available=[contents.height-line_height,1].max
    step=[line_height,available/[lines.size,1].max].min
    contents.font.size=[contents.font.size,step-2].min if step<line_height
    lines.each_with_index{|s,i|draw_text(0,line_height+i*step,contents.width,step,s)}
  end
end

class Scene_ImagoContext < Scene_MenuBase
  def start
    super
    @client=ImagoContext.client
    @thread_confirms=ImagoContext.pending_mode=="menu" && ImagoContext.pending_target!="inner"
    @exit_requested=false;@preview=nil
    @client.start(ImagoContext.pending_mode,ImagoContext.pending_target)
    @last=nil;refresh
  end
  def refresh
    @commands.dispose if @commands && !@commands.disposed?
    @commands=nil
    if @client.overlay_dialogue && @dialogue_parent && %w[waiting uncertain detail dialogue].include?(@client.state)
      if @client.state=="detail"
        @overlay.dispose if @overlay && !@overlay.disposed?
        @overlay=Window_ImagoContextNote.new(@client.title,@client.message)
        @last=@client.state;return
      elsif %w[waiting uncertain].include?(@client.state)
        @last=@client.state;return
      elsif @client.resumed_dialogue
        @overlay.dispose if @overlay && !@overlay.disposed?
        @overlay=nil;@details.focus_word(@client.focus)
        @last=@client.state;return
      end
    end
    @overlay.dispose if @overlay && !@overlay.disposed?
    @overlay=nil;@dialogue_parent=false
    @details.dispose if @details && !@details.disposed?
    @details=nil
    case @client.state
    when "menu"
      @commands=Window_ImagoContextCommands.new(@client.commands,@thread_confirms)
      @client.commands.each_with_index{|entry,i|@commands.set_handler(entry[0].to_sym,lambda{choose(i)})}
      @commands.set_handler(:cancel,method(:finish))
      @commands.set_handler(:expand,lambda{expand(false)})
      @commands.set_handler(:inspect,lambda{expand(true)})
      @commands.activate
      if @client.commands.any?{|entry|entry[0]=="visit_invite"}
        @details=Window_ImagoContextText.new("Neighbor",@client.title)
      end
    when "dialogue","detail"
      @details=Window_ImagoContextText.new(@client.title,@client.message,@client.words,@client.focus)
      @dialogue_parent=@client.overlay_dialogue && @client.state=="dialogue"
    when "look","message","error"
      @details=Window_ImagoContextText.new(@client.title,@client.message)
      if %w[message error].include?(@client.state) && ImagoContext.on_result
        ImagoContext.on_result.call(@client.target,@client.revision)
      end
    else
      @details=Window_ImagoContextText.new("",@client.state=="uncertain" ? "Waiting for confirmation..." : "...")
    end
    @last=@client.state
  end
  def choose(i)
    @preview=nil
    @client.choose(i);refresh
  end
  def expand(inspect)
    i=@commands.index
    return unless i && i>=0
    entry=@client.commands[i]
    return finish unless entry
    if @client.memory_menu?
      Sound.play_ok;@client.memory_select(i,inspect);refresh;return
    end
    if !inspect && ImagoControls.navigates?(entry[0])
      Sound.play_ok;choose(i);return
    end
    # X inspects the selected affordance; Y opens its decision layer.
    # Preview does not change the world. Commit from the appropriate menu.
    @preview=[i,inspect]
    @commands.deactivate
    explanation=ImagoControls.description(entry[0])
    @details=Window_ImagoContextText.new(entry[1],explanation)
  end
  def finish
    @preview=nil
    if %w[dialogue detail].include?(@client.state)
      @exit_requested=true
      @client.dialogue_action(:cancel);refresh;return
    end
    if @client.cancel
      return_scene
    else
      # Dagger requests exit, not rollback of an uncertain committed action.
      @exit_requested=true
    end
  end
  def update
    was_preview=!!@preview
    was_text=%w[look message error].include?(@client.state)
    was_dialogue=%w[dialogue detail].include?(@client.state)
    super
    if %w[waiting uncertain].include?(@client.state) && ImagoControls.decision==:cancel
      @exit_requested=true
    end
    @client.poll
    if @client.state!=@last
      return finish if @client.state=="ended"
      refresh
      # Refresh reconciles confirmed projection before an interrupted exit.
      return finish if @exit_requested && !%w[waiting uncertain].include?(@client.state)
      return
    end
    if was_dialogue && %w[dialogue detail].include?(@client.state)
      decision=ImagoControls.decision
      if decision.nil?
        delta=Input.trigger?(Input::LEFT) ? -1 : Input.trigger?(Input::RIGHT) ? 1 : 0
        if delta!=0 && @client.focus_word(delta)
          @details.focus_word(@client.focus);Sound.play_cursor
        end
      end
      case decision
      when :cancel
        Sound.play_cancel;finish
      when :continue
        Sound.play_ok
        if (@client.overlay_dialogue && @client.state=="detail") || !@details.advance
          @client.dialogue_action(:continue);refresh
        end
      when :inspect,:expand
        if @client.overlay_dialogue && @client.state=="dialogue" && decision==:expand && @client.focus>=@client.words.size && @details.advance
          Sound.play_ok;return
        end
        if @client.dialogue_action(decision)
          Sound.play_ok;refresh
        end
      end
    elsif was_preview && @preview
      case ImagoContext.menu_decision(@thread_confirms)
      when :cancel
        Sound.play_cancel;finish
      when :continue
        Sound.play_ok;choose(@preview[0])
      end
    elsif was_text && %w[look message error].include?(@client.state)
      case ImagoContext.menu_decision(@thread_confirms)
      when :cancel
        Sound.play_cancel;finish
      when :continue
        Sound.play_ok
        unless @details.advance
          @client.return_memories ? refresh : finish
        end
      when :expand
        if @client.return_memories
          refresh
        elsif @client.state=="look"
          target=@client.target=="inventory" ? "inner" : @client.target
          if @client.cancel
            @client.start("menu",target);refresh
          end
        end
      end
    end
  end
end

class Scene_Map
  if method_defined?(:update_call_menu)
    alias imago_context_native_menu update_call_menu
    def update_call_menu
      return if ImagoContext.client
      imago_context_native_menu
    end
  end
  alias imago_context_update_scene update_scene
  def update_scene
    imago_context_update_scene
    return if scene_changing? || !ImagoContext.client || ImagoContext.client.state!="idle"
    return if $game_player.moving? || $game_map.interpreter.running? || $game_message.busy?
    decision=ImagoControls.decision
    if decision==:cancel
      if defined?(ImagoApartment)
        if ImagoApartment.period? && ImagoApartment.resting?
          ImagoApartment.stand_quick
        elsif ImagoApartment.hand_loaded?
          ImagoApartment.drop_hand
        end
      end
      return
    end
    if defined?(ImagoAim) && ImagoApartment.period?
      floor=ImagoAim.ground_look(decision)
      if floor
        ImagoContext.pending_mode="look";ImagoContext.pending_target=floor
        SceneManager.call(Scene_ImagoContext);return
      end
      return if ImagoAim.ground?
    end
    if decision==:continue
      ImagoContext.pending_mode="menu";ImagoContext.pending_target="inner"
      SceneManager.call(Scene_ImagoContext);return
    end
    mode=decision==:inspect ? "look" : decision==:expand ? "menu" : nil
    return unless mode
    ray=mode=="look" && defined?(ImagoAim) && ImagoApartment.period? && ImagoAim.ray($game_player)
    target=ray ? "aim.ray#{ray}" : ImagoContext.facing_target
    if mode=="menu" && defined?(ImagoApartment) && ImagoApartment.extended?
      target="self" if ImagoApartment.resting? || (!target && !ImagoApartment.period?)
    end
    return unless target
    ImagoContext.pending_mode=mode;ImagoContext.pending_target=target
    SceneManager.call(Scene_ImagoContext)
  end
end
