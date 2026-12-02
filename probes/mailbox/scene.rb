# Asset-free RGSS3 scene. The door is a visible projection of the mailbox.
Graphics.resize_screen(544, 416)
mailbox = ImagoMailbox.new(File.directory?("/Save") ? "/Save/ImagoMailbox" : "ImagoMailbox")
background = Sprite.new
background.bitmap = Bitmap.new(544, 416)
door = Sprite.new
door.bitmap = Bitmap.new(64, 112)
door.x, door.y = 240, 148
door.z = 1
label = Sprite.new
label.bitmap = Bitmap.new(544, 100)
label.x, label.y, label.z = 0, 310, 2
bg = background.bitmap
bg.fill_rect(0, 0, 544, 416, Color.new(16, 20, 29))
bg.fill_rect(36, 72, 472, 224, Color.new(65, 73, 84))
bg.fill_rect(48, 84, 448, 200, Color.new(34, 44, 53))
bg.draw_text(0, 16, 544, 32, "IMAGO // LIVE MAILBOX PROBE", 1)
frame = 0
last_display = nil
begin
  loop do
    Graphics.update
    Input.update
    break if Input.trigger?(Input::B)
    if frame % 15 == 0
      mailbox.poll
      display = [mailbox.revision, mailbox.door, mailbox.status, mailbox.io_error]
      if display != last_display
        door.bitmap.clear
        if mailbox.door == "open"
          door.bitmap.fill_rect(0, 0, 64, 112, Color.new(23, 46, 40))
          door.bitmap.fill_rect(0, 0, 8, 112, Color.new(91, 199, 143))
          door.bitmap.fill_rect(56, 0, 8, 112, Color.new(91, 199, 143))
        else
          door.bitmap.fill_rect(0, 0, 64, 112, Color.new(149, 87, 58))
          door.bitmap.fill_rect(48, 56, 7, 7, Color.new(236, 193, 94))
        end
        label.bitmap.clear
        label.bitmap.draw_text(0, 0, 544, 26, "Revision #{mailbox.revision} | Door #{mailbox.door.upcase}", 1)
        label.bitmap.draw_text(0, 28, 544, 26, "Mailbox: #{mailbox.io_error || mailbox.status}", 1)
        label.bitmap.draw_text(0, 56, 544, 26, "B: exit", 1)
        last_display = display
      end
    end
    frame += 1
  end
ensure
  [label, door, background].each do |sprite|
    sprite.bitmap.dispose
    sprite.dispose
  end
end
