# Separate RGSS primitive-window fixture. Not stock Scene_Map or map gameplay.
Graphics.resize_screen(544,416)
root=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
client=ImagoContextClient.new(root)
background=Sprite.new
background.bitmap=Bitmap.new(544,416)
background.bitmap.fill_rect(0,0,544,416,Color.new(31,45,61))
background.bitmap.draw_text(0,12,544,30,"IMAGO / CONTEXT",1)
background.bitmap.fill_rect(238,60,68,100,Color.new(158,103,59))
window=Window.new(40,180,464,214)
window.opacity=0
window.contents=Bitmap.new(440,190)
window.z=100
targets=["door.bedroom","book"]
target=0;index=0;last=nil;test_sequence=0
File.open(File.join(root,"ready"),"wb"){|f|f.write("ready\n")}
render=lambda do
  b=window.contents;b.clear
  b.fill_rect(0,0,440,190,Color.new(18,31,54))
  b.fill_rect(0,0,440,3,Color.new(178,193,213))
  b.fill_rect(0,187,440,3,Color.new(178,193,213))
  b.font.size=22
  b.draw_text(14,7,410,28,client.title.empty? ? targets[target] : client.title)
  b.font.size=19
  if client.state=="menu"
    client.commands.each_with_index do |cmd,i|
      b.fill_rect(10,43+i*30,420,29,Color.new(69,99,139)) if i==index
      b.draw_text(24,43+i*30,390,29,cmd[1])
    end
    b.draw_text(14,145,400,30,"No actions") if client.commands.empty?
  elsif client.state=="idle"
    b.draw_text(14,43,410,30,"X: Look   Y: Interact")
  else
    text=client.state=="waiting" ? "..." : client.state=="uncertain" ? "Waiting..." : client.message
    text.split("\n").each_with_index{|line,i|b.draw_text(14,43+i*29,410,29,line)}
  end
  Graphics.update
  obs=[client.sequence,client.revision,client.state,targets[target],client.commands.map{|c|c[0]}.join(","),index].join(" ")+"\n"
  File.open(File.join(root,"observation"),"wb"){|f|f.write(obs)}
end
dispatch=lambda do |key|
  if key=="look" && client.state=="idle";client.start("look",targets[target])
  elsif key=="interact" && client.state=="idle";index=0;client.start("menu",targets[target])
  elsif key=="cancel";client.cancel
  elsif key=="next" && client.state=="idle";target=(target+1)%targets.size
  elsif key=="down" && client.state=="menu" && !client.commands.empty?;index=(index+1)%client.commands.size
  elsif key=="confirm" && client.state=="menu";client.choose(index)
  end
end
begin
  loop do
    Graphics.update;Input.update
    dispatch.call("look") if Input.trigger?(Input::X)
    dispatch.call("interact") if Input.trigger?(Input::Y)
    dispatch.call("cancel") if Input.trigger?(Input::B)
    dispatch.call("confirm") if Input.trigger?(Input::C)
    dispatch.call("next") if Input.trigger?(Input::RIGHT)
    dispatch.call("down") if Input.trigger?(Input::DOWN)
    # Test-only deterministic control, never packaged with stock hook.
    begin
      data=File.open(File.join(root,"fixture-input"),"rb"){|f|f.read(65)}
      m=/\A([1-9][0-9]{0,5}) (look|interact|cancel|next|down|confirm)\n\z/.match(data)
      if m && m[1].to_i==test_sequence+1
        test_sequence+=1;dispatch.call(m[2])
      end
    rescue Errno::ENOENT
    end
    client.poll
    signature=[client.sequence,client.state,client.revision,target,index]
    if signature!=last
      render.call;last=signature
    end
  end
ensure
  window.contents.dispose;window.dispose;background.bitmap.dispose;background.dispose
end
