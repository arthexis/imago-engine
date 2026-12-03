Graphics.resize_screen(544,416)
root=File.directory?("/Save") ? "/Save/ImagoSession" : "ImagoSession"
runtime=File.open(File.join(root,"runtime"),"rb"){|f|f.read(33)}
raise "invalid runtime" unless /\A[0-9a-f]{32}\n\z/.match(runtime)
runtime=runtime.strip
background=Sprite.new
background.bitmap=Bitmap.new(544,416)
background.bitmap.fill_rect(0,0,544,416,Color.new(23,31,43))
background.bitmap.draw_text(0,16,544,32,"IMAGO // SESSION PROJECTION",1)
door=Sprite.new
door.bitmap=Bitmap.new("Graphics/Pictures/intact.png")
door.x,door.y,door.zoom_x,door.zoom_y=208,120,4,4
label=Sprite.new
label.bitmap=Bitmap.new(544,100)
label.y=300
count=0
renderer=lambda do |condition|
  bitmap=Bitmap.new("Graphics/Pictures/"+condition+".png")
  c=bitmap.get_pixel(15,5)
  expected=IMAGO_SENTINELS.fetch(condition)
  unless bitmap.width==32 && bitmap.height==32 && [c.red.to_i,c.green.to_i,c.blue.to_i,c.alpha.to_i]==expected
    bitmap.dispose
    raise "decoded sprite mismatch #{condition}: #{[c.red.to_i,c.green.to_i,c.blue.to_i,c.alpha.to_i].inspect} expected #{expected.inspect}"
  end
  old=door.bitmap;door.bitmap=bitmap;old.dispose;Graphics.update;count+=1
end
consumer=ImagoSessionProjection.new(root,runtime,{},IMAGO_HASHES,renderer)
frame=0
last=nil
begin
  loop do
    Graphics.update;Input.update
    break if Input.trigger?(Input::B)
    if frame%15==0
      consumer.poll
      obs="#{consumer.sequence} #{consumer.revision} #{consumer.condition} #{consumer.error || 'ok'} #{count}\n"
      if obs!=last
        File.open(File.join(root,"observation"),"wb"){|f|f.write(obs)}
        last=obs
      end
      label.bitmap.clear
      label.bitmap.draw_text(0,0,544,30,"World revision #{consumer.revision} | #{consumer.condition.upcase}",1)
      label.bitmap.draw_text(0,32,544,30,"Projection #{consumer.sequence} | #{consumer.error || 'ready'}",1)
    end
    frame+=1
  end
ensure
  [label,door,background].each{|s|s.bitmap.dispose;s.dispose}
end
