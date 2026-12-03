# Adapter-only checks, same native protocol as the real stock project.
require_relative "test_stock_hook"
class StockHookTest
  def test_posture_projection_and_movement_gate
    ImagoApartment.project([1,6,5,0,0,1,2])
    assert_equal 2,ImagoApartment.posture
    ImagoApartment.step($game_player,6)
    assert_equal 1,@client.sequence
    ImagoApartment.project([1,6,5,0,0,1,1])
    assert_equal 1,ImagoApartment.posture
    ImagoApartment.step($game_player,6)
    assert_equal 2,@client.sequence
    respond(2,2,"map","MAP 1 7 5 0 0 1 1")
    ImagoApartment.update($game_player)
    assert_equal [7,5,1],[$game_player.x,$game_player.y,$game_player.moved]
    assert_equal 1,ImagoApartment.posture
    ImagoApartment.project([1,7,5,0,0,1])
    assert_equal 0,ImagoApartment.posture
  end
end
