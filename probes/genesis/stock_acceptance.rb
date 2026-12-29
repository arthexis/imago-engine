# Test-only logical input injection and render observations. Not in normal package.
# Calls actual stock Scene_Map, Game_Player and Window_Selectable input handlers.
module ImagoAcceptance
  ROOT=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
  KEYS={"look"=>ImagoControls::VEIL,"interact"=>ImagoControls::THREAD,
        "cancel"=>ImagoControls::DAGGER,"confirm"=>ImagoControls::CUP,
        "up"=>Input::UP,"down"=>Input::DOWN,"left"=>Input::LEFT,"right"=>Input::RIGHT}
  DIRS={"up"=>8,"down"=>2,"left"=>4,"right"=>6}
  class << self
    attr_reader :key,:direction,:serial
    attr_accessor :normal_update
    def clear_input;@key=nil;@direction=0;end
    def begin_update;@normal_update=true;@injected=false;end
    def end_update;@normal_update=false;end
    def input_update
      clear_input
      if @normal_update && !@injected
        @injected=true;poll
      end
      @released_serial=@serial||0 unless @key
    end
    def poll
      clear_input;@serial||=0
      raw=File.open(File.join(ROOT,"fixture-input"),"rb"){|f|f.read(65)}
      m=/\A([1-9][0-9]{0,5}) (look|interact|cancel|confirm|up|down|left|right)\n\z/.match(raw)
      if m && m[1].to_i==@serial+1
        @serial+=1;@key=KEYS[m[2]];@direction=DIRS[m[2]]||0
        @sample_frame=Graphics.frame_count
      end
    rescue Errno::ENOENT
    end
    def observe
      return unless $game_map && $game_player && ImagoApartment.client
      c=ImagoApartment.client
      scene=SceneManager.scene
      return unless scene
      window=scene.instance_variable_get(:@commands)
      index=window && !window.disposed? ? window.index : -1
      data=[@serial||0,c.sequence,c.revision,scene.class.to_s,c.state,$game_map.map_id,$game_player.x,
        $game_player.y,$game_player.direction,$game_player.moving? ? 1 : 0,
        ImagoApartment.blocked ? 1 : 0,c.commands.map{|x|x[0]}.join(",").empty? ? "-" : c.commands.map{|x|x[0]}.join(","),index,
        $game_self_switches[[1,1,"A"]] ? 1 : 0,$game_self_switches[[1,2,"A"]] ? 1 : 0,
        scene.instance_variable_get(:@preview) ? 1 : 0,
        ImagoApartment.seated? ? 2 : ImagoApartment.lying? ? 3 : ImagoApartment.crouched? ? 1 : 0,
        ImagoApartment.pending ? 1 : 0,$game_player.transfer? ? 1 : 0,
        ImagoApartment.grip_active? ? 1 : 0,ImagoApartment.portal_input_active? ? 1 : 0,(@released_serial||0)].join(" ")
      if data!=@last
        # Preserve change-only publication: frame evidence must not introduce
        # a write on every render frame or perturb short-input timing.
        tmp=File.join(ROOT,"observation.tmp")
        File.open(tmp,"wb"){|f|f.write(data+" "+Graphics.frame_count.to_s+" "+(@sample_frame||0).to_s+"\n")}
        File.rename(tmp,File.join(ROOT,"observation"))
        @last=data
      end
    end
  end
end
module Input
  class << self
    alias imago_accept_update update
    alias imago_accept_trigger trigger?
    alias imago_accept_repeat repeat?
    alias imago_accept_press press?
    alias imago_accept_dir4 dir4
    def update
      result=imago_accept_update
      ImagoAcceptance.input_update
      if ImagoApartment.portal_input_active?
        ImagoApartment.sample_portal_input(dir4)
      end
      result
    end
    def trigger?(key);ImagoAcceptance.key==key || imago_accept_trigger(key);end
    def repeat?(key);ImagoAcceptance.key==key || imago_accept_repeat(key);end
    def press?(key);ImagoAcceptance.key==key || imago_accept_press(key);end
    def dir4;(ImagoAcceptance.direction||0)==0 ? imago_accept_dir4 : ImagoAcceptance.direction;end
  end
end
class Scene_Base
  alias imago_accept_scene_update update
  def update
    ImagoAcceptance.begin_update
    begin
      imago_accept_scene_update
    ensure
      ImagoAcceptance.end_update
    end
  end
  alias imago_accept_update_basic update_basic
  def update_basic
    # Stock Graphics.update presents the previous complete frame before Input.update.
    imago_accept_update_basic
    ImagoAcceptance.observe if ImagoAcceptance.normal_update
  end
end
