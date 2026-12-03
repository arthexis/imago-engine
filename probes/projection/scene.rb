# Separate fixture, not the accepted P0 game.
Graphics.resize_screen(544,416)
root=File.directory?("/Save") ? "/Save/ImagoProjection" : "ImagoProjection"
runtime=File.open(File.join(root,"runtime"),"rb"){|f|f.read(33)}
raise "invalid runtime" unless /\A[0-9a-f]{32}\n\z/.match(runtime)
runtime=runtime.strip
background=Sprite.new
background.bitmap=Bitmap.new(544,416)
background.bitmap.fill_rect(0,0,544,416,Color.new(23,31,43))
background.bitmap.draw_text(0,16,544,32,"IMAGO // SEMANTIC PROJECTION",1)
door=Sprite.new
door.bitmap=Bitmap.new("Graphics/Pictures/intact.png")
door.x,door.y,door.zoom_x,door.zoom_y=208,120,4,4
label=Sprite.new
label.bitmap=Bitmap.new(544,100)
label.y=300
renderer=lambda do |bytes|
  # Load the packaged reviewed image (identical to the checked wire bytes).
  # No arbitrary path or remote image decoding; source asset is fixed.
  next_bitmap=Bitmap.new("Graphics/Pictures/cracked.png")
  old=door.bitmap
  door.bitmap=next_bitmap
  old.dispose
  Graphics.update
end
consumer=ImagoProjection.new(root,runtime,"door.north",IMAGO_ASSET,IMAGO_HASH,renderer)
frame=0
begin
  loop do
    Graphics.update
    Input.update
    break if Input.trigger?(Input::B)
    if frame%15==0
      consumer.poll
      label.bitmap.clear
      label.bitmap.draw_text(0,0,544,30,"World revision #{consumer.revision} | #{consumer.condition.upcase}",1)
      label.bitmap.draw_text(0,32,544,30,"Projection #{consumer.sequence} | #{consumer.error || 'ready'}",1)
    end
    frame+=1
  end
ensure
  [label,door,background].each{|sprite|sprite.bitmap.dispose;sprite.dispose}
end
