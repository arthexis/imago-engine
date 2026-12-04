# Explicit lab-only adapter. The paired launcher accepts a single bounded
# input at a time from the authenticated broker, never arbitrary code.
module ImagoTVLabInput
  ROOT=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
  DIRECTIONS={"DOWN"=>2,"LEFT"=>4,"RIGHT"=>6,"UP"=>8}
  KEYS={"DOWN"=>Input::DOWN,"LEFT"=>Input::LEFT,"RIGHT"=>Input::RIGHT,"UP"=>Input::UP,
        "A"=>ImagoControls::DAGGER,"B"=>ImagoControls::CUP,"X"=>ImagoControls::VEIL,"Y"=>ImagoControls::THREAD}
  class << self
    def active?;!!@key;end
    def key?(key);active? && KEYS[@key]==key;end
    def first?;@age==1;end
    def ground?;@key=="L3";end
    def direction;DIRECTIONS[@key] || 0;end
    def sample
      return unless File.file?(File.join(ROOT,"approved"))
      if @key
        @age+=1
        if @age>@frames
          @key=nil
          @settle=12
        end
        return
      end
      if @settle && @settle>0
        @settle-=1
        receipt if @settle==0
        return
      end
      path=File.join(ROOT,"lab-input")
      return unless File.file?(path)
      text=File.open(path,"rb"){|f|f.read(129)}
      m=/\AIMAGOC-TV INPUT ([0-9a-f]{32}) ([1-9][0-9]{0,5}) (UP|DOWN|LEFT|RIGHT|X|Y|A|B|L3) ([1-9]|[12][0-9]|30)\n\z/.match(text)
      return unless m && m[1]==File.open(File.join(ROOT,"approved"),"rb"){|f|f.read(33)}
      return unless m[2].to_i==(@sequence || 0)+1
      @launch=m[1];@sequence=m[2].to_i;@key=m[3];@frames=m[4].to_i;@age=1
    rescue StandardError => e
      @key=nil;@settle=nil
      warn("TV lab input unavailable: #{e.class}")
    end
    def receipt
      scene=SceneManager.scene ? SceneManager.scene.class.to_s : "Unknown"
      map=$game_map ? $game_map.map_id : 0
      x=$game_player ? $game_player.x : 0
      y=$game_player ? $game_player.y : 0
      controller=defined?(ImagoControllerLifecycle) ? (ImagoControllerLifecycle.state || "unknown") : "unknown"
      tmp=File.join(ROOT,"lab-receipt.tmp")
      File.open(tmp,"wb"){|f|f.write("IMAGOC-TV ACK #{@launch} #{@sequence} #{scene} #{map} #{x} #{y} #{controller} #{Graphics.frame_count}\n")}
      File.rename(tmp,File.join(ROOT,"lab-receipt"))
    end
  end
end
module Input
  class << self
    alias imago_tv_lab_update update
    alias imago_tv_lab_press press?
    alias imago_tv_lab_trigger trigger?
    alias imago_tv_lab_repeat repeat?
    alias imago_tv_lab_dir4 dir4
    alias imago_tv_lab_dir8 dir8
    def update
      result=imago_tv_lab_update
      ImagoTVLabInput.sample
      ImagoAim.sample if defined?(ImagoAim)
      # Pairing and physical controller input share this normalized boundary.
      if defined?(ImagoApartment) && ImagoApartment.portal_input_active?
        ImagoApartment.sample_portal_input(defined?(ImagoAim) ? ImagoAim.movement : dir4)
      end
      result
    end
    def press?(key);ImagoTVLabInput.active? ? ImagoTVLabInput.key?(key) : imago_tv_lab_press(key);end
    def trigger?(key);ImagoTVLabInput.active? ? ImagoTVLabInput.first? && ImagoTVLabInput.key?(key) : imago_tv_lab_trigger(key);end
    def repeat?(key);ImagoTVLabInput.active? ? ImagoTVLabInput.first? && ImagoTVLabInput.key?(key) : imago_tv_lab_repeat(key);end
    def dir4;ImagoTVLabInput.active? ? ImagoTVLabInput.direction : imago_tv_lab_dir4;end
    def dir8;ImagoTVLabInput.active? ? ImagoTVLabInput.direction : imago_tv_lab_dir8;end
  end
end
