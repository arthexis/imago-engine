# Projection only. The floor painting follows the same tile-space camera,
# even when the 18 m landing scrolls below the initial viewport.
class Game_Map
  alias imago_other_parallax_ox parallax_ox
  alias imago_other_parallax_oy parallax_oy
  def parallax_ox(bitmap)
    @parallax_name.to_s.start_with?("ImagoCutaway") ? (display_x * 32).round : imago_other_parallax_ox(bitmap)
  end
  def parallax_oy(bitmap)
    @parallax_name.to_s.start_with?("ImagoCutaway") ? (display_y * 32).round : imago_other_parallax_oy(bitmap)
  end
end

class Game_Event
  alias imago_fixed_screen_x screen_x
  alias imago_fixed_screen_y screen_y
  def screen_x
    offset = IMAGO_FIXED_OFFSETS[[@map_id, @id]]
    imago_fixed_screen_x + (offset ? offset[0] : 0)
  end
  def screen_y
    offset = IMAGO_FIXED_OFFSETS[[@map_id, @id]]
    imago_fixed_screen_y + (offset ? offset[1] : 0)
  end
end
