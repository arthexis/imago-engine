# Projection only. The floor painting follows the same tile-space camera,
# even when the 18 m landing scrolls below the initial viewport.
class Game_Map
  alias imago_other_parallax_ox parallax_ox
  alias imago_other_parallax_oy parallax_oy
  def imago_camera_x
    @parallax_name.to_s.start_with?("ImagoCutaway") ? IMAGO_CAMERA_X.fetch(map_id,0) : 0
  end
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
    imago_fixed_screen_x + $game_map.imago_camera_x + (offset ? offset[0] : 0)
  end
  def screen_y
    offset = IMAGO_FIXED_OFFSETS[[@map_id, @id]]
    imago_fixed_screen_y + (offset ? offset[1] : 0)
  end
end

# Stock RPG Maker positions a sprite at (0.5,1.0) of its tile. The 0.6 m
# standing body's actual centre/front edge is (0.3,0.6), so its feet could
# look like they entered a wall even when the engine stopped correctly.
module ImagoPeriodFeet
  X=((0.3-0.5)*32).round
  Y=((0.6-1.0)*32).round
end

class Game_Player
  alias imago_period_feet_x screen_x
  alias imago_period_feet_y screen_y
  alias imago_period_resting_z screen_z
  def imago_period_body_offset
    return [0,0] unless ImagoApartment.period?
    return IMAGO_LYING_OFFSET if ImagoApartment.lying?
    return IMAGO_SEAT_OFFSET if ImagoApartment.seated?
    return [0,0] if ImagoApartment.resting?
    [ImagoPeriodFeet::X,ImagoPeriodFeet::Y]
  end
  def screen_x
    imago_period_feet_x + $game_map.imago_camera_x + imago_period_body_offset[0]
  end
  def screen_y
    imago_period_feet_y + imago_period_body_offset[1]
  end
  def screen_z
    # The body overlaps its support deliberately; draw it above the furniture.
    imago_period_resting_z + (ImagoApartment.period? && ImagoApartment.resting? ? 1 : 0)
  end
end
