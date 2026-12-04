# RGSS3 contextual protocol. No eval, Marshal.load or executable wire data.
class ImagoContextClient
  VERBS=%w[open close traverse take read eat drink refill talk operate sit lie stand crouch under place_book posture inventory memories drop_auto pour_glass visit_request visit_invite visit_fetch visit_refuse visit_return visit_dismiss]
  attr_reader :state,:title,:message,:commands,:revision,:sequence,:target,:map_state,:word,:words,:focus,:overlay_dialogue,:resumed_dialogue,:carrying,:manipulation,:live,:supplies,:refills,:memories,:period,:last_verb
  def valid_cell?(mid,x,y,metric=false)
    sizes=@period ? [[4,8],[5,8],[3,18]] : [[4,5],[5,5],[3,5]]
    return false unless mid>=1 && mid<=3
    w,h=sizes[mid-1];scale=metric ? 1000 : 1
    x>=5*scale && x<(5+w)*scale && y>=3*scale && y<(3+h)*scale
  end
  def initialize(root,extended=false,audio=false,dialogues=false,multiple=false,overlay=false,carrying=false,manipulation=false,live=false,supplies=false,refills=false,memories=false,period=false)
    @period=period;memories=memories || period
    @memories=memories;refills=refills || memories
    @refills=refills;supplies=supplies || refills
    @supplies=supplies;live=live || supplies
    @live=live;manipulation=manipulation || live
    @manipulation=manipulation;carrying=carrying || manipulation
    @carrying=carrying;overlay=overlay || carrying
    @overlay_dialogue=overlay;@resumed_dialogue=false;@return_focus=nil;@resume_pending=false
    @extended=extended || audio || dialogues || multiple || overlay
    @audio=audio || dialogues || multiple || overlay
    @dialogues=dialogues || multiple || overlay;@multiple=multiple || overlay;@word=nil;@words=[];@focus=0
    ImagoAudio.reset if @audio
    @root=root
    @runtime=File.open(File.join(root,"runtime"),"rb"){|f|f.read(34)}
    raise "invalid context runtime" unless /\A[0-9a-f]{32}\n\z/.match(@runtime)
    @runtime=@runtime.strip
    @sequence,@revision=0,0
    @state="idle";@commands=[];@title="";@message="";@map_state=nil
  end
  def start(mode,target)
    return false unless @state=="idle"
    raise "invalid context target" unless /\A[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\z/.match(target)
    raise "invalid context mode" unless %w[look menu].include?(mode)
    @target=target;@title="";@commands=[];@message=""
    send_request(mode,0)
  end
  def sync_map
    return false unless @state=="idle"
    @target=@period ? "map13" : @memories ? "map12" : @refills ? "map11" : @supplies ? "map10" : @live ? "map9" : @manipulation ? "map8" : @carrying ? "map7" : @overlay_dialogue ? "map6" : @multiple ? "map5" : @dialogues ? "map4" : @audio ? "map3" : @extended ? "map2" : "map";send_request("sync",0)
  end
  def pulse
    return false unless @live && @state=="idle"
    @target=@period ? "map13" : @memories ? "map12" : @refills ? "map11" : @supplies ? "map10" : "map9";send_request("pulse",@revision)
  end
  def move_map(direction)
    return false unless @state=="idle" && %w[up down left right].include?(direction)
    @target=direction;send_request("move",@revision)
  end
  def slide_map(id,direction)
    return false unless @manipulation && @state=="idle" && id=="chair" && %w[up down left right].include?(direction)
    @target=id+":"+direction;send_request("slide",@revision)
  end
  def stand_quick
    return false unless @period && @state=="idle"
    @target="self";send_request("stand",@revision)
  end
  def drop_hand
    return false unless @carrying && @state=="idle"
    @target="self";send_request("drop_held",@revision)
  end
  def memory_menu?
    @memories && @state=="menu" && /\Amemories(?:\.[0-9]{1,6})?\z/.match(@target)
  end
  def memory_select(index,inspect=false)
    return false unless memory_menu? && index.is_a?(Integer) && index>=0 && index<@commands.size
    verb=@commands[index][0]
    if /\Amemory:[0-9]{1,2}\z/.match(verb)
      @target="memory."+verb.split(":")[1]
      return send_request(inspect ? "memory_peek" : "memory_recall",@revision)
    elsif /\Amempage:[0-9]{1,6}\z/.match(verb)
      @target="memories."+verb.split(":")[1]
      return send_request("menu",0)
    end
    false
  end
  def return_memories
    return false unless @memories && %w[look message].include?(@state) && %w[memory_peek memory_recall].include?(@last_verb)
    @target="memories";send_request("menu",0)
  end
  def choose(index)
    return false unless @state=="menu" && index.is_a?(Integer) && index>=0 && index<@commands.size
    return memory_select(index) if memory_menu?
    verb=@commands[index][0]
    if @memories && @target=="inner" && verb=="memories"
      @target="memories";return send_request("menu",0)
    end
    if @carrying && @target=="inventory" && verb.start_with?("item:")
      @target=verb[5..-1];return send_request("menu",0)
    end
    if %w[posture inventory].include?(verb)
      return false unless @extended && @target=="inner"
      @target=verb=="posture" ? "self" : "inventory"
      return send_request(verb=="posture" || @carrying ? "menu" : "look",0)
    end
    @target="self" if %w[stand crouch].include?(verb)
    send_request(verb,@revision)
  end
  def dialogue_action(decision)
    return false unless @dialogues && %w[dialogue detail].include?(@state)
    if @overlay_dialogue
      if @state=="detail"
        return false unless [:cancel,:continue,:expand].include?(decision)
        decision=:continue if decision==:expand
        @resume_pending=decision==:continue
      elsif decision==:expand && @focus>=@words.size
        decision=:continue
      elsif decision==:expand || decision==:inspect
        @return_focus=decision==:expand ? @focus+1 : @focus
      end
    end
    verb={:cancel=>"dialogue_interrupt",:continue=>"dialogue_next",
          :inspect=>"dialogue_observe",:expand=>"dialogue_thread"}[decision]
    return false unless verb
    return false if @state=="detail" && decision==:inspect
    return false if decision==:expand && @words.empty?
    @target=decision==:expand && @multiple ? "active."+@focus.to_s : "active"
    send_request(verb,@revision)
  end
  def focus_word(delta)
    return false unless @multiple && %w[dialogue detail].include?(@state)
    if @overlay_dialogue
      return false unless @state=="dialogue" && !@words.empty?
      @focus=(@focus+delta)%(@words.size+1)
    else
      return false unless @words.size>1
      @focus=(@focus+delta)%@words.size
    end
    true
  end
  def cancel
    # An uncertain mutating action cannot be cancelled or repeated with a
    # different sequence. Closing an ordinary result/menu is local only.
    return false if @state=="waiting" || @state=="uncertain"
    @state="idle";@commands=[];@message="";@title="";@word=nil;@words=[];@focus=0;@return_focus=nil;@resume_pending=false;@resumed_dialogue=false;true
  end
  def send_request(verb,base)
    return false if @state=="uncertain" || @sequence>=999999
    @sequence+=1;@last_verb=verb
    @request="IMAGOC1 #{@runtime} #{@sequence} #{base} #{verb} #{@target}\n"
    @state="waiting";@wait_frames=0;@map_state=nil
    File.open(File.join(@root,"request"),"wb"){|f|f.write(@request)}
    true
  end
  def decode(hex,limit)
    raise "invalid text" unless hex && hex.size<=limit*2 && /\A(?:[0-9a-f]{2})+\z/.match(hex)
    text=[hex].pack("H*").force_encoding("UTF-8")
    raise "invalid UTF-8" unless text.valid_encoding?
    text
  end
  def poll
    return unless @state=="waiting" || @state=="uncertain"
    @wait_frames+=1
    @state="uncertain" if @wait_frames>600
    data=File.open(File.join(@root,"response"),"rb"){|f|f.read(8193)}
    return unless data && data.bytesize<=8192 && data.end_with?("\n")
    lines=data.split("\n")
    m=/\AIMAGOC1 ([0-9a-f]{32}) ([1-9][0-9]{0,5}) ([0-9]{1,9}) (look|menu|message|error|map|dialogue|detail|ended)\z/.match(lines.shift || "")
    return unless m && m[1]==@runtime && m[2].to_i==@sequence
    rev=m[3].to_i;kind=m[4];return if rev<@revision
    title="";message="";commands=[];map=nil;audio=nil;word=nil;words=[]
    if @audio
      a=/\AAUDIO ([a-z_]+) ([a-z_]+)\z/.match(lines.pop || "")
      raise "bad audio state" unless a && ImagoAudio.valid?(a[1],a[2])
      audio=a.captures
    end
    if %w[map message error].include?(kind) && lines.last && lines.last.start_with?("MAP ")
      raw=lines.pop
      pattern=@extended ? /\AMAP ([1-3]) ([0-9]{1,2}) ([0-9]{1,2}) ([01]) ([01]) ([01]) ([0-3]) ([0-3]) ([0-9]{1,2}) ([0-9]{1,2}) ([01])\z/ : /\AMAP ([1-3]) ([0-9]{1,2}) ([0-9]{1,2}) ([01]) ([01]) ([01])\z/
      if @period
        period_fields=/ ((?:[0-3] [0-9]{1,2} [0-9]{1,2} ){2}[01])\z/.match(raw)
        raise "bad period state" unless period_fields
        period_values=period_fields[1].split.map{|v|v.to_i}
        period_values[0,6].each_slice(3) do |mid,x,y|
          raise "bad period item" unless mid==0 ? [x,y]==[0,0] : valid_cell?(mid,x,y)
        end
        raw=raw[0...period_fields.begin(0)]
      end
      if @refills
        refill_fields=/ ([0-3]) ([0-9]{1,2}) ([0-9]{1,2}) ([0-3])\z/.match(raw)
        raise "bad refill state" unless refill_fields
        refill_values=refill_fields.captures.map{|v|v.to_i}
        mid,x,y,action=refill_values
        raise "bad dispenser cell" unless mid==0 ? [x,y]==[0,0] : (mid==(@period ? 2 : 3) && valid_cell?(mid,x,y))
        raw=raw[0...refill_fields.begin(0)]
      end
      if @supplies
        supply_fields=/ ((?:[0-3] [0-9]{1,2} [0-9]{1,2} ){2}[0-3] [0-9]{1,2} [0-9]{1,2})\z/.match(raw)
        raise "bad supply state" unless supply_fields
        supply_values=supply_fields[1].split.map{|v|v.to_i}
        supply_values.each_slice(3) do |mid,x,y|
          raise "bad supply cell" unless mid==0 ? [x,y]==[0,0] : valid_cell?(mid,x,y)
        end
        raw=raw[0...supply_fields.begin(0)]
      end
      if @live
        live_fields=/ ([0-9]{1,13}) ([0-3]) ([0-9]{1,5}) ([0-9]{1,5}) ([0-3])\z/.match(raw)
        raise "bad live state" unless live_fields
        live_values=live_fields.captures.map{|v|v.to_i}
        minute,nm,nx,ny,ns=live_values
        raise "bad NPC state" unless minute<=1000000000000 && (nm==0 ? [nx,ny,ns]==[0,0,0] : valid_cell?(nm,nx,ny,true))
        raw=raw[0...live_fields.begin(0)]
      end
      if @manipulation
        chair=/ ([0-9]{1,2}) ([0-9]{1,2})\z/.match(raw)
        raise "bad chair state" unless chair
        chair_values=chair.captures.map{|v|v.to_i}
        raise "bad chair cell" unless valid_cell?(2,*chair_values)
        raw=raw[0...chair.begin(0)]
      end
      if @carrying
        extra=/ ([01]) ([0-3]) ([0-9]{1,2}) ([0-9]{1,2})\z/.match(raw)
        raise "bad carrying state" unless extra
        extra_values=extra.captures.map{|v|v.to_i}
        raw=raw[0...extra.begin(0)]
        raise "bad crate state" unless extra_values[2]<17 && extra_values[3]<(@period ? 24 : 13) &&
          (extra_values[1]>0 || extra_values[2,2]==[0,0]) && !(extra_values[0]==1 && extra_values[1]>0)
      end
      p=pattern.match(raw)
      raise "bad map state" unless p && p[2].to_i<17 && p[3].to_i<(@period ? 24 : 13)
      map=p.captures.map{|v|v.to_i}
      raise "bad period player cell" if @period && !valid_cell?(map[0],map[1],map[2])
      if @extended
        raise "bad book state" unless map[8]<17 && map[9]<(@period ? 24 : 13) && ((map[5]==0 && map[7,4]==[0,0,0,0]) || (map[5]==1 && map[7]>0))
      end
      map.concat(extra_values) if @carrying
      map.concat(chair_values) if @manipulation
      if @live
        raise "foreign room NPC" unless live_values[1]==0 || live_values[1]==map[0]
        map.concat(live_values)
      end
      if @supplies
        supply_values.each_slice(3){|mid,x,y|raise "foreign supply" unless mid==0 || mid==map[0]}
        map.concat(supply_values)
      end
      if @refills
        raise "foreign dispenser" unless refill_values[0]==0 || refill_values[0]==map[0]
        raise "hidden NPC action" if map[18]==0 && refill_values[3]!=0
        map.concat(refill_values)
      end
      if @period
        period_values[0,6].each_slice(3){|mid,x,y|raise "foreign period item" unless mid==0 || mid==map[0]}
        raise "hidden visitor load" if map[18]==0 && period_values[6]!=0
        map.concat(period_values)
      end
    end
    case kind
    when "map"
      raise "bad map" unless map && lines.empty?
    when "dialogue","detail"
      raise "unexpected dialogue" unless @dialogues
      if @multiple
        token=/\AWORDS (-|[0-9a-f]+(?: [0-9a-f]+){0,3})\z/.match(lines.pop || "")
        raise "bad dialogue words" unless token
        words=token[1]=="-" ? [] : token[1].split(" ").map{|v|decode(v,80)}
        raise "duplicate dialogue word" unless words.uniq==words
      elsif kind=="dialogue"
        token=/\AWORD (-|[0-9a-f]+)\z/.match(lines.pop || "")
        raise "bad dialogue word" unless token
        word=decode(token[1],80) unless token[1]=="-"
        words=[word] if word
      end
      raise "bad dialogue" unless lines.size==2
      title=decode(lines[0],320);message=decode(lines[1],2304)
      literal=message.split(/[^A-Za-z0-9_]+/)
      raise "unmatched dialogue word" unless words.all?{|v|literal.include?(v)}
      raise "nonterminal context note" if @overlay_dialogue && kind=="detail" && (!words.empty? || message.size>180 || message.include?("\n"))
      word=words.first
    when "ended"
      raise "bad dialogue end" unless @dialogues && lines.size==1
      message=decode(lines[0],2304)
    when "look"
      raise "bad look" unless lines.size==2
      title=decode(lines[0],320);message=decode(lines[1],2304)
    when "menu"
      raise "bad menu" unless lines.size>=1 && lines.size<=(@memories && /\Amemories(?:\.[0-9]{1,6})?\z/.match(@target) ? 15 : @carrying && @target=="inventory" ? 17 : 8)
      title=decode(lines.shift,320)
      lines.each do |line|
        verb,hex=line.split(" ",2)
        item=@carrying && @target=="inventory" && /\Aitem:[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\z/.match(verb || "")
        memory=@memories && /\Amemories(?:\.[0-9]{1,6})?\z/.match(@target) && /\A(?:memory:[0-9]{1,2}|mempage:[0-9]{1,6})\z/.match(verb || "")
        raise "bad command" unless (VERBS.include?(verb) || item || memory) && !commands.any?{|c|c[0]==verb}
        commands << [verb,decode(hex,80)]
      end
    else
      raise "bad message" unless lines.size==1
      message=decode(lines[0],2304)
    end
    @resumed_dialogue=@overlay_dialogue && @resume_pending && kind=="dialogue"
    focus=@resumed_dialogue ? [@return_focus || 0,words.size].min : 0
    if kind!="detail"
      @return_focus=nil;@resume_pending=false
    end
    @revision,@title,@message,@commands,@state,@map_state,@word,@words,@focus=rev,title,message,commands,kind,map,word,words,focus
    ImagoAudio.apply(*audio) if audio
  rescue Errno::ENOENT
    # Wait for the matching host response.
  rescue StandardError
    # Fail closed on invalid response, retain original request and sequence.
    @state="uncertain"
  end
end
