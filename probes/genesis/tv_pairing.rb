# Explicit lab-only pairing gate. The public launch ID is not a credential.
root=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
launch=File.open(File.join(root,"runtime"),"rb"){|f|f.read(34)}.strip
raise "invalid launch" unless /\A[0-9a-f]{32}\z/.match(launch)
Graphics.resize_screen(544,416)
pair=Sprite.new;pair.bitmap=Bitmap.new(544,416)
pair.bitmap.fill_rect(0,0,544,416,Color.new(25,39,66))
pair.bitmap.draw_text(12,96,520,32,"IMAGO GENESIS / TV LAB",1)
pair.bitmap.draw_text(12,140,520,32,"Approve this launch on gway-001",1)
pair.bitmap.font.size=20
pair.bitmap.draw_text(12,186,520,32,launch,1)
begin
  loop do
    Graphics.update;Input.update
    begin
      approved=File.open(File.join(root,"approved"),"rb"){|f|f.read(33)}
      break if approved==launch
    rescue Errno::ENOENT
    end
    if File.exist?(File.join(root,"unavailable"))
      pair.bitmap.clear
      pair.bitmap.fill_rect(0,0,544,416,Color.new(25,39,66))
      pair.bitmap.draw_text(12,160,520,32,"Lab session unavailable",1)
      pair.bitmap.draw_text(12,205,520,32,"Close this app and start a fresh test.",1)
    end
  end
ensure
  pair.bitmap.dispose;pair.dispose
end
