# RGSS3 contextual protocol. No eval, Marshal.load or executable wire data.
class ImagoContextClient
  VERBS=%w[open close traverse take read talk operate groundtouch standing crouching sitting lying]
  attr_reader :state,:title,:message,:commands,:revision,:sequence,:target,:map_state,:last_observation
  def initialize(root)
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
    raise "invalid context mode" unless %w[look menu survey tilemenu groundlook groundmenu].include?(mode)
    @target=target;@title="";@commands=[];@message=""
    send_request(mode,0)
  end
  def sync_map
    return false unless @state=="idle"
    @target="map";send_request("sync",0)
  end
  def move_map(direction)
    return false unless @state=="idle" && %w[up down left right].include?(direction)
    @target=direction;send_request("move",@revision)
  end
  def choose(index)
    return false unless @state=="menu" && index.is_a?(Integer) && index>=0 && index<@commands.size
    send_request(@commands[index][0],@revision)
  end
  def cancel
    # An uncertain mutating action cannot be cancelled or repeated with a
    # different sequence. Closing an ordinary result/menu is local only.
    return false if @state=="waiting" || @state=="uncertain"
    @state="idle";@commands=[];@message="";@title="";true
  end
  def send_request(verb,base)
    return false if @state=="uncertain" || @sequence>=999999
    @sequence+=1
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
    m=/\AIMAGOC1 ([0-9a-f]{32}) ([1-9][0-9]{0,5}) ([0-9]{1,9}) (look|menu|message|error|map)\z/.match(lines.shift || "")
    return unless m && m[1]==@runtime && m[2].to_i==@sequence
    rev=m[3].to_i;kind=m[4];return if rev<@revision
    title="";message="";commands=[];map=nil;seen=nil;selected=nil
    if kind=="look" && lines.last && lines.last.start_with?("GROUND ")
      m=/\AGROUND ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127}) ([0-9]) ([0-9])\z/.match(lines.pop)
      raise "bad ground observation" unless m
      seen={:id=>m[1],:cell=>[m[2].to_i,m[3].to_i],:layer=>"terrain",:revision=>rev}
    elsif kind=="look" && lines.last && lines.last.start_with?("SEENM ")
      m=/\ASEENM ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127}) ([0-9]{1,5})\z/.match(lines.pop)
      raise "bad metric observation" unless m && m[2].to_i<=22000
      seen={:id=>m[1],:distance_mm=>m[2].to_i,:revision=>rev}
    elsif kind=="look" && lines.last && lines.last.start_with?("SEEN ")
      m=/\ASEEN ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127}) ([0-9]{1,2})\z/.match(lines.pop)
      raise "bad observation" unless m && m[2].to_i<=17
      seen={:id=>m[1],:tiles=>m[2].to_i,:revision=>rev}
    elsif kind=="menu" && lines.last && lines.last.start_with?("TARGET ")
      m=/\ATARGET ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127})\z/.match(lines.pop)
      raise "bad target" unless m
      selected=m[1]
    end
    if %w[map message error].include?(kind) && lines.last && lines.last.start_with?("MAP ")
      p=/\AMAP ([1-3]) ([0-9]{1,2}) ([0-9]{1,2}) ([01]) ([01]) ([01])(?: ([123]))?\z/.match(lines.pop)
      raise "bad map state" unless p && p[2].to_i<17 && p[3].to_i<13
      map=p.captures.map{|v|v.to_i}
    end
    case kind
    when "map"
      raise "bad map" unless map && lines.empty?
    when "look"
      raise "bad look" unless lines.size==2
      title=decode(lines[0],320);message=decode(lines[1],2304)
    when "menu"
      raise "bad menu" unless lines.size>=1 && lines.size<=8
      title=decode(lines.shift,320)
      lines.each do |line|
        verb,hex=line.split(" ",2)
        raise "bad command" unless VERBS.include?(verb) && !commands.any?{|c|c[0]==verb}
        commands << [verb,decode(hex,80)]
      end
    else
      raise "bad message" unless lines.size==1
      message=decode(lines[0],2304)
    end
    @last_observation=seen if kind=="look"
    @target=selected if selected
    @revision,@title,@message,@commands,@state,@map_state=rev,title,message,commands,kind,map
  rescue Errno::ENOENT
    # Wait for the matching host response.
  rescue StandardError
    # Fail closed on invalid response, retain original request and sequence.
    @state="uncertain"
  end
end
